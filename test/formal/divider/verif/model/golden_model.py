#!/usr/bin/env python3
"""Independent golden model of the divider (SPEC.md section 1).

Exact integer arithmetic:

    result = round(16 * S / L), nearest, ties away from zero, signed 12-bit

computed as  m = floor((32*|S| + L) / (2*L))  (= floor(16|S|/L + 1/2), the
round-half-up of the magnitude), result = sign(S) * m. No divmod/remainder
test as in the RTL or in the project model. A second formulation with
fractions.Fraction is used in the self-test.

Validity (SPEC S3): L != 0, S != -2^19, and the rounded value in range
(m <= 2047 for S >= 0, m <= 2048 for S < 0). CHECK_INVALID = 1: an invalid
request gives 0. CHECK_INVALID = 0: the result is specified only for valid
requests (the caller's guarantee, SPEC A2-A4); outside it the model
returns None (don't care).

Commands:
  selftest                      KATs, second formulation, project-model
                                agreement (R20)
  edges --random N --seed K --out FILE
                                edge-case and spot-check points for
                                sim/tb_edge.sv and sim/tb_ref.sv: one line
                                per point "S L e00 e11 class flags",
                                e00 = expected result at 0/0 or 'x'
                                (outside the domain),
                                e11 = expected result at 1/1 (always
                                defined)
"""
import argparse
import random
import sys
from fractions import Fraction
from pathlib import Path

# sum_in, signed 20-bit.
SUM_MIN, SUM_MAX = -(1 << 19), (1 << 19) - 1
# denominator, unsigned 12-bit.
DENOMINATOR_MAX = (1 << 12) - 1
# result, signed 12-bit.
RESULT_MIN, RESULT_MAX = -(1 << 11), (1 << 11) - 1


def magnitude(total: int, denominator: int) -> int:
    """Return round_half_up(16|total|/denominator); denominator > 0."""
    return (32 * abs(total) + denominator) // (2 * denominator)


def is_valid(total: int, denominator: int) -> bool:
    """Return whether the request is in the specified domain (SPEC S3)."""
    if denominator == 0 or total == SUM_MIN:
        return False
    rounded = magnitude(total, denominator)
    return rounded <= (2048 if total < 0 else 2047)


def model(total: int, denominator: int, check_invalid: int):
    """Expected result; None where CHECK_INVALID = 0 leaves it open."""
    assert SUM_MIN <= total <= SUM_MAX and 0 <= denominator <= DENOMINATOR_MAX
    if not is_valid(total, denominator):
        return 0 if check_invalid else None
    rounded = magnitude(total, denominator)
    return -rounded if total < 0 else rounded


def model_fraction(total: int, denominator: int):
    """Second formulation: Fraction, round half away from zero."""
    quotient = Fraction(16 * total, denominator)
    absolute = abs(quotient)
    # Floor of the magnitude, then round half up.
    rounded = int(absolute)
    if absolute - rounded >= Fraction(1, 2):
        rounded += 1
    return -rounded if quotient < 0 else rounded


def selftest() -> int:
    """Check known answers, the second formulation and the project model."""
    error_count = 0

    def check(condition, message):
        """Count and print a failed check."""
        nonlocal error_count
        if not condition:
            error_count += 1
            print("FAIL", message)

    # Hand-derived known answers (S, L, expected at 1/1).
    known_answers = [
        # 0.5 ties away from zero.
        (0, 1, 0), (1, 1, 16), (-1, 1, -16), (1, 32, 1), (-1, 32, -1),
        # 1.5 -> 2.
        (1, 33, 0), (-1, 33, 0), (3, 32, 2), (-3, 32, -2),
        (100, 255, 6), (-100, 255, -6), (127 * 255, 255, 2032),
        (-128 * 255, 255, -2048),
        # Range edges.
        (4095, 32, 0), (-4097, 32, 0), (4093, 32, 2047), (-4095, 32, -2048),
        (127, 1, 2032), (128, 1, 2048 * 0), (-128, 1, -2048), (-129, 1, 0),
        (SUM_MAX, DENOMINATOR_MAX, 2048 * 0), (SUM_MAX, 4095, 0),
        (130303, 4095, 509), (-524287, 4095, -2048),
        (0, 0, 0), (5, 0, 0), (SUM_MIN, 4095, 0), (SUM_MIN, 1, 0),
    ]
    # (S, 4095): 16*524287/4095 = 2048.5 -> 2049 out of range;
    # 16*(-524287)/4095 = -2048.49 -> -2048.
    for total, denominator, expected in known_answers:
        check(model(total, denominator, 1) == expected,
              f"KAT {total}/{denominator}: model "
              f"{model(total, denominator, 1)} expected {expected}")
    check(model(130303, 4095, 0) == 509, "KAT 0/0 in domain")
    check(model(0, 0, 0) is None and model(SUM_MIN, 5, 0) is None
          and model(SUM_MAX, 1, 0) is None,
          "0/0 outside the domain is None")
    known_answer_count = len(known_answers) + 2

    # Second formulation on every L for a few S, plus random points.
    random_generator = random.Random(11)
    fraction_point_count = 0
    points = []
    for denominator in range(1, DENOMINATOR_MAX + 1):
        for total in (0, 1, -1, denominator // 2, -(denominator // 2),
                      127 * denominator // 16, -8 * denominator):
            points.append((total, denominator))
    for _ in range(50000):
        total = random_generator.randint(SUM_MIN + 1, SUM_MAX)
        denominator = random_generator.randint(1, DENOMINATOR_MAX)
        points.append((total, denominator))
    for total, denominator in points:
        if not (SUM_MIN <= total <= SUM_MAX):
            continue
        fraction_point_count += 1
        expected = model_fraction(total, denominator)
        in_range = RESULT_MIN <= expected <= RESULT_MAX
        check(is_valid(total, denominator) == (in_range and total != SUM_MIN),
              f"validity {total}/{denominator}")
        if in_range and total != SUM_MIN:
            check(model(total, denominator, 0) == expected,
                  f"fraction {total}/{denominator}: "
                  f"{model(total, denominator, 0)} vs {expected}")

    # Ties: 16|S|/L = k + 1/2 exactly -> away from zero.
    tie_count = 0
    for denominator in (2, 32, 64, 96, 254, 4094):
        for whole_part in range(0, 2049, 7):
            # 32|S| = (2k+1) L.
            numerator = (2 * whole_part + 1) * denominator
            if numerator % 32:
                continue
            absolute_total = numerator // 32
            for sign in (1, -1):
                if absolute_total > SUM_MAX:
                    continue
                tie_count += 1
                expected = sign * (whole_part + 1)
                if RESULT_MIN <= expected <= RESULT_MAX:
                    check(model(sign * absolute_total, denominator, 1)
                          == expected,
                          f"tie {sign * absolute_total}/{denominator}")

    # R20: agreement with the project model
    # python/src/attention_model.py divide_round.
    root = Path(__file__).resolve().parents[5]
    sys.path.insert(0, str(root / "python" / "src"))
    from attention_model import divide_round   # noqa: E402
    project_point_count, project_raise_count = 0, 0
    denominators = list(range(1, 300)) + list(range(3800, 4096))
    for _ in range(300):
        denominators.append(random_generator.randint(1, DENOMINATOR_MAX))
    project_points = []
    for denominator in denominators:
        totals = sorted({
            0, 1, -1, 127 * denominator, -128 * denominator,
            denominator // 2, denominator // 2 + 1, -(denominator // 2),
            -(denominator // 2) - 1,
            random_generator.randint(-128 * denominator, 127 * denominator),
            SUM_MAX, SUM_MIN + 1, -SUM_MAX,
        })
        for total in totals:
            project_points.append((total, denominator))
    for _ in range(20000):
        total = random_generator.randint(SUM_MIN + 1, SUM_MAX)
        denominator = random_generator.randint(1, DENOMINATOR_MAX)
        project_points.append((total, denominator))
    for total, denominator in project_points:
        if not (SUM_MIN < total <= SUM_MAX):
            continue
        try:
            project_result = divide_round(total, denominator)
        except AssertionError:
            project_result = None
            project_raise_count += 1
        project_point_count += 1
        model_result = model(total, denominator, 0)
        check(project_result == model_result,
              f"project model {total}/{denominator}: divide_round "
              f"{project_result} vs model {model_result}")
    print(f"RESULT selftest kats={known_answer_count} "
          f"fraction_points={fraction_point_count} ties={tie_count} "
          f"project_model_points={project_point_count} "
          f"(project model out of domain at {project_raise_count}, "
          f"model None there too) errors={error_count}")
    return 1 if error_count else 0


def edges(random_count: int, seed: int, output_path: str) -> int:
    """Write the edge-case and random points with expected results."""
    random_generator = random.Random(seed)
    # (S, L, class) for every point.
    points = []

    def add(total, denominator, point_class):
        """Add a point if both operands are in range."""
        if (SUM_MIN <= total <= SUM_MAX
                and 0 <= denominator <= DENOMINATOR_MAX):
            points.append((total, denominator, point_class))

    edge_denominators = [1, 2, 3, 31, 32, 33, 254, 255, 256, 2047, 2048,
                         4080, 4094, 4095]
    for denominator in edge_denominators:
        # Sign combinations and small numerators.
        for total in (0, 1, -1, 2, -2, 15, -15, 16, -16, 17, -17):
            add(total, denominator, "small")
        # Ties at +-0.5 (32|S| = (2k+1) L) and the integers on both sides
        # of each tie.
        whole_parts = list(range(0, 12)) + list(range(2040, 2049))
        for _ in range(6):
            whole_parts.append(random_generator.randrange(2048))
        for whole_part in whole_parts:
            numerator = (2 * whole_part + 1) * denominator
            floor_total, ceiling_total = numerator // 32, -(-numerator // 32)
            # A set: duplicates are dropped and the iteration order is
            # the one the vectors were generated with.
            for absolute_total in {floor_total - 1, floor_total,
                                   ceiling_total, ceiling_total + 1}:
                if absolute_total >= 0:
                    if 32 * absolute_total == numerator:
                        point_class = "tie"
                    else:
                        point_class = "near_tie"
                    add(absolute_total, denominator, point_class)
                    add(-absolute_total, denominator, point_class)
        # +-2047 / -2048 boundaries: the smallest |S| giving m, for
        # m = 2046..2049.
        for rounded in (2046, 2047, 2048, 2049):
            # ceil((2m-1) L / 32): smallest |S| with round(16|S|/L) >= m.
            smallest_total = -(-(2 * rounded - 1) * denominator // 32)
            for offset in (-1, 0, 1):
                add(smallest_total + offset, denominator, "range")
                add(-(smallest_total + offset), denominator, "range")
        # INT8 average bounds used by the chip: S = 127 L, -128 L.
        add(127 * denominator, denominator, "int8")
        add(-128 * denominator, denominator, "int8")
    # Largest valid |S| and the extremes of sum_in.
    for total in (SUM_MAX, SUM_MAX - 1, -SUM_MAX, SUM_MIN, SUM_MIN + 1,
                  SUM_MIN + 2):
        for denominator in (1, 255, 4095, 4094):
            add(total, denominator, "extreme")
    # Zero denominator (invalid at 1/1, outside the 0/0 domain).
    for total in (0, 1, -1, 1000, -1000, SUM_MAX, SUM_MIN):
        add(total, 0, "l_zero")
    # Random spot checks: half in the valid domain (chip-like ratio), half
    # over the full space.
    for index in range(random_count):
        denominator = random_generator.randint(1, DENOMINATOR_MAX)
        if index % 2 == 0:
            total = random_generator.randint(
                -128 * denominator, min(127 * denominator, SUM_MAX))
            add(total, denominator, "spot_domain")
        else:
            total = random_generator.randint(SUM_MIN, SUM_MAX)
            add(total, random_generator.randint(0, DENOMINATOR_MAX),
                "spot_full")

    in_domain_count = 0
    with open(output_path, "w") as output_file:
        for total, denominator, point_class in points:
            expected_00 = model(total, denominator, 0)
            expected_11 = model(total, denominator, 1)
            in_domain_count += expected_00 is not None
            expected_00_text = "x" if expected_00 is None else expected_00
            output_file.write(f"{total} {denominator} {expected_00_text} "
                              f"{expected_11} {point_class}\n")
    class_counts = {}
    for _, _, point_class in points:
        class_counts[point_class] = class_counts.get(point_class, 0) + 1
    class_summaries = []
    for point_class, count in sorted(class_counts.items()):
        class_summaries.append(f"{point_class}:{count}")
    print(f"RESULT edges points={len(points)} "
          f"in_domain_00={in_domain_count} classes="
          + ",".join(class_summaries))
    return 0


def main() -> int:
    """Parse the command and run it."""
    parser = argparse.ArgumentParser()
    parser.add_argument("cmd", choices=["selftest", "edges"])
    parser.add_argument("--random", type=int, default=4000)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--out")
    args = parser.parse_args()
    if args.cmd == "selftest":
        return selftest()
    return edges(args.random, args.seed, args.out)


if __name__ == "__main__":
    sys.exit(main())
