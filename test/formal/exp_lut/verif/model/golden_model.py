#!/usr/bin/env python3
"""Independent golden model for exp_lut (softmax exponent weight).

SPEC.md section 3. The model is computed from the mathematical
definition, not from the RTL's table or its barrel shifter:

    D'  = round_half_up(D / 2^shift) = floor(D / 2^shift + 1/2)
          (exact rationals)
    W   = round(255 * e^(-D' / 4))
          (exact enough, see below)

with D an unsigned 22-bit integer and shift 0..15. For shift = 0,
floor(D + 1/2) = D, so "no rounding at shift 0" is not a special case.

Rounding of W: 255 * e^(-k/4) is irrational for k >= 1 (k = 0 gives
exactly 255), so it is never a tie; the model checks that every value for
k = 0..63 is at least TIE_MARGIN away from a half-integer, so
round-half-up, round-half-even and round-half-away give the same W.
e^x is evaluated twice, with Python's math.exp (double) and with
decimal.Decimal at 60 digits; both must give the same W. For k >= 25,
W = 0 follows from monotonicity: 255 * e^(-25/4) = 0.4923... < 1/2 and
e^(-k/4) decreases in k.

Where the RTL (and its header) is the specification rather than
mathematics:
  S1 the constants 255 (scale) and 4 (D' units per nat), the 8-bit
     unsigned output;
  S2 round half UP for D' (ties D mod 2^shift = 2^(shift-1) go up), the
     chosen rule;
  S3 D is unsigned (the controller's signed score bits are read as an
     unsigned number; D[21] = 1 therefore gives D' >= 2^6 and W = 0);
  S4 W = 0 is the result for every D' >= 25 (follows from the math, also
     stated by the RTL);
  S5 REGISTERED = 1 handshake: synchronous active-low reset clears done
     and W, done is `start` delayed by one clock, W loads on start and
     holds otherwise (no math source);
  S6 REGISTERED = 0: W combinational in (D, shift), done = start.

Subcommands
  selftest                          known-answer tests and
                                    self-consistency, plus agreement with
                                    the project's
                                    python/src/attention_model.py
  intervals --out F                 expected function as maximal constant
                                    intervals: lines "shift lo hi W"
                                    (decimal); every D in [0, 2^22) for
                                    every shift is in exactly one line
  vhdr --out F                      Verilog include for the formal
                                    harness: functions ref_wtab(k)
                                    (W for D' = k, k = 0..63) and
                                    ref_thr(shift, k) (smallest D with
                                    D' >= k, k = 1..25)
  edges --random K --seed S --out F
                                    combinational edge cases plus K
                                    fixed-seed random spot checks, lines
                                    "D shift W class" (hex D, decimal
                                    shift, W; class names the edge-case
                                    family, SPEC section 4)
  vectors --random K --seed S --out F
                                    REGISTERED = 1 cycle stimulus with
                                    expected outputs, lines
                                    "rst_n start D shift done W" (hex;
                                    W = x while unknown, i.e. before the
                                    first reset or start)
"""
import argparse
import decimal
import math
import os
import random
import sys
from fractions import Fraction

D_WIDTH = 22
D_MAX = (1 << D_WIDTH) - 1
SHIFTS = range(16)
SCALE = 255
# D' units per nat.
STEPS_PER_NAT = 4
# Minimum distance of 255 e^(-k/4) from a half-integer.
TIE_MARGIN = 1e-3
# Table range used by the generated include (k = 0..63).
TABLE_SIZE = 64
SCORE_MIN = 64 * (-128 * 127)   # -1040384
SCORE_MAX = 64 * (-128 * -128)  # 1048576
# 2088960: the largest D the controller can consume.
D_CONTROLLER_MAX = SCORE_MAX - SCORE_MIN

decimal.getcontext().prec = 60


def d_prime(d: int, shift: int) -> int:
    """Return round_half_up(d / 2^shift) on exact rationals."""
    if not (0 <= d <= D_MAX and 0 <= shift <= 15):
        raise ValueError((d, shift))
    rounded = Fraction(d, 1 << shift) + Fraction(1, 2)
    return rounded.numerator // rounded.denominator


def _weight_float(step: int) -> int:
    """W for D' = step, with math.exp."""
    exact = SCALE * math.exp(-step / STEPS_PER_NAT)
    return math.floor(exact + 0.5)


def _weight_decimal(step: int) -> int:
    """W for D' = step, with 60-digit decimal.Decimal."""
    exponent = decimal.Decimal(-step) / decimal.Decimal(STEPS_PER_NAT)
    exact = decimal.Decimal(SCALE) * exponent.exp()
    return int((exact + decimal.Decimal("0.5")).to_integral_value(
        rounding=decimal.ROUND_FLOOR))


def _tie_margin(step: int) -> float:
    """Distance of 255 e^(-step/4) from the nearest half-integer."""
    exact = SCALE * math.exp(-step / STEPS_PER_NAT)
    return abs((exact - math.floor(exact)) - 0.5)


def weight_of_d_prime(step: int) -> int:
    """W for D' = step (step >= 0)."""
    if step >= 25:
        # Monotonicity bound, checked in selftest.
        return 0
    float_weight, decimal_weight = _weight_float(step), _weight_decimal(step)
    if float_weight != decimal_weight:
        raise AssertionError(f"float and decimal exp disagree at k={step}: "
                             f"{float_weight} {decimal_weight}")
    return float_weight


def weight(d: int, shift: int) -> int:
    """W for input D at the given shift."""
    return weight_of_d_prime(d_prime(d, shift))


def threshold(shift: int, step: int) -> int:
    """Smallest D with D' >= step (step >= 1).

    From D/2^s + 1/2 >= k  <=>  D >= k*2^s - 2^s/2. Ceiling of a rational,
    computed with Fraction (not the RTL's add-and-shift).
    """
    bound = Fraction(step * (1 << shift)) - Fraction(1 << shift, 2)
    return -((-bound.numerator) // bound.denominator)


def intervals():
    """Maximal runs of constant W over D = 0..D_MAX for each shift.

    Returns a list of (shift, low, high, W).
    """
    runs = []
    for shift in SHIFTS:
        low, step = 0, 0
        current_run = None
        while low <= D_MAX:
            # First D of D' = step + 1.
            next_threshold = threshold(shift, step + 1)
            high = min(D_MAX, next_threshold - 1)
            run_weight = weight_of_d_prime(step)
            if run_weight == 0:
                # W = 0 for every larger D' (monotone).
                high = D_MAX
            if high >= low:
                if current_run and current_run[3] == run_weight:
                    current_run[2] = high
                else:
                    if current_run:
                        runs.append(tuple(current_run))
                    current_run = [shift, low, high, run_weight]
            low = high + 1
            step += 1
        runs.append(tuple(current_run))
    return runs


def intervals_for_shift(all_intervals, shift):
    """Return the intervals of one shift, in order."""
    rows = []
    for row in all_intervals:
        if row[0] == shift:
            rows.append(row)
    return rows


# ------------------------------------------------------------------ selftest
def selftest() -> int:
    """Check known answers, both formulations and the project model."""
    mismatches = 0

    def check(condition, message):
        """Count and print a failed check."""
        nonlocal mismatches
        if not condition:
            mismatches += 1
            print("FAIL", message)

    # Hand-derived known answers (from e and the definition, not from the
    # RTL table).
    known_weights = {
        0: 255,          # 255 e^0
        4: 94,           # 255 / e      = 93.81
        8: 35,           # 255 / e^2    = 34.51
        12: 13,          # 255 / e^3    = 12.70
        16: 5,           # 255 / e^4    = 4.67
        20: 2,           # 255 / e^5    = 1.72
        24: 1,           # 255 / e^6    = 0.632
        25: 0,           # 255 e^-6.25  = 0.4923
        2: 155,          # 255 / sqrt(e) = 154.66
        1: 199,          # 255 e^-0.25  = 198.59
    }
    for step, expected in known_weights.items():
        check(weight_of_d_prime(step) == expected,
              f"KAT W(D'={step}) = {weight_of_d_prime(step)}, "
              f"expected {expected}")
    known_d_primes = [
        ((0, 0), 0), ((7, 0), 7), ((1, 1), 1), ((2, 2), 1), ((1, 2), 0),
        ((3, 2), 1), ((5, 2), 1), ((6, 2), 2), ((D_MAX, 15), 128),
        ((D_MAX, 0), D_MAX), ((3 << 14, 15), 2), (((3 << 14) - 1, 15), 1),
        ((1 << 20, 15), 32),
    ]
    for (d, shift), expected in known_d_primes:
        check(d_prime(d, shift) == expected,
              f"KAT D'({d},{shift}) = {d_prime(d, shift)}, "
              f"expected {expected}")
    # Exact ties go up (S2).
    for shift in range(1, 16):
        check(d_prime(1 << (shift - 1), shift) == 1,
              f"tie at shift {shift} not rounded up")
        check(d_prime((1 << (shift - 1)) - 1, shift) == 0,
              f"below tie at shift {shift}")

    # Rounding of W is unambiguous; the two exp evaluations agree;
    # monotone bound for 25+.
    minimum_margin = None
    for step in range(1, TABLE_SIZE):
        margin = _tie_margin(step)
        if minimum_margin is None or margin < minimum_margin:
            minimum_margin = margin
    check(minimum_margin >= TIE_MARGIN,
          f"W tie margin {minimum_margin} < {TIE_MARGIN}")
    for step in range(TABLE_SIZE):
        check(_weight_float(step) == _weight_decimal(step),
              f"float/decimal disagree at {step}")
    check(SCALE * math.exp(-25 / STEPS_PER_NAT) < 0.5,
          "monotone bound 255 e^-6.25 < 0.5")
    all_zero_from_25 = True
    for step in range(25, TABLE_SIZE):
        if _weight_decimal(step) != 0:
            all_zero_from_25 = False
            break
    check(all_zero_from_25, "W(k >= 25) must be 0")
    is_monotone = True
    for step in range(TABLE_SIZE - 1):
        if _weight_decimal(step) < _weight_decimal(step + 1):
            is_monotone = False
            break
    check(is_monotone, "W monotone")
    all_positive_below_25 = True
    for step in range(25):
        if weight_of_d_prime(step) <= 0:
            all_positive_below_25 = False
            break
    check(all_positive_below_25, "W(k < 25) > 0")

    # threshold(): consistent with d_prime() (two formulations of the
    # rounding).
    for shift in SHIFTS:
        for step in range(1, 40):
            bound = threshold(shift, step)
            if bound <= D_MAX:
                check(d_prime(bound, shift) >= step,
                      f"thr({shift},{step})={bound}: "
                      f"D' {d_prime(bound, shift)} < {step}")
            if 0 <= bound - 1 <= D_MAX:
                check(d_prime(bound - 1, shift) < step,
                      f"thr({shift},{step})-1: D' >= {step}")

    # d_prime(): Fraction definition vs an independent integer formulation
    # (2D + 2^s) // 2^(s+1), for every D < 4096 and every shift, plus
    # 20,000 random D.
    random_generator = random.Random(1)
    test_inputs = list(range(4096))
    for _ in range(20000):
        test_inputs.append(random_generator.randrange(D_MAX + 1))
    test_inputs.append(D_MAX)
    for shift in SHIFTS:
        for d in test_inputs:
            integer_form = (2 * d + (1 << shift)) // (1 << (shift + 1))
            if d_prime(d, shift) != integer_form:
                check(False, f"dprime({d},{shift}) formulations disagree")
                break

    # intervals: contiguous cover of [0, D_MAX] per shift, W
    # non-increasing, agree with weight().
    all_intervals = intervals()
    for shift in SHIFTS:
        rows = intervals_for_shift(all_intervals, shift)
        check(rows[0][1] == 0 and rows[-1][2] == D_MAX,
              f"intervals shift {shift} do not cover")
        for previous_row, row in zip(rows, rows[1:]):
            check(row[1] == previous_row[2] + 1 and row[3] < previous_row[3],
                  f"intervals shift {shift} gap/order {previous_row} {row}")
        for _, low, high, expected in rows:
            for d in {low, high, (low + high) // 2, min(high, low + 1),
                      max(low, high - 1)}:
                check(weight(d, shift) == expected,
                      f"interval ({shift},{low},{high},{expected}) at {d}: "
                      f"{weight(d, shift)}")
    for _ in range(20000):
        d = random_generator.randrange(D_MAX + 1)
        shift = random_generator.randrange(16)
        # The W of the interval that contains d.
        for row in all_intervals:
            if row[0] == shift and row[1] <= d <= row[2]:
                expected = row[3]
                break
        else:
            expected = None
        check(weight(d, shift) == expected,
              f"random interval check {d},{shift}")

    # The project's own Python model (python/src/attention_model.py,
    # exp_weight with score_round=True), which the RTL header says it must
    # match: every interval boundary +-1 and 2,000 random points per shift,
    # over the D range that model accepts.
    root = os.path.abspath(os.path.join(os.path.dirname(__file__),
                                        *[".."] * 5))
    sys.path.insert(0, os.path.join(root, "python", "src"))
    project_point_count = 0
    try:
        import attention_model  # noqa: E402
        for shift in SHIFTS:
            test_points = set()
            for _, low, high, _ in intervals_for_shift(all_intervals,
                                                       shift):
                test_points |= {low - 1, low, low + 1,
                                high - 1, high, high + 1}
            for _ in range(2000):
                test_points.add(
                    random_generator.randrange(D_CONTROLLER_MAX + 1))
            in_range_points = []
            for point in test_points:
                if 0 <= point <= D_CONTROLLER_MAX:
                    in_range_points.append(point)
            for d in sorted(in_range_points):
                try:
                    reference = attention_model.exp_weight(
                        d, 0, score_shift=shift, score_round=True)
                except (AssertionError, ValueError):
                    continue
                project_point_count += 1
                check(reference == weight(d, shift),
                      f"python/src exp_weight({d},0,shift={shift})="
                      f"{reference} != {weight(d, shift)}")
    except ImportError as error:
        check(False, f"cannot import python/src/attention_model.py: {error}")
    check(project_point_count > 10000,
          f"too few project-model comparisons ({project_point_count})")
    print(f"RESULT selftest kat_w={len(known_weights)} "
          f"kat_dp={len(known_d_primes)} "
          f"tie_margin_min={minimum_margin:.4f} "
          f"intervals={len(all_intervals)} "
          f"project_model_points={project_point_count} "
          f"mismatches={mismatches}")
    return 1 if mismatches else 0


# ------------------------------------------------------------------ outputs
def write_intervals(path):
    """Write the constant-W intervals, one per line."""
    all_intervals = intervals()
    with open(path, "w") as output_file:
        for shift, low, high, run_weight in all_intervals:
            output_file.write(f"{shift} {low} {high} {run_weight}\n")
    print(f"RESULT intervals lines={len(all_intervals)}")


def write_verilog_header(path):
    """Write the ref_wtab and ref_thr Verilog functions."""
    with open(path, "w") as output_file:
        output_file.write("// generated by model/golden_model.py vhdr "
                          "from the mathematical definition\n")
        output_file.write("function [7:0] ref_wtab(input [5:0] k);\n"
                          "  case (k)\n")
        for step in range(TABLE_SIZE):
            output_file.write(f"    6'd{step}: ref_wtab = "
                              f"8'd{weight_of_d_prime(step)};\n")
        output_file.write("    default: ref_wtab = 8'd0;\n  endcase\n"
                          "endfunction\n")
        output_file.write("function [22:0] ref_thr(input [3:0] s, "
                          "input [4:0] k);\n  case ({s, k})\n")
        for shift in SHIFTS:
            for step in range(1, 26):
                output_file.write(f"    {{4'd{shift}, 5'd{step}}}: "
                                  f"ref_thr = 23'd{threshold(shift, step)};"
                                  f"\n")
        output_file.write("    default: ref_thr = 23'h7fffff;\n  endcase\n"
                          "endfunction\n")
    print(f"RESULT vhdr wtab={TABLE_SIZE} thresholds={16 * 25}")


def edge_points():
    """Directed edge cases for the combinational function.

    SPEC section 4. Returns a list of (D, shift, class).
    """
    points = []
    # W changes at D' = k for each k in this list.
    transitions = []
    for step in range(1, 26):
        if weight_of_d_prime(step) != weight_of_d_prime(step - 1):
            transitions.append(step)
    fixed_inputs = [
        0, 1, 2, 3, (1 << 20) - 1, 1 << 20, (1 << 20) + 1, (1 << 21) - 1,
        1 << 21, (1 << 21) + 1, D_MAX - 1, D_MAX, D_CONTROLLER_MAX,
        D_CONTROLLER_MAX + 1,
    ]

    def add(d, shift, point_class):
        """Add a point if D is in range."""
        if 0 <= d <= D_MAX:
            points.append((d, shift, point_class))

    for shift in SHIFTS:
        half_step = (1 << shift) >> 1
        # D' boundaries, including the zero-region edge.
        for step in (0, 1, 24, 25):
            bound = threshold(shift, step) if step else 0
            for offset in (-1, 0, 1):
                add(bound + offset, shift, "dprime_edge")
        # Every output transition point.
        for step in transitions:
            bound = threshold(shift, step)
            for offset in (-1, 0, 1):
                add(bound + offset, shift, "transition")
        # Rounding: k*2^s +- 1 and (2k+1)*2^(s-1) +- 0/1.
        for step in range(0, 34):
            for offset in (-1, 1):
                add(step * (1 << shift) + offset, shift, "half_way")
            if shift:
                midpoint = (2 * step + 1) * half_step
                for offset in (-1, 0, 1):
                    add(midpoint + offset, shift, "half_way")
        # Extremes of D.
        for d in fixed_inputs:
            add(d, shift, "fixed")
        add(threshold(shift, 25) - 1, shift, "last_nonzero")
        # D[21] = 1 classes: low bits that alone would give every D'
        # (masked to 0).
        for step in list(range(25)) + [25, 31, 32]:
            bound = threshold(shift, step) if step else 0
            add((1 << 21) | bound, shift, "d21_set")
            add((1 << 21) | (1 << 20) | bound, shift, "d21_d20_set")
            add((1 << 20) | bound, shift, "d20_set")
        for d in ((1 << 21) | ((1 << 21) - 1), (1 << 21) | 0x155555,
                  (1 << 21) | 0x0AAAAA):
            add(d, shift, "d21_set")
    return points


def write_edges(path, random_count, seed):
    """Write the edge points plus random spot checks with expected W."""
    random_generator = random.Random(seed)
    points = edge_points()
    # Fixed-seed spot checks.
    for _ in range(random_count):
        shift = random_generator.randrange(16)
        draw = random_generator.random()
        if draw < 0.5:
            # The non-zero region and its edge.
            d = random_generator.randrange(
                min(D_MAX, threshold(shift, 27)) + 1)
        elif draw < 0.75:
            # The range the controller consumes.
            d = random_generator.randrange(D_CONTROLLER_MAX + 1)
        else:
            # Full 22-bit, half of it D[21] = 1.
            d = random_generator.randrange(D_MAX + 1)
        points.append((d, shift, "random"))
    class_counts = {}
    with open(path, "w") as output_file:
        for d, shift, point_class in points:
            output_file.write(f"{d:06x} {shift} {weight(d, shift)} "
                              f"{point_class}\n")
            class_counts[point_class] = class_counts.get(point_class, 0) + 1
    class_summaries = []
    for point_class, count in sorted(class_counts.items()):
        class_summaries.append(f"{point_class}={count}")
    print(f"RESULT edges points={len(points)} " + " ".join(class_summaries))


def write_vectors(path, random_count, seed):
    """Write REGISTERED = 1 cycle stimulus with expected done and W."""
    random_generator = random.Random(seed)
    all_intervals = intervals()
    # Every interval endpoint, per shift, sorted.
    boundaries = {}
    for shift in SHIFTS:
        endpoints = set()
        for row in all_intervals:
            if row[0] == shift:
                endpoints.add(row[1])
                endpoints.add(row[2])
        boundaries[shift] = sorted(endpoints)
    rows = []
    # Expected W register; None until the first reset or start.
    weight_register = None

    def clock_cycle(reset_n, start, d, shift):
        """Apply one cycle to the model and record the expected outputs."""
        nonlocal weight_register
        d &= D_MAX
        shift &= 15
        done = 1 if (reset_n and start) else 0
        if not reset_n:
            weight_register = 0
        elif start:
            weight_register = weight(d, shift)
        rows.append((reset_n, start, d, shift, done, weight_register))

    def random_d(shift):
        """Draw a D from one of several distributions."""
        draw = random_generator.random()
        if draw < 0.35:
            # Near an interval boundary.
            boundary = random_generator.choice(boundaries[shift])
            return min(D_MAX, max(0, boundary
                                  + random_generator.randint(-2, 2)))
        if draw < 0.55:
            return random_generator.randrange(
                min(D_MAX, threshold(shift, 26)) + 1)
        if draw < 0.75:
            return random_generator.randrange(D_CONTROLLER_MAX + 1)
        if draw < 0.85:
            # D[21] set.
            return random_generator.randrange(1 << 21, 1 << 22)
        return random_generator.randrange(D_MAX + 1)

    # Power-up: W unknown until the first start or reset.
    for _ in range(3):
        clock_cycle(1, 0, random_generator.randrange(D_MAX + 1),
                    random_generator.randrange(16))
    # Start before any reset.
    clock_cycle(1, 1, 5, 0)
    clock_cycle(1, 0, 0, 0)
    # Reset wins over start.
    clock_cycle(0, 1, 0, 0)
    clock_cycle(1, 0, 0, 0)
    # Every D' 0..33 at every shift, at, below and above each tie.
    for shift in SHIFTS:
        for step in range(34):
            for offset in (-1, 0, 1):
                bound = threshold(shift, step) if step else 0
                d = bound + offset
                if 0 <= d <= D_MAX:
                    clock_cycle(1, 1, d, shift)
        clock_cycle(1, 1, D_MAX, shift)
        clock_cycle(1, 1, 1 << 21, shift)
        clock_cycle(1, 1, (1 << 20) - 1, shift)
    # Hold with changing inputs.
    for _ in range(64):
        clock_cycle(1, 1, random_generator.randrange(64), 0)
        for _ in range(random_generator.randint(1, 6)):
            clock_cycle(1, 0, random_generator.randrange(D_MAX + 1),
                        random_generator.randrange(16))
    clock_cycle(0, 0, 0, 0)
    for _ in range(4):
        clock_cycle(1, 0, random_generator.randrange(D_MAX + 1),
                    random_generator.randrange(16))
    # Random regimes.
    while len(rows) < random_count + 6000:
        start_probability = random_generator.choice(
            [0.0, 0.1, 0.5, 0.9, 1.0])
        reset_probability = random_generator.choice([0.0, 0.0, 0.01, 0.1])
        for _ in range(random_generator.randint(20, 500)):
            shift = random_generator.randrange(16)
            reset_n = 0 if random_generator.random() < reset_probability else 1
            start = 1 if random_generator.random() < start_probability else 0
            clock_cycle(reset_n, start, random_d(shift), shift)
    with open(path, "w") as output_file:
        for reset_n, start, d, shift, done, expected_weight in rows:
            if expected_weight is None:
                weight_text = "x"
            else:
                weight_text = f"{expected_weight:02x}"
            output_file.write(f"{reset_n} {start} {d:06x} {shift:x} {done} "
                              f"{weight_text}\n")
    known_count = 0
    for row in rows:
        if row[5] is not None:
            known_count += 1
    print(f"RESULT vectors written={len(rows)} checked_values={known_count}")


def main():
    """Parse the subcommand and run it."""
    parser = argparse.ArgumentParser()
    parser.add_argument("cmd", choices=["selftest", "intervals", "vhdr",
                                        "edges", "vectors"])
    parser.add_argument("--out")
    parser.add_argument("--random", type=int, default=200000)
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    if args.cmd == "selftest":
        return selftest()
    if not args.out:
        parser.error("--out required")
    if args.cmd == "intervals":
        write_intervals(args.out)
    elif args.cmd == "vhdr":
        write_verilog_header(args.out)
    elif args.cmd == "edges":
        write_edges(args.out, args.random, args.seed)
    else:
        write_vectors(args.out, args.random, args.seed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
