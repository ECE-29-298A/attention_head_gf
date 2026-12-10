#!/usr/bin/env python3
"""End-to-end vectors for sim/tb_e2e.sv (SPEC.md section 9).

Built from the project's Python model python/src/attention_model.py (tape
layout, chip_attention reference results).

Each case line: N shift nchunks reset_at tape_len tape[...] then, per
chunk, OUTPUTS expected signed 12-bit results. reset_at > 0: the testbench
first starts the case's fresh run and resets the core at that SCK rise
(mid-run abort), then runs the case from the start.
Usage: gen_vectors.py --outputs P --out FILE
"""
import argparse
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT / "python/src"))
from attention_model import chip_attention, tape  # noqa: E402


def case(outputs, query, keys, values, shift, chunks, reset_at=0):
    """Return one case line: header, tape image and expected results."""
    image = tape(query, keys, values, chunks, outputs)
    fields = [len(keys), shift, len(chunks), reset_at, len(image)] + image
    for chunk in chunks:
        # The OUTPUTS value components this chunk computes.
        chunk_values = []
        for row in values:
            chunk_values.append(row[outputs * chunk:outputs * (chunk + 1)])
        fields += chip_attention(query, keys, chunk_values,
                                 score_shift=shift)
    field_texts = []
    for field in fields:
        field_texts.append(str(field))
    return " ".join(field_texts)


def main():
    """Write the cases for one OUTPUTS value."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--outputs", type=int, default=8, choices=(2, 4, 8))
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    outputs = args.outputs
    random_generator = random.Random(7)

    def random_vector(low=-128, high=127):
        """Return 64 random components in [low, high]."""
        vector = []
        for _ in range(64):
            vector.append(random_generator.randint(low, high))
        return vector

    def random_rows(count, low=-128, high=127):
        """Return `count` random 64-component rows."""
        rows = []
        for _ in range(count):
            rows.append(random_vector(low, high))
        return rows

    lines = []
    # 1 token at the INT8 extremes: Q = K = -128 (score 2^20),
    # V = -128 / 127 alternating.
    lines.append(case(outputs, [-128] * 64, [[-128] * 64],
                      [[-128, 127] * 32], 0, [0]))
    # 2 random tokens, a fresh run then a continue run (the next chunk on
    # the tape).
    query = random_vector()
    keys = random_rows(2)
    values = random_rows(2)
    lines.append(case(outputs, query, keys, values, 13,
                      [0, 64 // outputs - 1]))
    # 3 tokens, small activations; first aborted by a reset in pass 2
    # (SCK rise 40 + 2*128*3 + 300).
    query = random_vector(-40, 40)
    keys = random_rows(3, -40, 40)
    values = random_rows(3)
    lines.append(case(outputs, query, keys, values, 6, [1],
                      reset_at=40 + 2 * 128 * 3 + 300))
    Path(args.out).write_text("\n".join(lines) + "\n")
    run_count = 0
    for line in lines:
        run_count += int(line.split()[2])
    print(f"RESULT vectors outputs={outputs} cases={len(lines)} "
          f"runs={run_count}")


if __name__ == "__main__":
    main()
