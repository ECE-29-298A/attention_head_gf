#!/usr/bin/env python3
"""Independent golden model for ripple_add #(N).

Reference semantics (SPEC.md R1, R2): s = (a + b + cin) mod 2^N, computed
with Python's unbounded integers. It does not model the RTL's bit-level
full-adder chain.

Subcommands
  selftest                          known-answer tests of the model itself
  vectors  --n N --random K --seed S --out FILE
                                    directed corners + K random vectors
                                    with expected s
  checksum --n N                    position-weighted checksum of s over
                                    the exhaustive (a, b, cin) space, to
                                    cross-check the simulator run
"""
import argparse
import random
import sys


def reference_sum(a: int, b: int, carry_in: int, width: int) -> int:
    """Return (a + b + carry_in) mod 2^width, checking operand ranges."""
    if width < 1:
        raise ValueError("N must be >= 1")
    if not (0 <= a < (1 << width) and 0 <= b < (1 << width)
            and carry_in in (0, 1)):
        raise ValueError(f"operand out of range for N={width}: "
                         f"a={a} b={b} cin={carry_in}")
    return (a + b + carry_in) % (2 ** width)


def reference_difference(a: int, subtrahend: int, width: int) -> int:
    """Two's-complement subtract as mac_unit uses it.

    a + ~subtrahend + 1 == a - subtrahend (mod 2^width).
    """
    return (a - subtrahend) % (2 ** width)


# ---------------------------------------------------------------- self test
def selftest() -> int:
    """Check the model against hand-computed answers; 0 if all match."""
    # (N, a, b, cin, expected s), hand-computed.
    known_answers = [
        (1, 0, 0, 0, 0), (1, 1, 0, 0, 1), (1, 1, 1, 0, 0), (1, 1, 1, 1, 1),
        (1, 0, 0, 1, 1),
        (4, 0xF, 0x1, 0, 0x0), (4, 0xF, 0x0, 1, 0x0), (4, 0xF, 0xF, 1, 0xF),
        (4, 0x7, 0x1, 0, 0x8), (4, 0x5, 0xA, 1, 0x0), (4, 0x3, 0x4, 0, 0x7),
        (12, 4095, 255, 0, 254), (12, 100, 200, 0, 300), (12, 0, 0, 1, 1),
        (22, 0x3FFFFF, 0x000001, 0, 0), (22, 0x200000, 0x200000, 0, 0),
        (22, 0x1FFFFF, 0x000001, 0, 0x200000), (22, 5, 0x3FFFFF ^ 3, 1, 2),
        (22, 3, 0x3FFFFF ^ 5, 1, 0x3FFFFE),
    ]
    mismatches = 0
    for width, a, b, carry_in, expected in known_answers:
        actual = reference_sum(a, b, carry_in, width)
        if actual != expected:
            print(f"KAT FAIL N={width} a={a:#x} b={b:#x} cin={carry_in} "
                  f"got={actual:#x} exp={expected:#x}")
            mismatches += 1
    # reference_difference agrees with the a + ~x + 1 form.
    random_generator = random.Random(7)
    for width in (1, 3, 12, 22, 64):
        all_ones = (1 << width) - 1
        for _ in range(1000):
            a = random_generator.getrandbits(width)
            subtrahend = random_generator.getrandbits(width)
            if (reference_sum(a, subtrahend ^ all_ones, 1, width)
                    != reference_difference(a, subtrahend, width)):
                print(f"SUB FAIL N={width} a={a:#x} x={subtrahend:#x}")
                mismatches += 1
    print(f"RESULT selftest kat={len(known_answers)} mismatches={mismatches}")
    return 1 if mismatches else 0


# ---------------------------------------------------------------- vectors
def directed_vectors(width: int):
    """Yield directed (a, b, cin) corner cases for a width-bit adder."""
    all_ones = (1 << width) - 1
    hex_digit_count = (width + 3) // 4
    corner_values = {
        0, 1, 2, 3, all_ones, all_ones - 1 if all_ones > 0 else 0,
        all_ones >> 1, 1 << (width - 1), (1 << (width - 1)) + 1,
        int("5" * hex_digit_count, 16) & all_ones,
        int("A" * hex_digit_count, 16) & all_ones,
    }
    for bit in range(width):
        corner_values |= {1 << bit, all_ones ^ (1 << bit), (1 << bit) - 1,
                          all_ones ^ ((1 << bit) - 1)}
    # Closed under complement (subtract operands).
    complements = set()
    for value in corner_values:
        complements.add(value ^ all_ones)
    corner_values |= complements
    masked_values = []
    for value in corner_values:
        masked_values.append(value & all_ones)
    masked_values.sort()
    for a in masked_values:
        for b in masked_values:
            for carry_in in (0, 1):
                yield a, b, carry_in
    # Full carry propagate through every bit: a ^ b == all ones, cin = 1.
    random_generator = random.Random(width)
    for _ in range(64):
        a = random_generator.getrandbits(width)
        yield a, a ^ all_ones, 1
        yield a, a ^ all_ones, 0
    # Carry generated at bit k and propagated to the MSB.
    for bit in range(width):
        # Ones from bit k up; + 2^k generates at k and wraps to 0.
        a = (all_ones >> bit) << bit
        yield a, 1 << bit, 0
        # cin into a run of ones that starts at bit k.
        yield a, 0, 1
    if width == 22:
        # mac_unit score/V use: b = term or ~term, cin = negative.
        for query in (0, 1, -1, 127, -128, 255, 85, -86):
            # {{13{x[8]}}, x}: a 9-bit x sign-extended to 22 bits.
            extended = (query & 0x1FF) | (0x1FFE00 if query < 0 else 0)
            for shift in range(8):
                term = (extended << shift) & all_ones
                for partial_sum in (0, 1, all_ones, 1 << 21, (1 << 21) - 1,
                                    0x155555, 0x2AAAAA):
                    yield partial_sum, term, 0
                    yield partial_sum, term ^ all_ones, 1
    if width == 12:
        # mac_unit L use: a = L or 0, b = {4'b0, W}, cin = 0.
        for a in (0, 1, 255, 256, 2047, 2048, 3840, 4094, 4095):
            for weight in range(256):
                yield a, weight, 0


def generate_vectors(width: int, random_count: int, seed: int,
                     path: str) -> None:
    """Write the directed and random vectors, with expected s, to path."""
    all_ones = (1 << width) - 1
    random_generator = random.Random(seed)
    vector_count = 0
    with open(path, "w") as vector_file:
        vector_file.write(f"# ripple_add golden vectors N={width} "
                          f"random={random_count} seed={seed}\n")
        vector_file.write("# a b cin s (hex)\n")

        def write_vector(a, b, carry_in):
            """Write one vector line with its expected sum."""
            nonlocal vector_count
            expected = reference_sum(a, b, carry_in, width)
            vector_file.write(f"{a:x} {b:x} {carry_in:x} {expected:x}\n")
            vector_count += 1

        for a, b, carry_in in directed_vectors(width):
            write_vector(a, b, carry_in)
        for index in range(random_count):
            operand_style = index & 3
            a = random_generator.getrandbits(width)
            if operand_style < 2:
                # Uniform.
                b = random_generator.getrandbits(width)
            elif operand_style == 2:
                # Long carry chains: mostly propagate bits.
                b = (a ^ all_ones) ^ (random_generator.getrandbits(width)
                                      & random_generator.getrandbits(width)
                                      & random_generator.getrandbits(width))
            else:
                # Sparse / dense operands.
                a &= (random_generator.getrandbits(width)
                      & random_generator.getrandbits(width))
                b = all_ones ^ (random_generator.getrandbits(width)
                                & random_generator.getrandbits(width))
            write_vector(a, b & all_ones, random_generator.getrandbits(1))
    print(f"RESULT vectors N={width} written={vector_count} file={path}")


# ---------------------------------------------------------------- checksum
def checksum(width: int) -> int:
    """Position-weighted checksum of s over every (a, b, cin).

    sum over idx of s(idx) * splitmix64(idx) mod 2^64, with
    idx = (a << (N+1)) | (b << 1) | cin. Same definition as
    tb_ripple_add.cpp. Needs numpy; vectorised in chunks.
    """
    import numpy as np
    all_ones = (1 << width) - 1
    total = 1 << (2 * width + 1)
    chunk_size = 1 << 22
    accumulator = np.uint64(0)
    with np.errstate(over="ignore"):
        for start in range(0, total, chunk_size):
            index = np.arange(start, min(total, start + chunk_size),
                              dtype=np.uint64)
            a = index >> np.uint64(width + 1)
            b = (index >> np.uint64(1)) & np.uint64(all_ones)
            carry_in = index & np.uint64(1)
            total_sum = (a + b + carry_in) & np.uint64(all_ones)
            # splitmix64 of the index.
            mixed = index + np.uint64(0x9E3779B97F4A7C15)
            mixed = ((mixed ^ (mixed >> np.uint64(30)))
                     * np.uint64(0xBF58476D1CE4E5B9))
            mixed = ((mixed ^ (mixed >> np.uint64(27)))
                     * np.uint64(0x94D049BB133111EB))
            mixed = mixed ^ (mixed >> np.uint64(31))
            accumulator = accumulator + np.sum(total_sum * mixed,
                                               dtype=np.uint64)
    return int(accumulator)


def main() -> int:
    """Parse the subcommand and run it."""
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="cmd", required=True)
    subparsers.add_parser("selftest")
    vectors_parser = subparsers.add_parser("vectors")
    vectors_parser.add_argument("--n", type=int, required=True)
    vectors_parser.add_argument("--random", type=int, default=100000)
    vectors_parser.add_argument("--seed", type=int, default=1)
    vectors_parser.add_argument("--out", required=True)
    checksum_parser = subparsers.add_parser("checksum")
    checksum_parser.add_argument("--n", type=int, required=True)
    args = parser.parse_args()
    if args.cmd == "selftest":
        return selftest()
    if args.cmd == "vectors":
        generate_vectors(args.n, args.random, args.seed, args.out)
        return 0
    if args.cmd == "checksum":
        if 2 * args.n + 1 > 31:
            print("checksum: exhaustive space too large", file=sys.stderr)
            return 2
        print(f"CHECKSUM N={args.n} vectors={1 << (2 * args.n + 1)} "
              f"checksum=0x{checksum(args.n):016x}")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
