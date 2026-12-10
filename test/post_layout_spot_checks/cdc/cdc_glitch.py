"""Structural CDC and output-glitch checks on the gate-level netlist.

usage: cdc_glitch.py <netlist.nl.v> <liberty.lib>
           full report; exit 1 if a gated check fails
       cdc_glitch.py --state-flops <netlist.nl.v>
           print the instance names of the flops in the cones of the
           decoded pins (for sta/glitch_arrivals.tcl)

Gated:
  CDC   SCK (ui_in[0]) and CS# (ui_in[2]), the host's asynchronous inputs,
        each go into exactly one flop D, and that flop's Q goes only into
        a second flop's D (a 2-flop synchronizer before any logic).
  pins  every output pin is a constant, a flop through buffers/inverters
        only, or one of the three pins known to be decoded (uo_out[1]
        DRDY, uio_out[1] IO0, uio_oe[1] IO0 enable), whose cones must
        start only at flops (no input port reaches an output
        combinationally).
Reported: what each input pin drives first, and the flops in each decoded
cone.
"""
import collections
import re
import sys

# The output pins known to be decoded from several flops.
DECODED_PINS = ('uo_out[1]', 'uio_out[1]', 'uio_oe[1]')
# Cells that pass one signal through unchanged (or inverted, or delayed).
PASS_THROUGH_CELLS = ('buf_', 'clkbuf_', 'inv_', 'clkinv_', 'dlya', 'dlyb',
                      'dlyc', 'dlyd')
INSTANCE_PATTERN = re.compile(
    r'(gf180mcu_fd_sc_mcu7t5v0__\w+)\s+(\\?\S+)\s*\((.*?)\);', re.S)
PIN_PATTERN = re.compile(
    r'\.(\w+)\s*\(\s*(\\?[^\s()]+(?:\s*\[\d+\])?)\s*\)')


def read_netlist(path):
    """Return the instances (cell type, name, {pin: net}) and assigns."""
    source = re.sub(r'//.*', '', open(path).read())
    cells = []
    for instance in INSTANCE_PATTERN.finditer(source):
        pins = {}
        for pin, net in PIN_PATTERN.findall(instance.group(3)):
            pins[pin] = re.sub(r'\s+', '', net)
        cells.append((instance.group(1), instance.group(2), pins))
    aliases = dict(re.findall(r'assign\s+(\S+)\s*=\s*(\S+)\s*;', source))
    return cells, aliases


def read_directions(liberty_path):
    """Map each liberty cell to {pin: direction}."""
    text = open(liberty_path).read()
    directions = {}
    for cell in re.finditer(r'cell\s*\(\s*"?(\w+)"?\s*\)\s*\{', text):
        # Find the end of the cell's { ... } group.
        depth, index = 1, cell.end()
        while depth:
            depth += (text[index] == '{') - (text[index] == '}')
            index += 1
        body = text[cell.end():index]
        directions[cell.group(1)] = dict(re.findall(
            r'pin\s*\(\s*"?(\w+)"?\s*\)\s*\{[^{}]*?direction\s*:\s*"?(\w+)"?',
            body, re.S))
    return directions


def is_flop(cell_type):
    """Return whether the cell type is a flip-flop."""
    return '__dff' in cell_type


def short_name(cell_type):
    """Return the cell type without the library prefix."""
    return cell_type.split('__')[1]


def state_flops(netlist):
    """Flops whose Q is core.state[2:0] or core.pos[7].

    These are the cones of DRDY and the IO0 enable.
    """
    cells, _ = read_netlist(netlist)
    wanted_nets = {r'\core.state[0]', r'\core.state[1]', r'\core.state[2]',
                   r'\core.pos[7]'}
    names = []
    for cell_type, name, pins in cells:
        if is_flop(cell_type) and pins.get('Q') in wanted_nets:
            names.append(name)
    assert len(names) == 4, names
    return names


def input_nets(cell_type, pins, directions):
    """Return the nets on the input pins of one instance."""
    nets = []
    for pin, net in pins.items():
        if directions[cell_type].get(pin) == 'input':
            nets.append(net)
    return nets


def main(netlist, liberty_path):
    """Run the checks, print the report and return the exit status."""
    cells, aliases = read_netlist(netlist)
    directions = read_directions(liberty_path)
    cell_by_name = {}
    for cell_type, name, pins in cells:
        cell_by_name[name] = (cell_type, pins)
    driver, loads = {}, collections.defaultdict(list)
    for cell_type, name, pins in cells:
        for pin, net in pins.items():
            if directions[cell_type].get(pin) == 'output':
                driver[net] = (cell_type, name, pin)
            elif directions[cell_type].get(pin) == 'input':
                loads[net].append((cell_type, name, pin))
    failures = []

    print('== CDC: the first cells each input pin drives')
    notes = {
        'ui_in[0]': 'SCK, host, asynchronous',
        'ui_in[1]': 'MOSI, host, held by the protocol',
        'ui_in[2]': 'CS#, host, asynchronous',
        'uio_in[1]': 'flash IO0, timed to our SCK',
        'uio_in[2]': 'flash IO1', 'uio_in[4]': 'flash IO2',
        'uio_in[5]': 'flash IO3',
        'rst_n': 'TT reset', 'ena': 'TT enable',
    }
    for port, note in notes.items():
        first_loads = []
        for cell_type, name, pin in loads.get(port, []):
            first_loads.append(f'{name}({short_name(cell_type)}).{pin}')
        first = ', '.join(first_loads)
        print(f'  {port:10s} -> {first:45s} {note}')

    print('== CDC: synchronizers on the asynchronous host inputs')
    for port in ('ui_in[0]', 'ui_in[2]'):
        stages, net = [], port
        while len(stages) < 3:
            fanout = loads.get(net, [])
            if (len(fanout) != 1 or not is_flop(fanout[0][0])
                    or fanout[0][2] != 'D'):
                break
            stages.append(fanout[0][1])
            net = cell_by_name[fanout[0][1]][1]['Q']
        print(f'  {port}: {len(stages)} flop stage(s) with fanout 1 before '
              f'any logic: {" -> ".join(stages)}')
        if len(stages) < 2:
            failures.append(f'{port} has {len(stages)} single-fanout flop '
                            f'stage(s), need 2')

    print('== Output pins: what drives each one')
    output_pins = []
    for bus in ('uo_out', 'uio_out', 'uio_oe'):
        for bit in range(8):
            output_pins.append(f'{bus}[{bit}]')
    for pin in output_pins:
        # Walk back through pass-through cells to what drives the pin.
        net, chain = aliases.get(pin, pin), []
        kind = None
        while net in driver:
            cell_type, name, _ = driver[net]
            chain.append(short_name(cell_type))
            if is_flop(cell_type):
                kind = 'flop'
                break
            if '__tie' in cell_type:
                kind = 'constant'
                break
            inputs = input_nets(cell_type, cell_by_name[name][1], directions)
            if (not short_name(cell_type).startswith(PASS_THROUGH_CELLS)
                    or len(inputs) != 1):
                kind = 'decoded'
                break
            net = inputs[0]
        if kind is None:
            kind = 'input port'
        if kind == 'decoded':
            # The whole combinational cone: the flops and ports it starts
            # from.
            seen, to_visit = set(), [aliases.get(pin, pin)]
            cone_flops, cone_ports = set(), set()
            while to_visit:
                cone_net = to_visit.pop()
                if cone_net in seen:
                    continue
                seen.add(cone_net)
                if cone_net not in driver:
                    cone_ports.add(cone_net)
                    continue
                cell_type, name, _ = driver[cone_net]
                if is_flop(cell_type):
                    cone_flops.add(cell_by_name[name][1]['Q'])
                elif '__tie' not in cell_type:
                    to_visit += input_nets(cell_type, cell_by_name[name][1],
                                           directions)
            detail = f'decoded from flops {sorted(cone_flops)}'
            if cone_ports:
                detail += f', INPUT PORTS {sorted(cone_ports)}'
            if pin not in DECODED_PINS:
                failures.append(f'{pin} is decoded and not one of the known '
                                f'pins')
            if cone_ports:
                failures.append(f'{pin} has an input port in its cone')
        else:
            detail = ' <- '.join(chain)
            if kind == 'input port':
                failures.append(f'{pin} is driven by an input port')
        print(f'  {pin:11s} {kind:9s} {detail}')
    for failure in failures:
        print('FAIL', failure)
    print('== CDC/GLITCH', 'FAIL' if failures else 'PASS')
    return 1 if failures else 0


if __name__ == '__main__':
    if sys.argv[1] == '--state-flops':
        print(' '.join(state_flops(sys.argv[2])))
    else:
        sys.exit(main(sys.argv[1], sys.argv[2]))
