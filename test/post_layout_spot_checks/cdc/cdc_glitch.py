"""Structural CDC and output-glitch checks on the gate-level netlist.

usage: cdc_glitch.py <netlist.nl.v> <liberty.lib>     full report; exit 1 if a gated check fails
       cdc_glitch.py --state-flops <netlist.nl.v>     print the instance names of the flops in the cones
                                                      of the decoded pins (for sta/glitch_arrivals.tcl)

Gated:
  CDC   SCK (ui_in[0]) and CS# (ui_in[2]), the host's asynchronous inputs, each go into exactly one flop D,
        and that flop's Q goes only into a second flop's D (a 2-flop synchronizer before any logic).
  pins  every output pin is a constant, a flop through buffers/inverters only, or one of the three pins
        known to be decoded (uo_out[1] DRDY, uio_out[1] IO0, uio_oe[1] IO0 enable), whose cones must
        start only at flops (no input port reaches an output combinationally).
Reported: what each input pin drives first, and the flops in each decoded cone.
"""
import collections
import re
import sys

DECODED = ('uo_out[1]', 'uio_out[1]', 'uio_oe[1]')
PASS_CELLS = ('buf_', 'clkbuf_', 'inv_', 'clkinv_', 'dlya', 'dlyb', 'dlyc', 'dlyd')


def read_netlist(path):
    src = re.sub(r'//.*', '', open(path).read())
    cells = []
    for m in re.finditer(r'(gf180mcu_fd_sc_mcu7t5v0__\w+)\s+(\\?\S+)\s*\((.*?)\);', src, re.S):
        pins = {k: re.sub(r'\s+', '', v) for k, v in
                re.findall(r'\.(\w+)\s*\(\s*(\\?[^\s()]+(?:\s*\[\d+\])?)\s*\)', m.group(3))}
        cells.append((m.group(1), m.group(2), pins))
    alias = dict(re.findall(r'assign\s+(\S+)\s*=\s*(\S+)\s*;', src))
    return cells, alias


def read_directions(lib):
    text = open(lib).read()
    dirs = {}
    for cm in re.finditer(r'cell\s*\(\s*"?(\w+)"?\s*\)\s*\{', text):
        depth, i = 1, cm.end()
        while depth:
            depth += (text[i] == '{') - (text[i] == '}')
            i += 1
        body = text[cm.end():i]
        dirs[cm.group(1)] = dict(re.findall(
            r'pin\s*\(\s*"?(\w+)"?\s*\)\s*\{[^{}]*?direction\s*:\s*"?(\w+)"?', body, re.S))
    return dirs


def is_flop(cell_type):
    return '__dff' in cell_type


def short(cell_type):
    return cell_type.split('__')[1]


def state_flops(netlist):
    """Flops whose Q is core.state[2:0] or core.pos[7]: the cones of DRDY and the IO0 enable."""
    cells, _ = read_netlist(netlist)
    wanted = {r'\core.state[0]', r'\core.state[1]', r'\core.state[2]', r'\core.pos[7]'}
    names = [name for ct, name, pins in cells if is_flop(ct) and pins.get('Q') in wanted]
    assert len(names) == 4, names
    return names


def main(netlist, lib):
    cells, alias = read_netlist(netlist)
    dirs = read_directions(lib)
    by_name = {name: (ct, pins) for ct, name, pins in cells}
    driver, loads = {}, collections.defaultdict(list)
    for ct, name, pins in cells:
        for pin, net in pins.items():
            if dirs[ct].get(pin) == 'output':
                driver[net] = (ct, name, pin)
            elif dirs[ct].get(pin) == 'input':
                loads[net].append((ct, name, pin))
    fail = []

    print('== CDC: the first cells each input pin drives')
    notes = {'ui_in[0]': 'SCK, host, asynchronous', 'ui_in[1]': 'MOSI, host, held by the protocol',
             'ui_in[2]': 'CS#, host, asynchronous', 'uio_in[1]': 'flash IO0, timed to our SCK',
             'uio_in[2]': 'flash IO1', 'uio_in[4]': 'flash IO2', 'uio_in[5]': 'flash IO3',
             'rst_n': 'TT reset', 'ena': 'TT enable'}
    for port, note in notes.items():
        first = ', '.join(f'{n}({short(c)}).{p}' for c, n, p in loads.get(port, []))
        print(f'  {port:10s} -> {first:45s} {note}')

    print('== CDC: synchronizers on the asynchronous host inputs')
    for port in ('ui_in[0]', 'ui_in[2]'):
        stages, net = [], port
        while len(stages) < 3:
            fanout = loads.get(net, [])
            if len(fanout) != 1 or not is_flop(fanout[0][0]) or fanout[0][2] != 'D':
                break
            stages.append(fanout[0][1])
            net = by_name[fanout[0][1]][1]['Q']
        print(f'  {port}: {len(stages)} flop stage(s) with fanout 1 before any logic: {" -> ".join(stages)}')
        if len(stages) < 2:
            fail.append(f'{port} has {len(stages)} single-fanout flop stage(s), need 2')

    print('== Output pins: what drives each one')
    outs = [f'{b}[{i}]' for b in ('uo_out', 'uio_out', 'uio_oe') for i in range(8)]
    for pin in outs:
        net, chain = alias.get(pin, pin), []
        kind = None
        while net in driver:
            ct, name, _ = driver[net]
            chain.append(short(ct))
            if is_flop(ct):
                kind = 'flop'
                break
            if '__tie' in ct:
                kind = 'constant'
                break
            ins = [v for k, v in by_name[name][1].items() if dirs[ct].get(k) == 'input']
            if not short(ct).startswith(PASS_CELLS) or len(ins) != 1:
                kind = 'decoded'
                break
            net = ins[0]
        if kind is None:
            kind = 'input port'
        if kind == 'decoded':
            seen, todo, flops, ports = set(), [alias.get(pin, pin)], set(), set()
            while todo:
                n = todo.pop()
                if n in seen:
                    continue
                seen.add(n)
                if n not in driver:
                    ports.add(n)
                    continue
                ct, name, _ = driver[n]
                if is_flop(ct):
                    flops.add(by_name[name][1]['Q'])
                elif '__tie' not in ct:
                    todo += [v for k, v in by_name[name][1].items() if dirs[ct].get(k) == 'input']
            detail = f'decoded from flops {sorted(flops)}' + (f', INPUT PORTS {sorted(ports)}' if ports else '')
            if pin not in DECODED:
                fail.append(f'{pin} is decoded and not one of the known pins')
            if ports:
                fail.append(f'{pin} has an input port in its cone')
        else:
            detail = ' <- '.join(chain)
            if kind == 'input port':
                fail.append(f'{pin} is driven by an input port')
        print(f'  {pin:11s} {kind:9s} {detail}')
    for x in fail:
        print('FAIL', x)
    print('== CDC/GLITCH', 'FAIL' if fail else 'PASS')
    return 1 if fail else 0


if __name__ == '__main__':
    if sys.argv[1] == '--state-flops':
        print(' '.join(state_flops(sys.argv[2])))
    else:
        sys.exit(main(sys.argv[1], sys.argv[2]))
