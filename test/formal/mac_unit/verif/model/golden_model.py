#!/usr/bin/env python3
"""Executable model of the mac_unit next-state equations (SPEC.md R1-R12).

Written from the SPEC with plain integer arithmetic. State: S (22 bits),
L (12 bits) and the ring of OUTPUTS 20-bit slots (slot 0 = head = O0);
None = unknown (power-up value, never written from inputs).

Commands:
  selftest                      checks the model against the high-level
                                meaning (SPEC 2): dot products (pass 1 and
                                pass 2), V accumulation per component, the
                                weight sum L, plus hand-computed single
                                steps.
  edges --outputs P --out FILE  edge-case + spot-check cycle vectors for
        [--random N --seed S]   sim/tb_edge.sv: one line per clock, inputs
                                then the expected CURRENT outputs (before
                                that clock's edge), each with a known flag.
  refpoints --out FILE          (state, inputs) -> (S_n, L_n, tail_n)
        [--random N --seed S]   points for sim/tb_ref.sv, which checks
                                formal/ref_mac_next.v against this model.
Every command prints a RESULT line and exits non-zero on a failure.
"""
import argparse
import hashlib
import random
import sys

MASK_20, MASK_22, MASK_12 = (1 << 20) - 1, (1 << 22) - 1, (1 << 12) - 1
# The mac_unit input ports, in the column order of the vector files.
INPUT_PORTS = ("accum_mode", "load", "subtract", "M", "score_en", "qi", "ki",
               "first", "accum_en", "W", "sel", "v", "bit_sel")


def sign_extend(value, width):
    """Interpret the low `width` bits of value as two's complement."""
    value &= (1 << width) - 1
    return value - (1 << width) if value >> (width - 1) else value


def bit_weight(bit):
    """Weight of bit `bit` of a two's-complement byte."""
    return -128 if bit == 7 else 1 << bit


def inputs(**port_values):
    """Return one clock's inputs: the given ports, every other port 0."""
    port_map = dict.fromkeys(INPUT_PORTS, 0)
    port_map.update(port_values)
    return port_map


def next_state(score, weight_sum, head_slot, port):
    """Return (S_n, L_n, tail_n).

    Computed from the current S, L, O0 (None = unknown) and the inputs
    `port`.
    """
    bit = port["bit_sel"]
    weight_of_bit = bit_weight(bit)
    # R6: the first token's MSB plane starts the component from 0.
    load_output = bool(port["accum_en"] and port["first"] and bit == 7)
    # R5: the V term W * v[b] * weight(b).
    if port["accum_en"] and (port["v"] >> bit) & 1:
        value_term = port["W"] * weight_of_bit
    else:
        value_term = 0
    if load_output:
        head = 0
    else:
        head = None if head_slot is None else sign_extend(head_slot, 20)
    accumulated = None if head is None else head + value_term
    # R7, R8: the slot written at the ring tail.
    if port["accum_mode"]:
        tail = None if accumulated is None else accumulated & MASK_20
    else:
        tail = head_slot
    if port["load"]:
        # R3.
        next_score = port["M"] & MASK_22 if port["subtract"] else 0
    elif port["score_en"]:
        if port["accum_mode"]:
            # R4.
            next_score = None if accumulated is None else (accumulated
                                                           & MASK_22)
        else:
            # R1, R2.
            k_bit = (port["ki"] >> bit) & 1
            product = sign_extend(port["qi"], 8) * (weight_of_bit
                                                    if k_bit else 0)
            if score is None:
                next_score = None
            else:
                delta = -product if port["subtract"] else product
                next_score = (sign_extend(score, 22) + delta) & MASK_22
    else:
        next_score = score
    if port["accum_en"] and port["sel"] == 0 and bit == 0:
        # R10.
        base = 0 if port["first"] else weight_sum
        next_weight_sum = (None if base is None
                           else (base + port["W"]) & MASK_12)
    else:
        next_weight_sum = weight_sum
    return next_score, next_weight_sum, tail


class Mac:
    """Cycle model of one mac_unit with OUTPUTS ring slots."""

    def __init__(self, outputs):
        """Power up with every register unknown."""
        self.outputs_count = outputs
        self.score = self.weight_sum = None
        self.ring = [None] * outputs

    def outputs(self):
        """Return the current (S, L, O0)."""
        return self.score, self.weight_sum, self.ring[0]

    def clock(self, port):
        """Apply one clock edge with inputs `port`."""
        assert 0 <= port["sel"] < self.outputs_count
        self.score, self.weight_sum, tail = next_state(
            self.score, self.weight_sum, self.ring[0], port)
        # R7: rotate.
        self.ring = self.ring[1:] + [tail]


# ---------------------------------------------------------------- programs
def score_row(query, key, subtract, start_value, random_generator,
              controller_form=True):
    """Controller-like score row (attention_controller lines 98-104).

    Per dimension 8 clocks without score_en (Q byte shifts in; load during
    dimension 0), then 8 clocks of K bits MSB first with score_en. ki is
    the serial bit replicated (controller_form) or the whole byte.
    """
    cycles = []
    for dimension, (query_byte, key_byte) in enumerate(zip(query, key)):
        for clock in range(8):
            cycles.append(inputs(
                load=int(dimension == 0), subtract=subtract, M=start_value,
                qi=random_generator.randrange(256),
                ki=random_generator.randrange(256), bit_sel=7 - clock,
                W=random_generator.randrange(256),
                v=random_generator.randrange(256),
                first=random_generator.randrange(2)))
        for clock in range(8):
            bit = 7 - clock
            key_bit = (key_byte >> bit) & 1
            if controller_form:
                key_input = 255 if key_bit else 0
            else:
                key_input = key_byte & 255
            cycles.append(inputs(
                score_en=1, subtract=subtract, M=start_value,
                qi=query_byte & 255, ki=key_input, bit_sel=bit,
                W=random_generator.randrange(256),
                v=random_generator.randrange(256),
                first=random_generator.randrange(2)))
    return cycles


def value_block(outputs, weight, value_row, first, controller_form=True):
    """One token's V block.

    Bit planes MSB first, components 0..P-1 within a plane; the ring head
    is component c in the clock with sel = c (block starts aligned).
    """
    cycles = []
    for clock in range(8):
        bit = 7 - clock
        for component in range(outputs):
            value_bit = (value_row[component] >> bit) & 1
            if controller_form:
                value_input = 255 if value_bit else 0
            else:
                value_input = value_row[component] & 255
            cycles.append(inputs(accum_mode=1, accum_en=1, first=int(first),
                                 W=weight, sel=component, bit_sel=bit,
                                 v=value_input))
    return cycles


def run(mac, cycles, trace=None, cycle_class="x"):
    """Clock `mac` through `cycles`, recording each cycle in `trace`."""
    for port in cycles:
        if trace is not None:
            trace.append((dict(port), mac.outputs(), cycle_class))
        mac.clock(port)


def dot(query, key):
    """Signed INT8 dot product of two byte lists."""
    total = 0
    for query_byte, key_byte in zip(query, key):
        total += sign_extend(query_byte, 8) * sign_extend(key_byte, 8)
    return total


def random_bytes(random_generator, count):
    """Return `count` random bytes."""
    values = []
    for _ in range(count):
        values.append(random_generator.randrange(256))
    return values


# ---------------------------------------------------------------- selftest
def selftest():
    """Check single steps and the dot-product / accumulation meaning."""
    failures, check_count = [], 0
    random_generator = random.Random(11)

    def check(name, actual, expected):
        """Record a failed comparison."""
        nonlocal check_count
        check_count += 1
        if actual != expected:
            failures.append(f"{name}: got {actual} want {expected}")

    # Hand-computed single steps (R1/R2 sign handling, R3, R5/R6, R10).
    check("score b7 add", next_state(0, 0, 0, inputs(
        score_en=1, qi=0x80, ki=0x80, bit_sel=7))[0], 16384)
    check("score b7 sub", next_state(0, 0, 0, inputs(
        score_en=1, subtract=1, qi=0x7F, ki=0x80, bit_sel=7))[0], 16256)
    check("score b0 neg", next_state(0, 0, 0, inputs(
        score_en=1, qi=0x80, ki=1, bit_sel=0))[0], (-128) & MASK_22)
    check("score kbit 0", next_state(5, 0, 0, inputs(
        score_en=1, qi=0x80, ki=0x7F, bit_sel=7))[0], 5)
    check("load sub", next_state(1, 0, 0, inputs(
        load=1, subtract=1, M=0x200000, score_en=1))[0], 0x200000)
    check("load 0", next_state(1, 0, 0, inputs(
        load=1, score_en=1, ki=255, qi=3))[0], 0)
    check("acc first b7", next_state(0, 0, 77, inputs(
        accum_mode=1, accum_en=1, first=1, bit_sel=7, W=255, v=0x80))[2],
        (-32640) & MASK_20)
    check("acc first b6", next_state(0, 0, 77, inputs(
        accum_mode=1, accum_en=1, first=1, bit_sel=6, W=255, v=0x40))[2],
        77 + 255 * 64)
    check("acc en0", next_state(0, 0, 77, inputs(
        accum_mode=1, accum_en=0, first=1, bit_sel=7, W=255, v=0xFF))[2], 77)
    check("score mode ring", next_state(0, 0, 77, inputs(
        accum_mode=0, accum_en=1, first=1, bit_sel=7, W=255, v=0xFF))[2], 77)
    check("L first", next_state(0, 100, 0, inputs(
        accum_en=1, first=1, W=9, bit_sel=0, sel=0))[1], 9)
    check("L add", next_state(0, 100, 0, inputs(
        accum_en=1, W=9, bit_sel=0, sel=0))[1], 109)
    check("L sel1", next_state(0, 100, 0, inputs(
        accum_en=1, W=9, bit_sel=0, sel=1))[1], 100)
    check("L wrap", next_state(0, 4090, 0, inputs(
        accum_en=1, W=9, bit_sel=0))[1], 3)
    check("S in accum", next_state(0, 0, (-5) & MASK_20, inputs(
        accum_mode=1, score_en=1, accum_en=1, bit_sel=7, v=0x80, W=1))[0],
        (-133) & MASK_22)

    # Semantics: dot products (pass 1 = sum, pass 2 = M - sum) and V
    # accumulation.
    for outputs in (2, 4, 8):
        for trial in range(6):
            if trial < 2:
                dimensions = 64
            else:
                dimensions = random_generator.choice((1, 2, 3, 5))
            if trial == 0:
                query, key = [0x80] * dimensions, [0x80] * dimensions
            elif trial == 1:
                query, key = [0x80] * dimensions, [0x7F] * dimensions
            else:
                query = random_bytes(random_generator, dimensions)
                key = random_bytes(random_generator, dimensions)
            if trial % 2:
                start_value = random_generator.randrange(1 << 22)
            else:
                start_value = 0x1FFFFF
            mac = Mac(outputs)
            run(mac, score_row(query, key, 0, start_value, random_generator,
                               trial % 2 == 0))
            check(f"P{outputs} pass1 dot", mac.score,
                  dot(query, key) & MASK_22)
            run(mac, score_row(query, key, 1, start_value, random_generator))
            check(f"P{outputs} pass2 M-dot", mac.score,
                  (sign_extend(start_value, 22) - dot(query, key)) & MASK_22)
            if trial < 2:
                token_count = 16
            else:
                token_count = random_generator.choice((1, 2, 3))
            if trial < 2:
                weights = [255] * token_count
            else:
                weights = random_bytes(random_generator, token_count)
            value_rows = []
            for _ in range(token_count):
                row = []
                for _ in range(outputs):
                    if trial < 2:
                        row.append(0x80 if trial == 0 else 0x7F)
                    else:
                        row.append(random_generator.randrange(256))
                value_rows.append(row)
            mac = Mac(outputs)
            for token in range(token_count):
                run(mac, value_block(outputs, weights[token],
                                     value_rows[token], token == 0,
                                     token % 2 == 0))
                # A score row between tokens (16 clocks).
                run(mac, score_row(query[:1], key[:1], 0, 0,
                                   random_generator))
            for component in range(outputs):
                expected = 0
                for token in range(token_count):
                    expected += weights[token] * sign_extend(
                        value_rows[token][component], 8)
                check(f"P{outputs} V comp {component}", mac.ring[component],
                      expected & MASK_20)
            check(f"P{outputs} L", mac.weight_sum, sum(weights) & MASK_12)
    for failure in failures[:20]:
        print("FAIL", failure)
    print(f"RESULT selftest checks={check_count} failures={len(failures)}")
    return 1 if failures else 0


# ---------------------------------------------------------------- edges
# Extreme byte, weight and start values.
EXTREME_BYTES = (0x80, 0x81, 0xFF, 0x00, 0x01, 0x7F, 0x55, 0xAA)
EXTREME_WEIGHTS = (0, 1, 127, 128, 255)
EXTREME_STARTS = (0x200000, 0x200001, 0x3FFFFF, 0, 1, 0x1FFFFF, 0x155555)


def edges(outputs, random_count, seed):
    """Run the edge-case program; return the trace of every clock."""
    random_generator = random.Random(seed)
    mac = Mac(outputs)
    trace = []
    # 0. Power-up: everything unknown; flush exactly as the controller
    # does.
    run(mac, [inputs(load=1)], trace, "flush")
    run(mac, value_block(outputs, 3, random_bytes(random_generator, outputs),
                         True), trace, "flush")
    assert None not in mac.outputs() and None not in mac.ring
    # 1. Controller-like rows: extremes and random, pass 1 and pass 2,
    # both ki forms.
    for trial in range(4):
        dimensions = 64 if trial == 0 else 4
        if trial == 0:
            query = [0x80] * dimensions
        else:
            query = []
            for _ in range(dimensions):
                query.append(random_generator.choice(EXTREME_BYTES))
        if trial == 0:
            key = [0x80] * dimensions
        else:
            key = []
            for _ in range(dimensions):
                key.append(random_generator.choice(EXTREME_BYTES))
        for subtract in (0, 1):
            run(mac, score_row(query, key, subtract,
                               random_generator.choice(EXTREME_STARTS),
                               random_generator, trial % 2 == 0),
                trace, "score_row")
    # 2. V accumulation of 16 tokens at the extremes (|O| = 522240), then
    # 3 random tokens; score rows between tokens (ring holds while
    # scoring), then a hold read-out.
    for extreme_value in (0x80, 0x7F):
        for token in range(16):
            run(mac, value_block(outputs, 255, [extreme_value] * outputs,
                                 token == 0, token % 2 == 0),
                trace, "v_extreme")
            query_byte = random_generator.randrange(256)
            key_byte = random_generator.randrange(256)
            run(mac, score_row([query_byte], [key_byte], token & 1, 0,
                               random_generator),
                trace, "v_extreme")
        readout = []
        for component in range(2 * outputs):
            readout.append(inputs(accum_mode=1, sel=component % outputs,
                                  W=255, v=255, bit_sel=component % 8,
                                  first=1))
        run(mac, readout, trace, "readout")
    for token in range(3):
        weight = random_generator.randrange(256)
        run(mac, value_block(outputs, weight,
                             random_bytes(random_generator, outputs),
                             token == 0),
            trace, "v_random")
    readout = []
    for component in range(outputs):
        readout.append(inputs(accum_mode=1, sel=component % outputs))
    run(mac, readout, trace, "readout")
    # 3. Single-step score extremes: every qi x ki extreme x bit_sel x
    # subtract, S reloaded.
    for start_value in EXTREME_STARTS:
        for subtract in (0, 1):
            run(mac, [inputs(load=1, subtract=1, M=start_value)], trace,
                "score_step")
            for query_byte in EXTREME_BYTES:
                for key_byte in EXTREME_BYTES[:4]:
                    for bit in range(8):
                        run(mac, [inputs(
                            score_en=1, subtract=subtract, qi=query_byte,
                            ki=key_byte, bit_sel=bit,
                            sel=random_generator.randrange(outputs))],
                            trace, "score_step")
    # 4. Single-step accumulate extremes: W x v x bit_sel x first
    # (accum_en = 1), and holds.
    for weight in EXTREME_WEIGHTS:
        for value_byte in EXTREME_BYTES:
            for bit in range(8):
                for first in (0, 1):
                    run(mac, [inputs(
                        accum_mode=1, accum_en=1, first=first, W=weight,
                        v=value_byte, bit_sel=bit,
                        sel=random_generator.randrange(outputs))],
                        trace, "acc_step")
                run(mac, [inputs(accum_mode=1, accum_en=0, first=1,
                                 W=weight, v=value_byte, bit_sel=bit,
                                 sel=0)],
                    trace, "acc_hold")
    # 5. L: sel 0 / non-zero, bit_sel 0 / non-zero, first, wrap past 4095.
    for first in (1, 0, 0):
        for select in range(outputs):
            for bit in (0, 7, 3):
                run(mac, [inputs(accum_en=1,
                                 accum_mode=random_generator.randrange(2),
                                 first=first, W=255, sel=select,
                                 bit_sel=bit)],
                    trace, "L")
    wrap_cycles = []
    for _ in range(20):
        wrap_cycles.append(inputs(accum_en=1, W=255, sel=0, bit_sel=0))
    run(mac, wrap_cycles, trace, "L_wrap")
    # 6. Mode switches and off-protocol combinations (behaviour is still
    # defined, SPEC R4/R9).
    for _ in range(60):
        run(mac, [inputs(
            accum_mode=random_generator.randrange(2), score_en=1,
            accum_en=random_generator.randrange(2),
            load=int(random_generator.random() < 0.1),
            subtract=random_generator.randrange(2),
            M=random_generator.choice(EXTREME_STARTS),
            qi=random_generator.choice(EXTREME_BYTES),
            ki=random_generator.choice(EXTREME_BYTES),
            first=random_generator.randrange(2),
            W=random_generator.choice(EXTREME_WEIGHTS),
            v=random_generator.choice(EXTREME_BYTES),
            bit_sel=random_generator.choice((0, 7)),
            sel=random_generator.randrange(outputs))],
            trace, "mode_mix")
    # 7. Spot checks: fully random inputs.
    for _ in range(random_count):
        run(mac, [inputs(
            accum_mode=random_generator.randrange(2),
            load=int(random_generator.random() < 0.05),
            subtract=random_generator.randrange(2),
            M=random_generator.randrange(1 << 22),
            score_en=random_generator.randrange(2),
            qi=random_generator.randrange(256),
            ki=random_generator.randrange(256),
            first=int(random_generator.random() < 0.2),
            accum_en=random_generator.randrange(2),
            W=random_generator.randrange(256),
            sel=random_generator.randrange(outputs),
            v=random_generator.randrange(256),
            bit_sel=random_generator.randrange(8))],
            trace, "random")
    run(mac, [inputs()], trace, "final")
    return trace


def hex_fields(values):
    """Join integers as space-separated lower-case hex."""
    hex_values = []
    for value in values:
        hex_values.append(f"{value:x}")
    return " ".join(hex_values)


def write_edges(outputs, random_count, seed, path):
    """Write the edge-case trace, one clock per line."""
    trace = edges(outputs, random_count, seed)
    lines = []
    class_counts = {}
    for port, (score, weight_sum, head_slot), cycle_class in trace:
        input_values = []
        for name in INPUT_PORTS:
            input_values.append(port[name])
        # Each output as (known flag, value), 0 when unknown.
        output_values = [
            int(score is not None), score or 0,
            int(weight_sum is not None), weight_sum or 0,
            int(head_slot is not None), head_slot or 0,
        ]
        lines.append(hex_fields(input_values + output_values)
                     + f" {cycle_class}")
        class_counts[cycle_class] = class_counts.get(cycle_class, 0) + 1
    text = "\n".join(lines) + "\n"
    open(path, "w").write(text)
    fully_known_count = 0
    for _, current_outputs, _ in trace:
        if None not in current_outputs:
            fully_known_count += 1
    class_summaries = []
    for cycle_class, count in class_counts.items():
        class_summaries.append(f"{cycle_class}={count}")
    print("classes:", " ".join(class_summaries))
    print(f"RESULT edges outputs={outputs} cycles={len(trace)} "
          f"fully_known={fully_known_count} "
          f"sha256={hashlib.sha256(text.encode()).hexdigest()[:16]}")
    return 0


def write_reference_points(random_count, seed, path):
    """Write (state, inputs, next state) points for sim/tb_ref.sv."""
    random_generator = random.Random(seed)
    points = []
    for score in (0, 0x1FFFFF, 0x200000, MASK_22):
        for head_slot in (0, 0x7FFFF, 0x80000, MASK_20):
            for query_byte in EXTREME_BYTES[:4]:
                for bit in range(8):
                    for accum_mode in (0, 1):
                        points.append((score, 4095, head_slot, inputs(
                            accum_mode=accum_mode, score_en=1,
                            subtract=bit & 1, qi=query_byte, ki=0xFF,
                            bit_sel=bit, accum_en=1, v=0xFF, W=255,
                            first=1 if bit & 2 else 0, sel=0)))
    for _ in range(random_count):
        score = random_generator.randrange(1 << 22)
        weight_sum = random_generator.randrange(1 << 12)
        head_slot = random_generator.randrange(1 << 20)
        points.append((score, weight_sum, head_slot, inputs(
            accum_mode=random_generator.randrange(2),
            load=int(random_generator.random() < 0.1),
            subtract=random_generator.randrange(2),
            M=random_generator.randrange(1 << 22),
            score_en=random_generator.randrange(2),
            qi=random_generator.randrange(256),
            ki=random_generator.randrange(256),
            first=random_generator.randrange(2),
            accum_en=random_generator.randrange(2),
            W=random_generator.randrange(256),
            sel=random_generator.randrange(2),
            v=random_generator.randrange(256),
            bit_sel=random_generator.randrange(8))))
    lines = []
    for score, weight_sum, head_slot, port in points:
        next_values = next_state(score, weight_sum, head_slot, port)
        fields = []
        for name in INPUT_PORTS:
            fields.append(port[name])
        fields += [score, weight_sum, head_slot]
        fields += list(next_values)
        lines.append(hex_fields(fields))
    text = "\n".join(lines) + "\n"
    open(path, "w").write(text)
    print(f"RESULT refpoints points={len(points)} "
          f"sha256={hashlib.sha256(text.encode()).hexdigest()[:16]}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("cmd", choices=("selftest", "edges", "refpoints"))
    parser.add_argument("--outputs", type=int, default=8, choices=(2, 4, 8))
    parser.add_argument("--random", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--out")
    args = parser.parse_args()
    if args.cmd == "selftest":
        sys.exit(selftest())
    if args.cmd == "edges":
        sys.exit(write_edges(args.outputs, args.random, args.seed, args.out))
    sys.exit(write_reference_points(args.random, args.seed, args.out))
