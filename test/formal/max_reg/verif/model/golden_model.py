#!/usr/bin/env python3
"""Independent golden model for max_reg.

max_reg is a 22-bit signed running maximum with no reset.

Reference semantics (SPEC.md section 3), on Python's unbounded signed
integers:
  one step   M' = S_in  if en and (first or S_in > M)   else M
             (R1 to R5)
  sequence   after a cycle with en = first = 1, M equals max() of every
             S_in accepted (en = 1) since the most recent such cycle,
             including it (R7)
Before the first `first` load M is unknown (None): the model never
predicts it (R6, R8). The model does not use the RTL's bit-level
comparator; values are converted from 22-bit two's complement with an
explicit subtraction and compared as Python ints.

Subcommands
  selftest                              known-answer tests and model
                                        self-consistency
  vectors --random K --seed S --out F   cycle-by-cycle stimulus with
                                        expected M, as "first en S_in M"
                                        (hex, M = 'x' when unknown):
                                        directed corners + controller-style
                                        sequences + K cycles of
                                        unconstrained random sequences
"""
import argparse
import random
import sys

WIDTH = 22
MASK = (1 << WIDTH) - 1
MIN_VALUE = -(1 << (WIDTH - 1))     # -2097152, 22'h200000
MAX_VALUE = (1 << (WIDTH - 1)) - 1  # 2097151, 22'h1FFFFF
# INT8 score range used by the controller.
SCORE_MIN = 64 * (-128 * 127)       # -1040384
SCORE_MAX = 64 * (-128 * -128)      # 1048576


def to_signed(bits: int) -> int:
    """Interpret the low 22 bits of `bits` as two's complement."""
    bits &= MASK
    return bits - (1 << WIDTH) if bits >= (1 << (WIDTH - 1)) else bits


def to_bits(value: int) -> int:
    """Encode a signed value as 22-bit two's complement."""
    if not MIN_VALUE <= value <= MAX_VALUE:
        raise ValueError(f"value {value} out of 22-bit signed range")
    return value & MASK


def step(maximum, first: int, enable: int, score: int):
    """One clock edge; return the next M.

    `maximum` is the current M (signed int) or None (unknown); `score` is
    S_in, signed.
    """
    if enable and first:
        return score
    if enable and maximum is not None and score > maximum:
        return score
    if enable and maximum is None:
        # The compare against an unknown M has an unknown result.
        return None
    return maximum


class Sequence:
    """Sequence-level reference (R7).

    Keeps the list of scores accepted since the last first load; the
    expected M is max(list). Kept as a list (not a running compare) so it
    is a different formulation from step(); long lists are compacted to
    their max, which max() preserves.
    """

    def __init__(self):
        """Start with no first load seen (M unknown)."""
        self.accepted_scores = None

    def clock(self, first: int, enable: int, score: int):
        """Apply one clock edge."""
        if enable and first:
            self.accepted_scores = [score]
        elif enable and self.accepted_scores is not None:
            self.accepted_scores.append(score)
            if len(self.accepted_scores) > 64:
                self.accepted_scores = [max(self.accepted_scores)]

    def expected(self):
        """Return the expected M, or None while it is unknown."""
        if self.accepted_scores is None:
            return None
        return max(self.accepted_scores)


# ---------------------------------------------------------------- self test
def selftest() -> int:
    """Check conversions, known answers and step() against Sequence."""
    mismatches = 0
    conversions = [
        (0x000000, 0), (0x000001, 1), (0x1FFFFF, MAX_VALUE),
        (0x200000, MIN_VALUE), (0x3FFFFF, -1), (0x200001, MIN_VALUE + 1),
        (0x0F0000, 983040), (0x300000, -1048576),
    ]
    for bits, value in conversions:
        if to_signed(bits) != value or to_bits(value) != bits:
            print(f"CONV FAIL {bits:#x} {value}")
            mismatches += 1
    # (M, first, en, S, expected M'), hand-computed.
    known_answers = [
        # en = 0 holds, also with first.
        (0, 0, 0, 5, 0), (0, 1, 0, 5, 0),
        # Greater updates, smaller holds.
        (0, 0, 1, 5, 5), (5, 0, 1, 0, 5),
        # Tie: unchanged.
        (5, 0, 1, 5, 5),
        # first overrides the compare.
        (5, 1, 1, -7, -7),
        # Signed, not unsigned.
        (-1, 0, 1, 0, 0), (0, 0, 1, -1, 0),
        (MIN_VALUE, 0, 1, MAX_VALUE, MAX_VALUE),
        (MAX_VALUE, 0, 1, MIN_VALUE, MAX_VALUE),
        (MIN_VALUE, 0, 1, MIN_VALUE, MIN_VALUE),
        (MAX_VALUE, 0, 1, MAX_VALUE, MAX_VALUE),
        (MAX_VALUE, 1, 1, MIN_VALUE, MIN_VALUE),
        (MIN_VALUE, 0, 1, MIN_VALUE + 1, MIN_VALUE + 1),
        (-1040384, 0, 1, 1048576, 1048576), (None, 0, 0, 3, None),
        (None, 1, 1, 3, 3),
        (None, 0, 1, 3, None),
    ]
    for maximum, first, enable, score, expected in known_answers:
        actual = step(maximum, first, enable, score)
        if actual != expected:
            print(f"KAT FAIL M={maximum} first={first} en={enable} "
                  f"S={score} got={actual} exp={expected}")
            mismatches += 1
    # step() iterated from a first load equals max() of the accepted list
    # (two formulations).
    random_generator = random.Random(11)
    for trial in range(3000):
        sequence, maximum = Sequence(), None
        for _ in range(random_generator.randrange(1, 40)):
            first = int(random_generator.random() < 0.15)
            enable = int(random_generator.random() < 0.7)
            score = random_generator.choice([
                random_generator.randint(MIN_VALUE, MAX_VALUE),
                random_generator.randint(-3, 3), MIN_VALUE, MAX_VALUE])
            maximum = step(maximum, first, enable, score)
            sequence.clock(first, enable, score)
            if (sequence.expected() is not None
                    and maximum != sequence.expected()):
                print(f"SEQ FAIL trial={trial} step={maximum} "
                      f"seq={sequence.expected()}")
                mismatches += 1
                break
    print(f"RESULT selftest conv={len(conversions)} kat={len(known_answers)} "
          f"seq_trials=3000 mismatches={mismatches}")
    return 1 if mismatches else 0


# ---------------------------------------------------------------- stimulus
def directed_stimulus(random_generator):
    """Yield directed corners as (first, en, S).

    Expected values come from Sequence.
    """
    # Power-up preamble: no first load yet; en = 1 with first = 0.
    for score in (0, MAX_VALUE, MIN_VALUE, -1, 1, 12345):
        yield 0, 1, score
    # first without en does nothing.
    yield 1, 0, MAX_VALUE
    yield 0, 0, MIN_VALUE

    def load(value):
        """Return the cycles that load M = value (first = en = 1)."""
        return [(1, 1, value)]

    corners = [
        MIN_VALUE, MIN_VALUE + 1, -2, -1, 0, 1, 2, MAX_VALUE - 1, MAX_VALUE,
        SCORE_MIN, SCORE_MAX, -(1 << 20), (1 << 20) - 1, 1 << 20,
        -(1 << 20) - 1,
    ]
    cycles = []
    # Every ordered pair of corner values: load M = a, then offer b
    # (non-first), then offer b with en = 0, then with first = 1 and
    # en = 0, then a first load of b.
    for a in corners:
        for b in corners:
            cycles += load(a) + [(0, 0, b), (1, 0, b), (0, 1, b), (0, 1, a),
                                 (0, 0, MAX_VALUE)]
            cycles += load(a) + [(1, 1, b), (0, 1, a)]
    # Single-bit differences at every bit, both directions, around several
    # bases.
    for base in (0, -1, MIN_VALUE, MAX_VALUE, 0x0AAAAA, to_signed(0x355555),
                 SCORE_MIN, SCORE_MAX):
        for bit in range(WIDTH):
            other = to_signed(to_bits(base) ^ (1 << bit))
            cycles += load(base) + [(0, 1, other)]
            cycles += load(other) + [(0, 1, base)]
            for direction in (-1, 1):
                value = base + direction * (1 << bit)
                if MIN_VALUE <= value <= MAX_VALUE:
                    cycles += load(base) + [(0, 1, value), (0, 1, base)]
    # Ties and near ties.
    for value in corners:
        cycles += load(value) + [(0, 1, value), (0, 1, value),
                                 (0, 0, value)]
        if value > MIN_VALUE:
            cycles += [(0, 1, value - 1)]
        if value < MAX_VALUE:
            cycles += [(0, 1, value + 1)]
    # Monotone up and down runs, repeated firsts.
    ascending = sorted(random_generator.sample(range(SCORE_MIN, SCORE_MAX),
                                               40))
    cycles += load(ascending[0])
    for value in ascending[1:]:
        cycles.append((0, 1, value))
    cycles += load(ascending[-1])
    for value in reversed(ascending[:-1]):
        cycles.append((0, 1, value))
    for value in ascending:
        cycles.append((1, 1, value))
    for value in reversed(ascending):
        cycles.append((1, 1, value))
    cycles += [(1, 1, MAX_VALUE), (1, 1, MIN_VALUE), (0, 1, MIN_VALUE),
               (0, 0, MAX_VALUE)]
    for cycle in cycles:
        yield cycle


def controller_stimulus(random_generator, query_count):
    """Yield (first, en, S) as attention_controller drives max_reg.

    first = (token == 0) as a level, en = score_done && !second_pass as a
    one-cycle pulse per key; S_in carries MAC partial sums (arbitrary
    values) while en = 0. Continue runs (second_pass = 1 from start) never
    assert en, so M must hold the previous query's maximum.
    """
    started = False
    for _ in range(query_count):
        token_count = random_generator.randint(1, 16)
        continue_run = started and random_generator.random() < 0.25
        idle_cycles = random_generator.randint(1, 6)
        # IDLE: token = 0.
        for _ in range(idle_cycles):
            yield 1, 0, random_generator.randint(MIN_VALUE, MAX_VALUE)
        if not continue_run:
            started = True
            scores = []
            # Pass 1.
            for token in range(token_count):
                gap = random_generator.choice([
                    0, 1, 2, random_generator.randint(3, 12),
                    random_generator.randint(13, 40)])
                for _ in range(gap):
                    yield (int(token == 0), 0,
                           random_generator.randint(MIN_VALUE, MAX_VALUE))
                draw = random_generator.random()
                if draw < 0.1 and scores:
                    # Tie with an earlier score.
                    score = random_generator.choice(scores)
                elif draw < 0.2 and scores:
                    score = max(scores) + random_generator.choice([-1, 1])
                elif draw < 0.3:
                    score = random_generator.randint(MIN_VALUE, MAX_VALUE)
                else:
                    score = random_generator.randint(SCORE_MIN, SCORE_MAX)
                score = min(MAX_VALUE, max(MIN_VALUE, score))
                scores.append(score)
                yield int(token == 0), 1, score
        # Pass 2 (and the whole continue run).
        for token in range(token_count):
            for _ in range(random_generator.randint(0, 8)):
                yield (int(token == 0), 0,
                       random_generator.randint(MIN_VALUE, MAX_VALUE))
            # score_done, en = 0.
            yield (int(token == 0), 0,
                   random_generator.randint(MIN_VALUE, MAX_VALUE))
            # VALUE: token advances.
            for _ in range(random_generator.randint(0, 4)):
                yield 0, 0, random_generator.randint(MIN_VALUE, MAX_VALUE)


def unconstrained_stimulus(random_generator, cycle_count, model):
    """Yield random (first, en, S_in) with regime switching.

    Each regime picks new probabilities and a new value distribution.
    """
    cycle = 0
    while cycle < cycle_count:
        first_probability = random_generator.choice(
            [0.0, 1 / 64, 1 / 8, 0.5, 1.0])
        enable_probability = random_generator.choice([0.05, 0.5, 0.95, 1.0])
        value_mode = random_generator.randrange(6)
        regime_length = min(cycle_count - cycle,
                            random_generator.randint(50, 2000))
        for _ in range(regime_length):
            maximum = model.expected()
            if value_mode == 0 or maximum is None:
                # Uniform over the whole range.
                score = random_generator.randint(MIN_VALUE, MAX_VALUE)
            elif value_mode == 1:
                # Range corners.
                score = random_generator.choice(
                    [MIN_VALUE, MIN_VALUE + 1, -1, 0, 1, MAX_VALUE - 1,
                     MAX_VALUE])
            elif value_mode == 2:
                # Near the current maximum.
                score = min(MAX_VALUE, max(
                    MIN_VALUE, maximum + random_generator.randint(-3, 3)))
            elif value_mode == 3:
                # Equal to the maximum, or one bit away from it.
                if random_generator.random() < 0.5:
                    score = maximum
                else:
                    flipped_bit = 1 << random_generator.randrange(WIDTH)
                    score = to_signed(to_bits(maximum) ^ flipped_bit)
            elif value_mode == 4:
                # The controller's score range.
                score = random_generator.randint(SCORE_MIN, SCORE_MAX)
            else:
                # Sparse or dense bit patterns.
                if random_generator.random() < 0.5:
                    score = to_signed(random_generator.getrandbits(WIDTH)
                                      & random_generator.getrandbits(WIDTH))
                else:
                    score = to_signed(random_generator.getrandbits(WIDTH)
                                      | random_generator.getrandbits(WIDTH))
            first = int(random_generator.random() < first_probability)
            enable = int(random_generator.random() < enable_probability)
            yield first, enable, score
            cycle += 1


def generate_vectors(random_cycles: int, seed: int, path: str) -> None:
    """Write every stimulus cycle with the expected M after the edge."""
    random_generator = random.Random(seed)
    model = Sequence()
    vector_count = known_count = 0
    with open(path, "w") as vector_file:
        vector_file.write(f"# max_reg golden vectors random={random_cycles} "
                          f"seed={seed}\n")
        vector_file.write("# first en S_in M_after_edge "
                          "(hex; M = x while unknown)\n")

        def write_vector(first, enable, score):
            """Clock the model and write one vector line."""
            nonlocal vector_count, known_count
            model.clock(first, enable, score)
            expected = model.expected()
            if expected is None:
                expected_text = "x"
            else:
                expected_text = format(to_bits(expected), "06x")
            vector_file.write(f"{first} {enable} {to_bits(score):06x} "
                              f"{expected_text}\n")
            vector_count += 1
            known_count += expected is not None

        for cycle in directed_stimulus(random_generator):
            write_vector(*cycle)
        for cycle in controller_stimulus(random_generator, 3000):
            write_vector(*cycle)
        for cycle in unconstrained_stimulus(random_generator, random_cycles,
                                            model):
            write_vector(*cycle)
    print(f"RESULT vectors written={vector_count} "
          f"checked_values={known_count} file={path}")


def main() -> int:
    """Parse the subcommand and run it."""
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="cmd", required=True)
    subparsers.add_parser("selftest")
    vectors_parser = subparsers.add_parser("vectors")
    vectors_parser.add_argument("--random", type=int, default=200000)
    vectors_parser.add_argument("--seed", type=int, default=1)
    vectors_parser.add_argument("--out", required=True)
    args = parser.parse_args()
    if args.cmd == "selftest":
        return selftest()
    generate_vectors(args.random, args.seed, args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
