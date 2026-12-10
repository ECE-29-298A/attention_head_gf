#!/usr/bin/env python3
"""Clock connectivity of a flat post-route gate netlist.

The netlist is a LibreLane final/nl/<top>.nl.v.

Why: the chip equivalence
(pd_flow/final_assembly/eqy_chip/run_chip_equiv.sh) proves that the
next-state and output functions of the netlist equal the RTL's. It does
not compare which net clocks a flop: a netlist with one flop's CLK pin
moved to a data net still passes it (audit B, finding B2). This check
covers that part.

How the file is read: token by token, so white space, line breaks and
comments mean what they mean in Verilog (a statement inside a comment
does not exist; indentation means nothing). Only the subset that OpenROAD
writes is accepted. Any other construct is a violation; nothing is
skipped:
    module <name> ( <port>, ... ) ;
    input | output | inout | wire  [ [<msb>:<lsb>] ]  <name>, ... ;
        (no "= value")
    assign <net> = <net> ;
    gf180mcu_fd_sc_mcu7t5v0__<cell> <instance>
        ( .<pin>( <net> | <constant> | nothing ), ... ) ;
    endmodule
<net> is a declared scalar name, or one bit <vector>[<index>] of a
declared vector. `\\name ` and `name` are the same name when `name` is a
plain identifier (IEEE 1364-2005, 3.7.1); `\\a[3] ` is a scalar, not bit 3
of `a`.

PASS only if all of these hold:
  1. the file holds exactly one module, written in that subset, and `clk`
     is one of its scalar input ports;
  2. every pin name of every instance is a known pin of the library (PINS
     below, taken from the PDK's Verilog models), so that who drives a net
     is not a guess; no pin is connected twice; no output pin is tied to a
     constant; every net is declared;
  3. every sequential or state-holding cell is a plain rising-edge D flop,
     dffq_<n>, with exactly the pins D, CLK and Q: no latch, clock gate,
     scan flop, falling-edge flop, tri-state or bus keeper, and no flop
     with an asynchronous set or reset;
  4. there is at least one flop (exactly N with --expect-flops N);
  5. each flop's CLK net is driven from the port `clk` through
     non-inverting buffers only (buf_<n>, clkbuf_<n> with pins I and Z):
     no inverter, no other cell and no assign on the way, and every net on
     the way has exactly one driver;
  6. the clock is used as a clock only: each net of the clock network (clk
     and every buffer output reached from it) feeds nothing but buffer
     inputs, flop CLK pins and dummy loads. A dummy load is an instance
     with no output pin connected (the clock tree step adds them, e.g.
     clkload0), so it cannot affect another net. No clock-network net is
     assigned to or from another net, or is a module port other than
     `clk`.

History: the first version (git 8429e61c) read the file line by line with
regular expressions. The verifier showed six legal netlists it passed
wrongly (waived_verify/stage6/review.txt, K1 to K6: a buffer inside a
comment, a net declaration assignment, an indented second driver, an
assign expression, the escaped spelling of a clock net, a concatenation
assign). The shipped netlist has none of them. This version is the
answer.

usage: clk_cone_check.py <netlist.v> [--expect-flops N]
Prints the counts, each violation, and 'CLK_CONE: PASS' or
'CLK_CONE: FAIL (<n> violations)'.
Exit status: 0 PASS, 1 FAIL, 2 usage error or unreadable file.
"""
import argparse
import collections
import re
import sys

CELL_PREFIX = 'gf180mcu_fd_sc_mcu7t5v0__'
# Pin name -> direction, for every cell of the library
# (libs.ref/gf180mcu_fd_sc_mcu7t5v0/verilog, 229 cells). 'S' is the select
# input of mux2 and the sum output of addf/addh. Power pins do not appear
# in final/nl.
OUTPUT_PINS = {'Z', 'ZN', 'Q', 'CO'}
INPUT_PINS = {
    'A', 'A1', 'A2', 'A3', 'A4', 'B', 'B1', 'B2', 'B3', 'C', 'C1', 'C2',
    'CI', 'CLK', 'CLKN', 'D', 'E', 'EN', 'I', 'I0', 'I1', 'I2', 'I3', 'RN',
    'S0', 'S1', 'SE', 'SETN', 'SI', 'TE',
}
# Cell families and pins that mark a sequential or state-holding cell.
STATE_FAMILY = re.compile(r'(s?dff|lat|icg|hold|bufz|invz)')
STATE_PINS = {'CLK', 'CLKN', 'E', 'EN', 'TE', 'RN', 'SETN', 'SE', 'SI'}
KEYWORDS = {'module', 'endmodule', 'input', 'output', 'inout', 'wire',
            'assign'}
# The net value recorded for a pin tied to a constant.
CONSTANT = '<constant>'
# Every character of the file falls into exactly one token. An escaped
# identifier runs to the next white space.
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
SIMPLE_IDENTIFIER = re.compile(r'[A-Za-z_][A-Za-z0-9_$]*\Z')
ASSIGN_CONTEXT = "assign (only '<net> = <net>;' is accepted)"
HEADER_CONTEXT = 'module header (only a list of port names is accepted)'


class UnsupportedStatement(Exception):
    """A statement outside the accepted subset."""


def pin_direction(family, pin):
    """Return 'out', 'in' or None (unknown pin) for a pin of a cell."""
    if pin in OUTPUT_PINS:
        return 'out'
    if pin == 'S':
        return 'out' if family.startswith('add') else 'in'
    return 'in' if pin in INPUT_PINS else None


def family_of(cell):
    """Return the cell name without its drive strength suffix."""
    return re.sub(r'_\d+$', '', cell)


def tokenize(text):
    """Return the tokens (kind, text, line) and the comment count."""
    tokens, comment_count, line = [], 0, 1
    for match in TOKEN.finditer(text):
        kind, token_text = match.lastgroup, match.group()
        if kind == 'comment':
            comment_count += 1
        elif kind != 'ws':
            tokens.append((kind, token_text, line))
        line += token_text.count('\n')
    return tokens, comment_count


class Parser:
    """Reads the accepted subset.

    Fills ports, declarations, assigns and instances; every other
    statement is a violation.
    """

    def __init__(self, tokens, violation):
        """Start before the first token; report through `violation`."""
        self.tokens, self.position, self.violation = tokens, 0, violation
        self.module_count = 0
        self.name = None
        # Canonical names, in header order.
        self.ports = []
        # (kind, range or None, [names], line)
        self.declarations = []
        # ((name, index or None), (name, index or None), line)
        self.assigns = []
        # (cell, instance name,
        #  [(pin, '' | CONSTANT | (name, index or None))], line)
        self.instances = []

    def peek(self, offset=0):
        """Return the token `offset` ahead, or an end-of-file token."""
        index = self.position + offset
        if index < len(self.tokens):
            return self.tokens[index]
        last_line = self.tokens[-1][2] if self.tokens else 1
        return ('eof', '<end of file>', last_line)

    def take(self):
        """Consume and return the next token."""
        token = self.peek()
        self.position += 1
        return token

    def is_punctuation(self, text, offset=0):
        """Return whether the token `offset` ahead is punctuation `text`."""
        token = self.peek(offset)
        return token[0] == 'punct' and token[1] == text

    def is_keyword(self, text, offset=0):
        """Return whether the token `offset` ahead is the word `text`."""
        token = self.peek(offset)
        return token[0] == 'id' and token[1] == text

    def expect(self, text, context):
        """Consume punctuation `text` or raise UnsupportedStatement."""
        if not self.is_punctuation(text):
            raise UnsupportedStatement(
                f"{context}: expected '{text}', "
                f"found '{self.peek()[1][:30]}'")
        self.take()

    def take_name(self, context):
        """Consume a (possibly escaped) identifier and return it."""
        kind, text, _ = self.peek()
        if kind == 'esc':
            self.take()
            # \name and name are one identifier; others keep the
            # backslash.
            if SIMPLE_IDENTIFIER.match(text[1:]):
                return text[1:]
            return text
        if kind == 'id' and text not in KEYWORDS:
            self.take()
            return text
        raise UnsupportedStatement(
            f"{context}: expected a name, found '{text[:30]}'")

    def take_number(self, context):
        """Consume a decimal number and return it."""
        kind, text, _ = self.peek()
        if kind != 'num':
            raise UnsupportedStatement(
                f"{context}: expected a number, found '{text[:30]}'")
        self.take()
        return int(text)

    def net_reference(self, context):
        """Consume `name` or `name[index]`; return (name, index or None)."""
        name = self.take_name(context)
        if self.is_punctuation('['):
            self.take()
            index = self.take_number(context)
            self.expect(']',
                        f'{context} (only one bit of a vector may be named)')
            return (name, index)
        return (name, None)

    def resynchronise(self):
        """After a bad statement: skip to just after its ';'.

        The next statements are then still read.
        """
        while (self.peek()[0] != 'eof' and not self.is_keyword('endmodule')
               and not self.is_keyword('module')):
            if self.is_punctuation(';'):
                self.take()
                return
            self.take()

    def statement(self):
        """Read one statement inside the module."""
        kind, text, line = self.peek()
        if kind == 'id' and text in ('input', 'output', 'inout', 'wire'):
            self.take()
            declared_range = None
            if self.is_punctuation('['):
                self.take()
                msb = self.take_number('range')
                self.expect(':', 'range')
                declared_range = (msb, self.take_number('range'))
                self.expect(']', 'range')
            names = [self.take_name(f'{text} declaration')]
            while self.is_punctuation(','):
                self.take()
                names.append(self.take_name(f'{text} declaration'))
            if self.is_punctuation('='):
                raise UnsupportedStatement(
                    f'{text} declaration of {names[-1]} with an assignment')
            self.expect(';', f'{text} declaration')
            self.declarations.append((text, declared_range, names, line))
        elif kind == 'id' and text == 'assign':
            self.take()
            left = self.net_reference(ASSIGN_CONTEXT)
            self.expect('=', ASSIGN_CONTEXT)
            right = self.net_reference(ASSIGN_CONTEXT)
            self.expect(';', ASSIGN_CONTEXT)
            self.assigns.append((left, right, line))
        elif (kind == 'id' and text.startswith(CELL_PREFIX)
              and re.fullmatch(r'[a-z0-9_]+', text[len(CELL_PREFIX):])):
            self.take()
            cell = text[len(CELL_PREFIX):]
            name = self.take_name(f'instance of {cell}')
            context = f'instance {name}'
            self.expect('(', context)
            connections = []
            while not self.is_punctuation(')'):
                self.expect('.', f'{context} (only named pin connections '
                                 f'are accepted)')
                pin_kind, pin, _ = self.take()
                if pin_kind != 'id':
                    raise UnsupportedStatement(
                        f"{context}: expected a pin name, "
                        f"found '{pin[:30]}'")
                self.expect('(', f'{context} pin {pin}')
                pin_context = (f'{context} pin {pin} (only a net, one bit of '
                               f'a vector or a constant is accepted)')
                if self.is_punctuation(')'):
                    net = ''
                elif self.peek()[0] == 'const':
                    self.take()
                    net = CONSTANT
                else:
                    net = self.net_reference(pin_context)
                self.expect(')', pin_context)
                connections.append((pin, net))
                if not self.is_punctuation(','):
                    break
                self.take()
            self.expect(')', context)
            self.expect(';', context)
            self.instances.append((cell, name, connections, line))
        else:
            raise UnsupportedStatement(
                f"unrecognized statement starting with '{text[:40]}'")

    def parse(self):
        """Read the whole file, reporting every violation."""
        while self.peek()[0] != 'eof':
            if not self.is_keyword('module'):
                kind, text, line = self.take()
                self.violation(f"line {line}: text outside a module: "
                               f"'{text[:40]}'")
                while (self.peek()[0] != 'eof'
                       and not self.is_keyword('module')):
                    self.take()
                continue
            line = self.take()[2]
            self.module_count += 1
            is_first_module = self.module_count == 1
            try:
                name = self.take_name('module header')
                ports = []
                self.expect('(', HEADER_CONTEXT)
                while not self.is_punctuation(')'):
                    ports.append(self.take_name(HEADER_CONTEXT))
                    if not self.is_punctuation(','):
                        break
                    self.take()
                self.expect(')', HEADER_CONTEXT)
                self.expect(';', 'module header')
            except UnsupportedStatement as error:
                self.violation(f'line {line}: {error}')
                self.resynchronise()
                name, ports = None, []
            if is_first_module:
                self.name, self.ports = name, ports
            while True:
                kind, text, statement_line = self.peek()
                if kind == 'eof' or self.is_keyword('module'):
                    self.violation(f'line {statement_line}: the module that '
                                   f'starts on line {line} has no endmodule')
                    break
                if self.is_keyword('endmodule'):
                    self.take()
                    break
                if not is_first_module:
                    # A second module is already a violation; do not mix
                    # its contents in.
                    self.take()
                    continue
                try:
                    self.statement()
                except UnsupportedStatement as error:
                    self.violation(f'line {statement_line}: {error}')
                    self.resynchronise()
        if self.module_count != 1:
            self.violation(f'the file holds {self.module_count} modules, '
                           f'not exactly one')


def is_buffer(instance):
    """Return whether an instance is a plain (clock) buffer I -> Z."""
    _, family, _, pins = instance
    return family in ('buf', 'clkbuf') and set(pins) == {'I', 'Z'}


def main():
    """Check the netlist; print the report and return the exit status."""
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('netlist')
    parser.add_argument('--expect-flops', type=int, default=None)
    args = parser.parse_args()
    try:
        text = open(args.netlist, encoding='utf8').read()
    except (OSError, ValueError) as error:
        print(f'ERROR cannot read {args.netlist}: {error}', file=sys.stderr)
        return 2

    violations = []

    def violation(message):
        """Record a violation; print the first 40."""
        violations.append(message)
        if len(violations) <= 40:
            print(f'VIOLATION  {message}')

    # 1. The syntax.
    tokens, comment_count = tokenize(text)
    stray_tokens = []
    for token in tokens:
        if token[0] == 'bad':
            stray_tokens.append(token)
    if stray_tokens:
        violation(f"{len(stray_tokens)} characters outside the accepted "
                  f"subset, first '{stray_tokens[0][1]}' on line "
                  f"{stray_tokens[0][2]}")
    netlist = Parser(tokens, violation)
    netlist.parse()

    # Declarations: name -> range (None for a scalar) and port direction.
    range_of, directions = {}, collections.defaultdict(set)
    for kind, declared_range, names, line in netlist.declarations:
        for name in names:
            if name in range_of and range_of[name] != declared_range:
                violation(f'line {line}: {name} is declared with two '
                          f'different ranges')
            range_of.setdefault(name, declared_range)
            if kind != 'wire':
                directions[name].add(kind)
    if len(set(netlist.ports)) != len(netlist.ports):
        violation('a port is named twice in the module header')
    for name in netlist.ports:
        if len(directions.get(name, ())) != 1:
            violation(f'port {name} has {len(directions.get(name, ()))} '
                      f'direction declarations')
    for name in sorted(set(directions) - set(netlist.ports)):
        violation(f'{name} has a direction but is not in the port list')
    if ('clk' not in netlist.ports or directions.get('clk') != {'input'}
            or range_of.get('clk', 0) is not None):
        violation('clk is not a scalar input port of the module')

    def net_key(reference, where):
        """One net as a string.

        'name' for a scalar, 'name [i]' for one bit of a vector.
        """
        name, index = reference
        select = '' if index is None else f' [{index}]'
        if name not in range_of:
            violation(f'{where}: net {name} is not declared')
            return f'<undeclared> {name}{select}'
        declared_range = range_of[name]
        if declared_range is None:
            if index is not None:
                violation(f'{where}: bit select on the scalar net {name}')
            return name + select
        if index is None:
            violation(f'{where}: the vector {name} is used whole, not bit '
                      f'by bit')
        elif not min(declared_range) <= index <= max(declared_range):
            violation(f'{where}: {name}[{index}] is outside the declared '
                      f'range')
        return name + select

    # Instances and their pins.
    # (cell, family, name, {pin: net})
    instances = []
    # net -> [(instance name, pin)]
    drivers = collections.defaultdict(list)
    # net -> [(instance index, pin)]
    consumers = collections.defaultdict(list)
    for cell, name, connections, line in netlist.instances:
        family = family_of(cell)
        pins = {}
        instance_index = len(instances)
        for pin, reference in connections:
            if pin in pins:
                violation(f'{name}: pin {pin} connected twice')
                continue
            if isinstance(reference, str):
                net = reference
            else:
                net = net_key(reference, f'{name} pin {pin}')
            pins[pin] = net
            direction = pin_direction(family, pin)
            if direction is None:
                violation(f'{name} ({cell}): unknown pin {pin}')
            elif net == '':
                # Explicitly unconnected.
                continue
            elif net == CONSTANT:
                if direction == 'out':
                    violation(f'{name} ({cell}): output pin {pin} is tied '
                              f'to a constant')
            elif direction == 'out':
                drivers[net].append((name, pin))
            else:
                consumers[net].append((instance_index, pin))
        instances.append((cell, family, name, pins))
    assigns = []
    for left, right, line in netlist.assigns:
        left_net = net_key(left, f'assign on line {line}')
        right_net = net_key(right, f'assign on line {line}')
        assigns.append((left_net, right_net))
    assigned_nets, assign_sources = set(), set()
    for left_net, right_net in assigns:
        assigned_nets.add(left_net)
        assign_sources.add(right_net)

    # 3, 4. Sequential cells.
    flops = []
    for instance_index, (cell, family, name, pins) in enumerate(instances):
        if STATE_FAMILY.match(family) or STATE_PINS & set(pins):
            if family != 'dffq' or set(pins) != {'D', 'CLK', 'Q'}:
                violation(f'{name} ({cell}, pins {sorted(pins)}): not a '
                          f'plain dffq with pins D, CLK, Q')
            else:
                flops.append(instance_index)
    flop_cell_counts = collections.Counter()
    for instance_index in flops:
        flop_cell_counts[instances[instance_index][0]] += 1
    if not flops:
        violation('the netlist has no flop')
    if args.expect_flops is not None and len(flops) != args.expect_flops:
        violation(f'{len(flops)} flops, expected {args.expect_flops}')

    instance_by_name = {}
    for instance in instances:
        instance_by_name[instance[2]] = instance
    if len(instance_by_name) != len(instances):
        violation('two instances share a name')
    if drivers.get('clk') or 'clk' in assigned_nets:
        violation('the port clk is driven inside the module')

    # 5. Every flop clock traces back to clk through buffers.
    buffer_levels = collections.Counter()
    for instance_index in flops:
        _, _, name, pins = instances[instance_index]
        net, depth, seen = pins['CLK'], 0, set()
        while net != 'clk':
            if net in ('', CONSTANT):
                violation(f'{name}: its clock path ends at a pin that is '
                          f'unconnected or tied to a constant')
                break
            if net in seen:
                violation(f'{name}: loop on its clock path at {net}')
                break
            seen.add(net)
            if net in assigned_nets:
                violation(f'{name}: its clock path goes through an assign '
                          f'({net})')
                break
            net_drivers = drivers.get(net, [])
            if len(net_drivers) != 1:
                violation(f'{name}: clock path net {net} has '
                          f'{len(net_drivers)} drivers')
                break
            driver = instance_by_name[net_drivers[0][0]]
            if not is_buffer(driver):
                violation(f'{name}: clock path net {net} is driven by '
                          f'{net_drivers[0][0]} ({driver[0]}), not a buffer')
                break
            net, depth = driver[3]['I'], depth + 1
        else:
            buffer_levels[depth] += 1

    # 6. The clock network (forward from clk through buffers) feeds only
    # buffers, flop CLK pins and dummy loads.
    clock_nets, frontier, clock_buffer_count = {'clk'}, ['clk'], 0
    while frontier:
        net = frontier.pop()
        for instance_index, pin in consumers.get(net, []):
            instance = instances[instance_index]
            if is_buffer(instance) and pin == 'I':
                clock_buffer_count += 1
                buffer_output = instance[3]['Z']
                if (buffer_output not in ('', CONSTANT)
                        and buffer_output not in clock_nets):
                    clock_nets.add(buffer_output)
                    frontier.append(buffer_output)
    dummy_loads = []
    for net in sorted(clock_nets):
        if net != 'clk' and len(drivers.get(net, [])) != 1:
            violation(f'clock-network net {net} has '
                      f'{len(drivers.get(net, []))} drivers')
        if net in assigned_nets or net in assign_sources:
            violation(f'clock-network net {net} is used in an assign')
        if net != 'clk' and net.split(' [')[0] in netlist.ports:
            violation(f'clock-network net {net} is a module port')
        for instance_index, pin in consumers.get(net, []):
            cell, family, name, pins = instances[instance_index]
            if ((is_buffer(instances[instance_index]) and pin == 'I')
                    or (family == 'dffq' and pin == 'CLK')):
                continue
            # An instance with no connected output is a dummy load.
            drives_a_net = False
            for other_pin, other_net in pins.items():
                if (pin_direction(family, other_pin) == 'out'
                        and other_net != ''):
                    drives_a_net = True
                    break
            if not drives_a_net:
                dummy_loads.append(name)
                continue
            violation(f'clock-network net {net} feeds {name} ({cell}) pin '
                      f'{pin}: the clock is used as data')

    instances_with_pins = 0
    for instance in instances:
        if instance[3]:
            instances_with_pins += 1
    flop_summaries = []
    for cell, count in sorted(flop_cell_counts.items()):
        flop_summaries.append(f"{cell}: {count}")
    print(f'netlist: {args.netlist}')
    print(f'syntax: {len(tokens)} tokens, {comment_count} comments '
          f'(skipped, as Verilog does), module {netlist.name}, '
          f'{len(netlist.ports)} ports, {len(range_of)} declared names')
    print(f'instances: {len(instances)} ({instances_with_pins} with pins, '
          f'{len(instances) - instances_with_pins} without: fill, tap, end '
          f'cap); assigns: {len(assigns)}')
    print(f'flops: {len(flops)} ({", ".join(flop_summaries)})')
    print(f'clock network: {len(clock_nets)} nets, {clock_buffer_count} '
          f'buffers; buffer levels from clk to a flop: '
          f'{dict(sorted(buffer_levels.items()))}; dummy loads: '
          f'{len(dummy_loads)} ({", ".join(sorted(dummy_loads))})')
    if violations:
        print(f'CLK_CONE: FAIL ({len(violations)} violations)')
        return 1
    print('CLK_CONE: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
