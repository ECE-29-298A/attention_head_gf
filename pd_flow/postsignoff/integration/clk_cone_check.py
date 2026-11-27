#!/usr/bin/env python3
"""Clock connectivity of a flat post-route gate netlist (a LibreLane final/nl/<top>.nl.v).

Why: the chip equivalence (pd_flow/final_assembly/eqy_chip/run_chip_equiv.sh) proves that the next-state and
output functions of the netlist equal the RTL's. It does not compare which net clocks a flop: a netlist with one
flop's CLK pin moved to a data net still passes it (audit B, finding B2). This check covers that part.

PASS only if all of these hold:
  1. the file holds one module, `clk` is one of its scalar input ports, and every statement is a port or wire
     declaration, an assign, or an instance of a gf180mcu_fd_sc_mcu7t5v0 cell;
  2. every pin name of every instance is a known pin of that library (PINS below, taken from the PDK's Verilog
     models), so that who drives a net is not a guess;
  3. every sequential or state-holding cell is a plain rising-edge D flop, dffq_<n>, with exactly the pins D, CLK
     and Q: no latch, clock gate, scan flop, falling-edge flop, tri-state or bus keeper, and no flop with an
     asynchronous set or reset;
  4. there is at least one flop (exactly N with --expect-flops N);
  5. each flop's CLK net is driven from the port `clk` through non-inverting buffers only (buf_<n>, clkbuf_<n>
     with pins I and Z): no inverter, no other cell and no assign on the way, and every net on the way has
     exactly one driver;
  6. the clock is used as a clock only: each net of the clock network (clk and every buffer output reached
     from it) feeds nothing but buffer inputs, flop CLK pins and dummy loads. A dummy load is an instance with no
     output pin connected (the clock tree step adds them, e.g. clkload0), so it cannot affect another net. No
     clock-network net is assigned to or from another net, or is a module port other than `clk`.

usage: clk_cone_check.py <netlist.v> [--expect-flops N]
Prints the counts, each violation, and 'CLK_CONE: PASS' or 'CLK_CONE: FAIL (<n> violations)'.
Exit status: 0 PASS, 1 FAIL, 2 usage error or unreadable file.
"""
import argparse
import collections
import re
import sys

PFX = 'gf180mcu_fd_sc_mcu7t5v0__'
# pin name -> direction, for every cell of the library (libs.ref/gf180mcu_fd_sc_mcu7t5v0/verilog, 229 cells).
# 'S' is the select input of mux2 and the sum output of addf/addh. Power pins do not appear in final/nl.
OUT_PINS = {'Z', 'ZN', 'Q', 'CO'}
IN_PINS = {'A', 'A1', 'A2', 'A3', 'A4', 'B', 'B1', 'B2', 'B3', 'C', 'C1', 'C2', 'CI', 'CLK', 'CLKN', 'D', 'E', 'EN',
           'I', 'I0', 'I1', 'I2', 'I3', 'RN', 'S0', 'S1', 'SE', 'SETN', 'SI', 'TE'}
STATE_FAMILY = re.compile(r'(s?dff|lat|icg|hold|bufz|invz)')
INST = re.compile(r'^ ' + PFX + r'([a-z0-9_]+)\s+(\S+)\s*\((.*?)\)\s*;', re.S | re.M)
PIN = re.compile(r'\.([A-Za-z0-9_]+)\s*\(\s*([^()]*?)\s*\)\s*(,|$)', re.S)
STATEMENT = re.compile(r'^ (input|output|inout|wire|assign|' + PFX + r')')


def direction(family, pin):
    if pin in OUT_PINS:
        return 'out'
    if pin == 'S':
        return 'out' if family.startswith('add') else 'in'
    return 'in' if pin in IN_PINS else None


def family_of(cell):
    return re.sub(r'_\d+$', '', cell)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('netlist')
    ap.add_argument('--expect-flops', type=int, default=None)
    a = ap.parse_args()
    try:
        text = open(a.netlist, encoding='utf8').read()
    except OSError as e:
        print(f'ERROR cannot read {a.netlist}: {e}', file=sys.stderr)
        return 2

    bad = []

    def violation(msg):
        bad.append(msg)
        if len(bad) <= 40:
            print(f'VIOLATION  {msg}')

    # 1. one module; only known statement kinds (statements start after one space, continuation lines after four)
    if len(re.findall(r'^module\s', text, re.M)) != 1 or len(re.findall(r'^endmodule\b', text, re.M)) != 1:
        violation('the file does not hold exactly one module')
    in_header = False
    for no, line in enumerate(text.split('\n'), 1):
        if line.startswith('module '):
            in_header = not line.rstrip().endswith(';')
            continue
        if in_header:
            in_header = not line.rstrip().endswith(';')
            continue
        if not line.strip() or line.startswith('endmodule') or line.startswith('    ') or line.startswith('//') \
                or line.startswith('/*') or STATEMENT.match(line):
            continue
        violation(f'line {no}: unrecognized statement: {line.strip()[:60]}')
    ports = {}
    for d, rng, names in re.findall(r'^ (input|output|inout)\s+(\[[^\]]*\]\s*)?([^;]+);', text, re.M):
        for n in names.split(','):
            ports[n.strip()] = (d, bool(rng))
    if ports.get('clk') != ('input', False):
        violation('clk is not a scalar input port of the module')

    # instances and their pins
    insts = []  # (cell, family, name, {pin: net})
    drivers = collections.defaultdict(list)   # net -> [(instance, pin)]
    consumers = collections.defaultdict(list)  # net -> [(instance index, pin)]
    for m in INST.finditer(text):
        cell, name, body = m.groups()
        fam = family_of(cell)
        pins, rest = {}, body
        for pm in PIN.finditer(body):
            pin, net = pm.group(1), pm.group(2).strip()
            if pin in pins:
                violation(f'{name}: pin {pin} connected twice')
            pins[pin] = net
        rest = PIN.sub('', body).strip()
        if rest:
            violation(f'{name}: cannot parse the pin list near: {rest[:50]}')
        idx = len(insts)
        insts.append((cell, fam, name, pins))
        for pin, net in pins.items():
            d = direction(fam, pin)
            if d is None:
                violation(f'{name} ({cell}): unknown pin {pin}')
            elif net == '':
                continue  # explicitly unconnected
            elif d == 'out':
                drivers[net].append((name, pin))
            else:
                consumers[net].append((idx, pin))
    n_stmt = len(re.findall(r'^ ' + PFX, text, re.M))
    if n_stmt != len(insts):
        violation(f'{n_stmt} instance statements but {len(insts)} parsed')
    assigns = [(l.strip(), r.strip()) for l, r in re.findall(r'^ assign\s+(.*?)\s*=\s*(.*?)\s*;', text, re.M)]
    if len(assigns) != len(re.findall(r'^ assign\b', text, re.M)):
        violation('an assign statement could not be parsed')
    assign_lhs = {l for l, _ in assigns}
    assign_rhs = {r for _, r in assigns}

    # 3, 4. sequential cells
    flops = []
    for idx, (cell, fam, name, pins) in enumerate(insts):
        if STATE_FAMILY.match(fam) or {'CLK', 'CLKN', 'E', 'EN', 'TE', 'RN', 'SETN', 'SE', 'SI'} & set(pins):
            if fam != 'dffq' or set(pins) != {'D', 'CLK', 'Q'}:
                violation(f'{name} ({cell}, pins {sorted(pins)}): not a plain dffq with pins D, CLK, Q')
            else:
                flops.append(idx)
    kinds = collections.Counter(insts[i][0] for i in flops)
    if not flops:
        violation('the netlist has no flop')
    if a.expect_flops is not None and len(flops) != a.expect_flops:
        violation(f'{len(flops)} flops, expected {a.expect_flops}')

    def is_buffer(inst):
        cell, fam, _, pins = inst
        return fam in ('buf', 'clkbuf') and set(pins) == {'I', 'Z'}

    by_name = {i[2]: i for i in insts}
    if len(by_name) != len(insts):
        violation('two instances share a name')
    if drivers.get('clk') or 'clk' in assign_lhs:
        violation('the port clk is driven inside the module')

    # 5. every flop clock traces back to clk through buffers
    levels = collections.Counter()
    for idx in flops:
        _, _, name, pins = insts[idx]
        net, depth, seen = pins['CLK'], 0, set()
        while net != 'clk':
            if net in seen:
                violation(f'{name}: loop on its clock path at {net}')
                break
            seen.add(net)
            if net in assign_lhs:
                violation(f'{name}: its clock path goes through an assign ({net})')
                break
            drv = drivers.get(net, [])
            if len(drv) != 1:
                violation(f'{name}: clock path net {net} has {len(drv)} drivers')
                break
            cell_inst = by_name[drv[0][0]]
            if not is_buffer(cell_inst):
                violation(f'{name}: clock path net {net} is driven by {drv[0][0]} ({cell_inst[0]}), not a buffer')
                break
            net, depth = cell_inst[3]['I'], depth + 1
        else:
            levels[depth] += 1

    # 6. the clock network (forward from clk through buffers) feeds only buffers, flop CLK pins and dummy loads
    clock_nets, frontier, clock_bufs = {'clk'}, ['clk'], 0
    while frontier:
        net = frontier.pop()
        for idx, pin in consumers.get(net, []):
            inst = insts[idx]
            if is_buffer(inst) and pin == 'I':
                clock_bufs += 1
                z = inst[3]['Z']
                if z not in clock_nets:
                    clock_nets.add(z)
                    frontier.append(z)
    dummy = []
    for net in sorted(clock_nets):
        if net != 'clk' and len(drivers.get(net, [])) != 1:
            violation(f'clock-network net {net} has {len(drivers.get(net, []))} drivers')
        if net in assign_lhs or net in assign_rhs:
            violation(f'clock-network net {net} is used in an assign')
        if net != 'clk' and re.sub(r'\[.*$', '', net).lstrip('\\').strip() in ports:
            violation(f'clock-network net {net} is a module port')
        for idx, pin in consumers.get(net, []):
            cell, fam, name, pins = insts[idx]
            if (is_buffer(insts[idx]) and pin == 'I') or (fam == 'dffq' and pin == 'CLK'):
                continue
            if not any(direction(fam, p) == 'out' and n != '' for p, n in pins.items()):
                dummy.append(name)
                continue
            violation(f'clock-network net {net} feeds {name} ({cell}) pin {pin}: the clock is used as data')

    with_pins = sum(1 for i in insts if i[3])
    print(f'netlist: {a.netlist}')
    print(f'instances: {len(insts)} ({with_pins} with pins, {len(insts) - with_pins} without: fill, tap, end cap); '
          f'assigns: {len(assigns)}')
    print(f'flops: {len(flops)} ({", ".join(f"{k}: {v}" for k, v in sorted(kinds.items()))})')
    print(f'clock network: {len(clock_nets)} nets, {clock_bufs} buffers; buffer levels from clk to a flop: '
          f'{dict(sorted(levels.items()))}; dummy loads: {len(dummy)} ({", ".join(sorted(dummy))})')
    if bad:
        print(f'CLK_CONE: FAIL ({len(bad)} violations)')
        return 1
    print('CLK_CONE: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
