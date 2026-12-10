"""Check divider RTL against the actual Python divide_round function."""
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
from attention_model import divide_round  # noqa: E402

MAXIMUM_DENOMINATOR = 4080   # 16 tokens with weight 255 each
TWELVE_BIT_LIMIT = 4096      # the denominator port is 12 bits wide
ROUNDING_DENOMINATOR = 32    # output = round(numerator / 2)


def cases():
    """Yield (numerator, denominator, expected quotient) vectors."""
    # Sweep every possible positive 12-bit denominator at INT8 ratio
    # bounds, zero, near zero, and representative rounding thresholds.
    for denominator in range(1, TWELVE_BIT_LIMIT):
        half = denominator // 2
        numerators = {
            -128 * denominator, 127 * denominator, 0, -1, 1,
            half, half + 1, -half, -(half + 1),
        }
        for numerator in sorted(numerators):
            yield (numerator, denominator,
                   divide_round(numerator, denominator))
    # Every numerator in the INT8 worst-case accumulator interval at max
    # L.
    for numerator in range(-128 * MAXIMUM_DENOMINATOR,
                           127 * MAXIMUM_DENOMINATOR + 1):
        yield (numerator, MAXIMUM_DENOMINATOR,
               divide_round(numerator, MAXIMUM_DENOMINATOR))
    # Every output rounding threshold, on both sides and exactly at the
    # tie: with L = 32 the output is round(O / 2), so odd O are ties.
    for magnitude_code in range(2049):
        for offset in (-1, 0, 1):
            magnitude = 2 * magnitude_code + 1 + offset
            for sign in (-1, 1):
                try:
                    expected = divide_round(sign * magnitude,
                                            ROUNDING_DENOMINATOR)
                except AssertionError:
                    # The quotient does not fit in 12 bits; the
                    # model refuses it, so skip it here.
                    continue
                yield sign * magnitude, ROUNDING_DENOMINATOR, expected
    # Random spot checks with valid INT8 ratios, from a fixed seed.
    random_generator = random.Random(298)
    for _ in range(10000):
        denominator = random_generator.randint(1, MAXIMUM_DENOMINATOR)
        numerator = random_generator.randint(-128 * denominator,
                                             127 * denominator)
        yield numerator, denominator, divide_round(numerator, denominator)
    # Invalid requests are outside the Python domain: RTL must complete
    # with 0. (4095, 32) and (-4097, 32) round to 2048 and -2049, just
    # outside 12 bits.
    invalid_requests = [
        (0, 0), (123, 0), (-123, 0), (-524288, 4095), (524287, 1),
        (-524287, 1), (256, 2), (-259, 2), (4095, 32), (-4097, 32),
    ]
    for numerator, denominator in invalid_requests:
        yield numerator, denominator, 0


def digest(vectors):
    """Count and 32-bit hash of the vectors.

    tb_divider.sv recomputes both.

    The testbench must read back exactly what was generated: the count
    rules out a truncated or cut-short file, the hash rules out any
    misread field (for example, Verilog %d accepts x/z digits).
    $fscanf's end-of-file status is not used, because it differs across
    Verilator versions (0 in 5.020, -1 in 5.046).
    """
    count, digest_value = 0, 0
    # Polynomial hash over every field, kept to 32 bits.
    for vector in vectors:
        for field in vector:
            digest_value = (digest_value * 31 + field) & 0xFFFFFFFF
        count += 1
    return count, digest_value


def write_vectors(path, vectors):
    """Write one 'numerator denominator quotient' line per vector."""
    lines = []
    for numerator, denominator, quotient in vectors:
        lines.append(f"{numerator} {denominator} {quotient}\n")
    path.write_text("".join(lines))


def run(work_directory, vectors_path, count, digest_value):
    """Build tb_divider and check the RTL against the vector file."""
    binary_path = build(work_directory, "tb_divider",
                        ["test/divider/tb_divider.sv", "src/divider.v"])
    simulate(binary_path, f"+VECTORS={vectors_path}", f"+COUNT={count}",
             f"+DIGEST={digest_value}")


def main():
    """Generate every vector, then check the RTL in a temporary dir."""
    vectors = list(cases())
    count, digest_value = digest(vectors)
    with tempfile.TemporaryDirectory(prefix="attention-divider-") as directory:
        work_directory = Path(directory)
        write_vectors(work_directory / "vectors.txt", vectors)
        run(work_directory, work_directory / "vectors.txt", count,
            digest_value)


if __name__ == "__main__":
    main()
