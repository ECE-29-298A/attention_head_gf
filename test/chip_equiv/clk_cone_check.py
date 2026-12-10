#!/usr/bin/env python3
"""Clock connectivity of a flat post-route gate netlist (a LibreLane final/nl/<top>.nl.v).

Why: the chip equivalence (pd_flow/final_assembly/eqy_chip/run_chip_equiv.sh) proves that the next-state and
output functions of the netlist equal the RTL's. It does not compare which net clocks a flop: a netlist with one
flop's CLK pin moved to a data net still passes it (audit B, finding B2). This check covers that part.

How the file is read: token by token, so white space, line breaks and comments mean what they mean in Verilog
(a statement inside a comment does not exist; indentation means nothing). Only the subset that OpenROAD writes
is accepted. Any other construct is a violation; nothing is skipped:
    module <name> ( <port>, ... ) ;
    input | output | inout | wire  [ [<msb>:<lsb>] ]  <name>, ... ;        (no "= value")
    assign <net> = <net> ;
    gf180mcu_fd_sc_mcu7t5v0__<cell> <instance> ( .<pin>( <net> | <constant> | nothing ), ... ) ;
    endmodule
<net> is a declared scalar name, or one bit <vector>[<index>] of a declared vector. `\\name ` and `name` are the
same name when `name` is a plain identifier (IEEE 1364-2005, 3.7.1); `\\a[3] ` is a scalar, not bit 3 of `a`.

PASS only if all of these hold:
  1. the file holds exactly one module, written in that subset, and `clk` is one of its scalar input ports;
  2. every pin name of every instance is a known pin of the library (PINS below, taken from the PDK's Verilog
     models), so that who drives a net is not a guess; no pin is connected twice; no output pin is tied to a
     constant; every net is declared;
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

History: the first version (git 8429e61c) read the file line by line with regular expressions. The verifier
showed six legal netlists it passed wrongly (waived_verify/stage6/review.txt, K1 to K6: a buffer inside a
comment, a net declaration assignment, an indented second driver, an assign expression, the escaped spelling of
a clock net, a concatenation assign). The shipped netlist has none of them. This version is the answer.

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
STATE_PINS = {'CLK', 'CLKN', 'E', 'EN', 'TE', 'RN', 'SETN', 'SE', 'SI'}
KEYWORDS = {'module', 'endmodule', 'input', 'output', 'inout', 'wire', 'assign'}
CONST = '<constant>'
# Every character of the file falls into exactly one token. An escaped identifier runs to the next white space.
TOKEN = re.compile(r"""
    (?P<ws>\s+)
  | (?P<comment>//[^\n]*|/\*.*?\*/)
  | (?P<esc>\\\S+)
  | (?P<id>[A-Za-z_][A-Za-z0-9_$]*)
  | (?P<const>(?:[0-9][0-9_]*\s*)?'[sS]?[bBoOdDhH]\s*[0-9a-fA-FxXzZ?_]+)
  | (?P<num>[0-9]+)
  | (?P<punct>[()\[\],;.=:])
  | (?P<bad>.)
""", re.S | re.X)
SIMPLE = re.compile(r'[A-Za-z_][A-Za-z0-9_$]*\Z')


class Bad(Exception):
    """A statement outside the accepted subset."""


def direction(family, pin):
    if pin in OUT_PINS:
        return 'out'
    if pin == 'S':
        return 'out' if family.startswith('add') else 'in'
    return 'in' if pin in IN_PINS else None


def family_of(cell):
    return re.sub(r'_\d+$', '', cell)


def tokenize(text):
    toks, comments, line = [], 0, 1
    for m in TOKEN.finditer(text):
        kind, s = m.lastgroup, m.group()
        if kind == 'comment':
            comments += 1
        elif kind != 'ws':
            toks.append((kind, s, line))
        line += s.count('\n')
    return toks, comments


class Parser:
    """Reads the accepted subset. Fills ports, decls, assigns and insts; every other statement is a violation."""

    def __init__(self, toks, violation):
        self.t, self.i, self.violation = toks, 0, violation
        self.modules = 0
        self.name = None
        self.ports = []    # canonical names, in header order
        self.decls = []    # (kind, range or None, [names], line)
        self.assigns = []  # ((name, index or None), (name, index or None), line)
        self.insts = []    # (cell, instance name, [(pin, '' | CONST | (name, index or None))], line)

    def peek(self, k=0):
        j = self.i + k
        return self.t[j] if j < len(self.t) else ('eof', '<end of file>', self.t[-1][2] if self.t else 1)

    def take(self):
        tok = self.peek()
        self.i += 1
        return tok

    def is_p(self, s, k=0):
        tok = self.peek(k)
        return tok[0] == 'punct' and tok[1] == s

    def is_kw(self, s, k=0):
        tok = self.peek(k)
        return tok[0] == 'id' and tok[1] == s

    def expect(self, s, what):
        if not self.is_p(s):
            raise Bad(f"{what}: expected '{s}', found '{self.peek()[1][:30]}'")
        self.take()

    def take_name(self, what):
        kind, s, _ = self.peek()
        if kind == 'esc':
            self.take()
            return s[1:] if SIMPLE.match(s[1:]) else s  # \name and name are one identifier; others keep the backslash
        if kind == 'id' and s not in KEYWORDS:
            self.take()
            return s
        raise Bad(f"{what}: expected a name, found '{s[:30]}'")

    def take_num(self, what):
        kind, s, _ = self.peek()
        if kind != 'num':
            raise Bad(f"{what}: expected a number, found '{s[:30]}'")
        self.take()
        return int(s)

    def netref(self, what):
        name = self.take_name(what)
        if self.is_p('['):
            self.take()
            idx = self.take_num(what)
            self.expect(']', f'{what} (only one bit of a vector may be named)')
            return (name, idx)
        return (name, None)

    def resync(self):
        """After a bad statement: skip to just after its ';' so that the next statements are still read."""
        while self.peek()[0] != 'eof' and not self.is_kw('endmodule') and not self.is_kw('module'):
            if self.is_p(';'):
                self.take()
                return
            self.take()

    def statement(self):
        kind, s, line = self.peek()
        if kind == 'id' and s in ('input', 'output', 'inout', 'wire'):
            self.take()
            rng = None
            if self.is_p('['):
                self.take()
                msb = self.take_num('range')
                self.expect(':', 'range')
                rng = (msb, self.take_num('range'))
                self.expect(']', 'range')
            names = [self.take_name(f'{s} declaration')]
            while self.is_p(','):
                self.take()
                names.append(self.take_name(f'{s} declaration'))
            if self.is_p('='):
                raise Bad(f'{s} declaration of {names[-1]} with an assignment')
            self.expect(';', f'{s} declaration')
            self.decls.append((s, rng, names, line))
        elif kind == 'id' and s == 'assign':
            self.take()
            lhs = self.netref("assign (only '<net> = <net>;' is accepted)")
            self.expect('=', "assign (only '<net> = <net>;' is accepted)")
            rhs = self.netref("assign (only '<net> = <net>;' is accepted)")
            self.expect(';', "assign (only '<net> = <net>;' is accepted)")
            self.assigns.append((lhs, rhs, line))
        elif kind == 'id' and s.startswith(PFX) and re.fullmatch(r'[a-z0-9_]+', s[len(PFX):]):
            self.take()
            cell = s[len(PFX):]
            name = self.take_name(f'instance of {cell}')
            what = f'instance {name}'
            self.expect('(', what)
            conns = []
            while not self.is_p(')'):
                self.expect('.', f'{what} (only named pin connections are accepted)')
                pkind, pin, _ = self.take()
                if pkind != 'id':
                    raise Bad(f"{what}: expected a pin name, found '{pin[:30]}'")
                self.expect('(', f'{what} pin {pin}')
                if self.is_p(')'):
                    net = ''
                elif self.peek()[0] == 'const':
                    self.take()
                    net = CONST
                else:
                    net = self.netref(f'{what} pin {pin} (only a net, one bit of a vector or a constant is accepted)')
                self.expect(')', f'{what} pin {pin} (only a net, one bit of a vector or a constant is accepted)')
                conns.append((pin, net))
                if not self.is_p(','):
                    break
                self.take()
            self.expect(')', what)
            self.expect(';', what)
            self.insts.append((cell, name, conns, line))
        else:
            raise Bad(f"unrecognized statement starting with '{s[:40]}'")

    def parse(self):
        while self.peek()[0] != 'eof':
            if not self.is_kw('module'):
                kind, s, line = self.take()
                self.violation(f"line {line}: text outside a module: '{s[:40]}'")
                while self.peek()[0] != 'eof' and not self.is_kw('module'):
                    self.take()
                continue
            line = self.take()[2]
            self.modules += 1
            first = self.modules == 1
            try:
                name = self.take_name('module header')
                ports = []
                self.expect('(', 'module header (only a list of port names is accepted)')
                while not self.is_p(')'):
                    ports.append(self.take_name('module header (only a list of port names is accepted)'))
                    if not self.is_p(','):
                        break
                    self.take()
                self.expect(')', 'module header (only a list of port names is accepted)')
                self.expect(';', 'module header')
            except Bad as e:
                self.violation(f'line {line}: {e}')
                self.resync()
                name, ports = None, []
            if first:
                self.name, self.ports = name, ports
            while True:
                kind, s, sline = self.peek()
                if kind == 'eof' or self.is_kw('module'):
                    self.violation(f'line {sline}: the module that starts on line {line} has no endmodule')
                    break
                if self.is_kw('endmodule'):
                    self.take()
                    break
                if not first:      # a second module is already a violation; do not mix its contents in
                    self.take()
                    continue
                try:
                    self.statement()
                except Bad as e:
                    self.violation(f'line {sline}: {e}')
                    self.resync()
        if self.modules != 1:
            self.violation(f'the file holds {self.modules} modules, not exactly one')


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('netlist')
    ap.add_argument('--expect-flops', type=int, default=None)
    a = ap.parse_args()
    try:
        text = open(a.netlist, encoding='utf8').read()
    except (OSError, ValueError) as e:
        print(f'ERROR cannot read {a.netlist}: {e}', file=sys.stderr)
        return 2

    bad = []

    def violation(msg):
        bad.append(msg)
        if len(bad) <= 40:
            print(f'VIOLATION  {msg}')

    # 1. the syntax
    toks, comments = tokenize(text)
    stray = [t for t in toks if t[0] == 'bad']
    if stray:
        violation(f"{len(stray)} characters outside the accepted subset, first '{stray[0][1]}' on line {stray[0][2]}")
    p = Parser(toks, violation)
    p.parse()

    # declarations: name -> range (None for a scalar) and port direction
    rng_of, dirs = {}, collections.defaultdict(set)
    for kind, rng, names, line in p.decls:
        for n in names:
            if n in rng_of and rng_of[n] != rng:
                violation(f'line {line}: {n} is declared with two different ranges')
            rng_of.setdefault(n, rng)
            if kind != 'wire':
                dirs[n].add(kind)
    if len(set(p.ports)) != len(p.ports):
        violation('a port is named twice in the module header')
    for n in p.ports:
        if len(dirs.get(n, ())) != 1:
            violation(f'port {n} has {len(dirs.get(n, ()))} direction declarations')
    for n in sorted(set(dirs) - set(p.ports)):
        violation(f'{n} has a direction but is not in the port list')
    if 'clk' not in p.ports or dirs.get('clk') != {'input'} or rng_of.get('clk', 0) is not None:
        violation('clk is not a scalar input port of the module')

    def key(ref, where):
        """One net as a string: 'name' for a scalar, 'name [i]' for one bit of a vector."""
        name, idx = ref
        sel = '' if idx is None else f' [{idx}]'
        if name not in rng_of:
            violation(f'{where}: net {name} is not declared')
            return f'<undeclared> {name}{sel}'
        rng = rng_of[name]
        if rng is None:
            if idx is not None:
                violation(f'{where}: bit select on the scalar net {name}')
            return name + sel
        if idx is None:
            violation(f'{where}: the vector {name} is used whole, not bit by bit')
        elif not min(rng) <= idx <= max(rng):
            violation(f'{where}: {name}[{idx}] is outside the declared range')
        return name + sel

    # instances and their pins
    insts = []  # (cell, family, name, {pin: net})
    drivers = collections.defaultdict(list)    # net -> [(instance, pin)]
    consumers = collections.defaultdict(list)  # net -> [(instance index, pin)]
    for cell, name, conns, line in p.insts:
        fam = family_of(cell)
        pins = {}
        idx = len(insts)
        for pin, ref in conns:
            if pin in pins:
                violation(f'{name}: pin {pin} connected twice')
                continue
            net = ref if isinstance(ref, str) else key(ref, f'{name} pin {pin}')
            pins[pin] = net
            d = direction(fam, pin)
            if d is None:
                violation(f'{name} ({cell}): unknown pin {pin}')
            elif net == '':
                continue  # explicitly unconnected
            elif net == CONST:
                if d == 'out':
                    violation(f'{name} ({cell}): output pin {pin} is tied to a constant')
            elif d == 'out':
                drivers[net].append((name, pin))
            else:
                consumers[net].append((idx, pin))
        insts.append((cell, fam, name, pins))
    assigns = [(key(l, f'assign on line {line}'), key(r, f'assign on line {line}')) for l, r, line in p.assigns]
    assign_lhs = {l for l, _ in assigns}
    assign_rhs = {r for _, r in assigns}

    # 3, 4. sequential cells
    flops = []
    for idx, (cell, fam, name, pins) in enumerate(insts):
        if STATE_FAMILY.match(fam) or STATE_PINS & set(pins):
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
            if net in ('', CONST):
                violation(f'{name}: its clock path ends at a pin that is unconnected or tied to a constant')
                break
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
                if z not in ('', CONST) and z not in clock_nets:
                    clock_nets.add(z)
                    frontier.append(z)
    dummy = []
    for net in sorted(clock_nets):
        if net != 'clk' and len(drivers.get(net, [])) != 1:
            violation(f'clock-network net {net} has {len(drivers.get(net, []))} drivers')
        if net in assign_lhs or net in assign_rhs:
            violation(f'clock-network net {net} is used in an assign')
        if net != 'clk' and net.split(' [')[0] in p.ports:
            violation(f'clock-network net {net} is a module port')
        for idx, pin in consumers.get(net, []):
            cell, fam, name, pins = insts[idx]
            if (is_buffer(insts[idx]) and pin == 'I') or (fam == 'dffq' and pin == 'CLK'):
                continue
            if not any(direction(fam, q) == 'out' and n != '' for q, n in pins.items()):
                dummy.append(name)
                continue
            violation(f'clock-network net {net} feeds {name} ({cell}) pin {pin}: the clock is used as data')

    with_pins = sum(1 for i in insts if i[3])
    print(f'netlist: {a.netlist}')
    print(f'syntax: {len(toks)} tokens, {comments} comments (skipped, as Verilog does), module {p.name}, '
          f'{len(p.ports)} ports, {len(rng_of)} declared names')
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
