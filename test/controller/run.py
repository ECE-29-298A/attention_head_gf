"""Verify the integrated RTL controller.

Only the memory and host behavior is modeled.

Runs at OUTPUTS = 8 (the chip), 4 and 2 unless --outputs picks some.
"""
import argparse
from pathlib import Path
import random
import sys
import tempfile

# Make the shared helper (test/rtl_sim.py) and the Python reference
# model (python/src/attention_model.py) importable, without leaving
# __pycache__ directories in the source tree.
sys.dont_write_bytecode = True
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY_ROOT / "test"))
sys.path.insert(0, str(REPOSITORY_ROOT / "python/src"))
from rtl_sim import build, simulate  # noqa: E402 (needs the path above)
from attention_model import (  # noqa: E402
    chip_attention, dot, exp_weight, tape)

DIMENSION = 64       # components per query, key and value row
MAX_TOKENS = 16
GROUP_WIDTH = 4      # directed value cases set 4 components at a time


def encode_case(outputs, query, keys, values, shift=0, chunks=(0,)):
    """Encode the tape and the model's intermediate results for the RTL.

    query: 64 ints; keys and values: N rows of 64 ints. The chunks run
    in order: one fresh run, then continue runs.

    Returns one line of space-separated integers, in the order that
    tb_controller.sv reads them: the token count, the shift, the
    number of runs and the tape length; the tape bytes; the N scores
    and N weights; then, for each chunk, the OUTPUTS accumulator sums
    and the OUTPUTS final results.
    """
    scores = []
    for key in keys:
        scores.append(dot(query, key))
    weights = []
    for score in scores:
        weights.append(exp_weight(max(scores), score, score_shift=shift))
    tape_image = tape(query, keys, values, chunks, outputs)
    fields = [len(keys), shift, len(chunks), len(tape_image)]
    fields += tape_image + scores + weights
    for chunk in chunks:
        # The OUTPUTS value components that this chunk computes.
        chunk_values = []
        for row in values:
            chunk_values.append(row[outputs * chunk:outputs * (chunk + 1)])
        # Accumulator sums: sum over tokens of weight * value.
        for component in range(outputs):
            accumulator = 0
            for weight, row in zip(weights, chunk_values):
                accumulator += weight * row[component]
            fields.append(accumulator)
        # Signed 12-bit results.
        fields.extend(chip_attention(query, keys, chunk_values,
                                     score_shift=shift))
    words = []
    for field in fields:
        words.append(str(field))
    return " ".join(words)


def vectors(outputs):
    """Yield one encoded test case per line of the vector file."""
    # Fixed seed, so every run checks the same cases.
    random_generator = random.Random(298)

    def random_row(low=-128, high=127):
        """Return a row of 64 random integers in [low, high]."""
        row = []
        for _ in range(DIMENSION):
            row.append(random_generator.randint(low, high))
        return row

    def pad(row):
        """Zero-extend a short row to 64 components."""
        return row + [0] * (DIMENSION - len(row))

    def values_at_group(rows, group):
        """4-wide V rows at components 4*group.., random elsewhere.

        Random bytes make a wrong chunk show up. Each directed case runs
        the chunks that hold them (2 runs at OUTPUTS=2, a continue run
        second).
        """
        full_rows = []
        for row in rows:
            full_row = random_row()
            start = GROUP_WIDTH * group
            full_row[start:start + GROUP_WIDTH] = row
            full_rows.append(full_row)
        return full_rows

    # Building blocks for the directed cases.
    unit_query = [1] + [0] * (DIMENSION - 1)  # score = first key component
    all_min = [-128] * DIMENSION
    all_max = [127] * DIMENSION
    all_zero = [0] * DIMENSION
    alternating = []
    for token in range(MAX_TOKENS):
        if token % 2:
            alternating.append([-128, 127, -1, 1])
        else:
            alternating.append([127, -128, 1, -1])
    ramp_keys = []
    for score in range(-8, 8):
        ramp_keys.append(pad([score]))
    tie_values = [[-128, 127, 0, 0], [0, 0, -128, 127], [64, -64, 32, -32]]
    directed_cases = [  # (query, keys, values, shift, group)
        # Single token, signed extremes.
        (unit_query, [pad([-128])],
         values_at_group([[-128, -1, 0, 127]], 0), 0, 0),
        # Largest and smallest 64-dim scores (+/-2^20); all scores
        # equal.
        (all_min, [all_min] * MAX_TOKENS,
         values_at_group([[-128] * 4] * MAX_TOKENS, 15), 15, 15),
        (all_min, [all_max] * MAX_TOKENS,
         values_at_group([[127] * 4] * MAX_TOKENS, 7), 0, 7),
    ]
    # Largest possible D (2088960) at every relevant shift: only shift
    # 15 gets near the table.
    for shift in (0, 14, 15):
        directed_cases.append(
            (all_min, [all_min, all_max],
             values_at_group([[1, 2, 3, 4], [-128, 127, -1, 1]], 3),
             shift, 3))
    directed_cases += [
        # Two zero scores, so two equal weights.
        (all_zero, [all_zero] * 2,
         values_at_group([[0] * 4, [1] * 4], 1), 0, 1),
        # D = 25 at shift 0: the tail tokens get weight 0.
        (unit_query, [pad([7])] + [pad([-18])] * 15,
         values_at_group([[-128] * 4] + [[127] * 4] * 15, 2), 0, 2),
        # The final key changes the maximum: no exponent may run
        # prematurely.
        (unit_query, ramp_keys, values_at_group(alternating, 9), 0, 9),
        # Rounded shift at shift 3: D = 19, 20, 21 round to 2, 3 (tie,
        # half up), 3; truncating would give 2, 2, 2.
        (unit_query, [pad([0]), pad([-19]), pad([-20]), pad([-21])],
         values_at_group([[1, 2, 3, 4]] + tie_values, 4), 3, 4),
        # Same ties spread over all 64 components with shift 5.
        ([1] * DIMENSION,
         [all_zero, [-1] * 48 + [0] * 16, [-1] * 47 + [0] * 17,
          [-1] * 49 + [0] * 15],
         values_at_group([[5, -5, 100, -100]] + tie_values, 12), 5, 12),
    ]
    # Weights [255, 1] (D = 22) give denominator 256, so outputs are
    # O / 16. O = +/-8 and +/-264 are ties that round away from zero;
    # neighbors test both sides.
    query, keys = unit_query, [pad([7]), pad([-15])]
    directed_cases += [
        (query, keys,
         values_at_group([[0, 0, 0, 0], [8, -8, 7, -9]], 6), 0, 6),
        (query, keys,
         values_at_group([[1, -1, 1, -1], [9, -9, 10, -10]], 14), 0, 14),
    ]
    # Run each directed case on the chunks that hold its 4 chosen
    # components: one chunk at OUTPUTS 4 and 8, two at OUTPUTS 2.
    for query, keys, values, shift, group in directed_cases:
        first = GROUP_WIDTH * group
        chunk_set = set()
        for offset in range(GROUP_WIDTH):
            chunk_set.add((first + offset) // outputs)
        chunks = sorted(chunk_set)
        yield encode_case(outputs, query, keys, values, shift, chunks)

    # Random cases at every token count from 1 to 16.
    chunk_count = DIMENSION // outputs
    for token_count in range(1, MAX_TOKENS + 1):
        for _ in range(2):
            # Full-range INT8: score gaps up to ~10^5, so shifts 10..15
            # keep several weights alive.
            query = random_row()
            keys = []
            for _ in range(token_count):
                keys.append(random_row())
            values = []
            for _ in range(token_count):
                values.append(random_row())
            yield encode_case(
                outputs, query, keys, values,
                random_generator.randint(10, 15),
                random_generator.sample(range(chunk_count), 3))
        for _ in range(2):
            # SmolLM-like small activations with mid-range shifts.
            query = random_row(-40, 40)
            keys = []
            for _ in range(token_count):
                keys.append(random_row(-40, 40))
            values = []
            for _ in range(token_count):
                values.append(random_row())
            yield encode_case(
                outputs, query, keys, values,
                random_generator.randint(4, 12),
                [random_generator.randrange(chunk_count)])
    # All zeros: 16 equal weights and zero outputs.
    yield encode_case(outputs, all_zero, [all_zero] * MAX_TOKENS,
                      [all_zero] * MAX_TOKENS, 0)
    # A whole head: all 64 / OUTPUTS chunks from one pass 1.
    query = random_row()
    keys = []
    for _ in range(MAX_TOKENS):
        keys.append(random_row())
    values = []
    for _ in range(MAX_TOKENS):
        values.append(random_row())
    yield encode_case(outputs, query, keys, values, 13, range(chunk_count))


def main():
    """Generate the vectors, then build and run tb_controller.

    For each OUTPUTS value: write the vector file, build the testbench
    with that ring depth, and simulate it with three Verilator seeds.
    Everything is built in a temporary directory.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outputs", type=int, nargs="+", choices=(2, 4, 8),
                        default=[8, 4, 2])
    source_paths = [
        "test/controller/tb_controller.sv", "src/attention_controller.sv",
        "src/mac_unit.v", "src/ripple_add.v", "src/max_reg.v",
        "src/exp_lut.v", "src/divider.v",
    ]
    with tempfile.TemporaryDirectory(prefix="attention-controller-") as path:
        work_directory = Path(path)
        for outputs in parser.parse_args().outputs:
            build_directory = work_directory / f"outputs{outputs}"
            build_directory.mkdir()
            vectors_path = build_directory / "vectors.txt"
            lines = list(vectors(outputs))
            vectors_path.write_text("\n".join(lines) + "\n")
            # The testbench reads the vector file path and the number
            # of cases from these plusargs.
            plusargs = (f"+VECTORS={vectors_path}", f"+CASES={len(lines)}")
            binary_path = build(build_directory, "tb_controller",
                                source_paths, f"-GOUTPUTS={outputs}")
            # Different host-ready schedules supplement the
            # deterministic Python input seed.
            for seed in (298, 2026, 16):
                simulate(binary_path, *plusargs, f"+verilator+seed+{seed}")


if __name__ == "__main__":
    main()
