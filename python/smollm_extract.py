"""Capture real SmolLM attention inputs and float outputs for chip comparison.

For every prompt (first 16 tokens: the chip's token limit), layer and head this
saves Q, K, V after RoPE and the model's own float attention output, before the
output projection. Position p attends to keys 0..p, so each prompt gives
N = 1..16 cases per head.

Run: .venv/bin/python python/smollm_extract.py   (needs torch + transformers)
Output arrays (P prompts, 30 layers, 9 query heads, 3 KV heads, T = 16, 64 dims):
  q, out: (P, 30, 9, T, 64)   k, v: (P, 30, 3, T, 64)   query head h uses KV head h // 3
"""
import argparse
from pathlib import Path

import numpy as np
import torch
import transformers.models.llama.modeling_llama as llama
from transformers import AutoModelForCausalLM, AutoTokenizer

T = 16
# The prompts that we test
PROMPTS = [
    "The capital of France is Paris, which is known for the Eiffel Tower and its museums.",
    "Water freezes at zero degrees Celsius and boils at one hundred degrees at sea level.",
    "def fibonacci(n):\n    if n < 2:\n        return n\n    return fibonacci(n - 1) + fibonacci(n - 2)",
    "Once upon a time, a small robot lived in a quiet village at the edge of the forest.",
]


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", default="HuggingFaceTB/SmolLM-135M") # SmolLM-135M
    parser.add_argument("--out", type=Path, default=root / "build/smollm_attention.npz")
    args = parser.parse_args()

    """
    This extraction script is designed around
    135M params, 30 Transformer layers,
    9 Query heads, 3 K/V pairs
    64 dimensions, 576 hidden informations.

    We have 9 heads but 3 K/V pairs, because the model use GQA (Grouped Query Attention)
    Instead of giving every query head its own keys and values, 
    three query heads share the same key and value head.
    """

    # Loading the tokenizer and the model
    tokenizer = AutoTokenizer.from_pretrained(args.model)
    # Use float32 as the reference
    # Use the interceptable attention function (important)
    # eval(): Put the network into inference mode
    model = AutoModelForCausalLM.from_pretrained(args.model, dtype=torch.float32,
                                                 attn_implementation="eager").eval()


    """
    We intercept the attention with monkey patching
    """
    captured = []
    # Saves a reference to the original attention function
    original = llama.eager_attention_forward

    # Defines a replacement
    def capture(module, query, key, value, *a, **kw):
        out, weights = original(module, query, key, value, *a, **kw)
        # x[0].numpy().copy() performs three operations: 
        # remove the batch dimension, convert the tensor into a NumPy array, 
        # and create an independent copy of the data.
        captured.append([x[0].numpy().copy() for x in (query, key, value, out.transpose(1, 2))])
        return out, weights

    # Installs the replacement.
    llama.eager_attention_forward = capture  # LlamaAttention looks this up on every call
    # Runs the model
    ids = []
    try:
        with torch.no_grad():
            for prompt in PROMPTS:
                tokens = tokenizer(prompt, return_tensors="pt").input_ids[:, :T]
                assert tokens.shape[1] == T, f"prompt shorter than {T} tokens: {prompt!r}"
                ids.append(tokens[0].numpy())
                model(tokens)
    finally:
        # Reset the attention back to the original function
        llama.eager_attention_forward = original


    layers = model.config.num_hidden_layers
    arrays = []

    for i in range(4):
        prompts = []

        for p in range(len(PROMPTS)):
            records = captured[p*layers:(p+1)*layers]
            layer_data = [record[i] for record in records]

            prompts.append(np.stack(layer_data))

        arrays.append(np.stack(prompts))

    q, k, v, out = arrays

    """
    Self-check

    Recompute attention ourselves from the saved q, k, v and compare with the model's own output.
    If they match, the arrays we save are exactly what the model used.
    """

    # GQA: 9 query heads / 3 K/V heads = 3 query heads share each K/V head
    group = q.shape[2] // k.shape[2]
    # Copy each K/V head 3 times so every query head gets its own copy
    # (query head h uses K/V head h // 3, same as the model)
    k_per_head = np.repeat(k, group, axis=2)
    v_per_head = np.repeat(v, group, axis=2)

    # Scores: q * k / sqrt(64) = q * k / 8, for every query position t and every key position s
    # einsum, not @: batched matmul here raises spurious FP warnings (numpy 2.0 + Accelerate)
    scores = np.einsum("...td,...sd->...ts", q, k_per_head) / np.sqrt(q.shape[-1])

    # Causal mask: position t only looks at keys 0..t, so the keys after it get -inf (weight 0)
    causal = np.tril(np.ones((T, T), dtype=bool))
    scores = np.where(causal, scores, -np.inf)

    # Softmax over the keys
    # Subtract the max first so exp() can't overflow (same idea as M on the chip)
    weights = np.exp(scores - scores.max(axis=-1, keepdims=True))
    weights = weights / weights.sum(axis=-1, keepdims=True)

    # Output: weighted sum of the values
    expected = np.einsum("...ts,...sd->...td", weights, v_per_head)
    assert np.allclose(expected, out, atol=1e-4), "capture mismatch"

    # Save everything into one compressed .npz file
    args.out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        args.out,
        q=q, k=k, v=v, out=out,
        token_ids=np.stack(ids),
        prompts=np.array(PROMPTS),
        model=args.model,
    )

    # Print the shapes, and how big the values get
    print(f"saved {args.out}: q {q.shape}, k {k.shape}, "
          f"|q| max {abs(q).max():.1f}, |k| max {abs(k).max():.1f}, |v| max {abs(v).max():.2f}")


if __name__ == "__main__":
    main()
