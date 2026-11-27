#!/usr/bin/env python3
"""Trace the X cone of a net in a gate-level netlist using a VCD from the TT testbench.
Usage: netcone.py netlist.v dump.vcd NET TIME_PS [DEPTH] [--all]
Prints the driver tree of NET at TIME_PS (value after all changes at that time), following
only X-valued inputs unless --all. Stops at flops (dff*) and primary inputs."""
import re, sys, bisect
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from vcdq import parse, value_at

OUT_PINS = {'Z', 'ZN', 'Q', 'QN'}
ADD_OUT = {'CO', 'S'}

def outputs(typ):
    return OUT_PINS | ADD_OUT if ('__addh' in typ or '__addf' in typ) else OUT_PINS
PWR = {'VDD', 'VSS', 'VNW', 'VPW'}

def parse_netlist(path):
    text = open(path).read()
    cells = []
    for m in re.finditer(r'^\s*(gf180mcu_fd_sc_mcu7t5v0__\w+)\s+(\S+)\s*\((.*?)\);', text, re.S | re.M):
        typ, inst, body = m.groups()
        pins = {}
        for p in re.finditer(r'\.(\w+)\(\s*(\\\S+\s|[^()\s]+)\s*\)', body):
            pins[p.group(1)] = p.group(2).strip()
        cells.append((typ, inst, pins))
    driver = {}
    for typ, inst, pins in cells:
        for pin, net in pins.items():
            if pin in outputs(typ):
                driver[net] = (typ, inst, pins)
    return driver

def vcd_lookup(names, changes, prefix):
    by_name = {}
    for code, ns in names.items():
        for n in ns:
            by_name[n] = code
    def val(net, t):
        n = net
        key = prefix + n
        if key in by_name:
            return value_at(changes.get(by_name[key]), t)
        m = re.match(r'(\\?[\w.$]+)\[(\d+)\]$', n)
        if m:  # bit of a vector port
            base, idx = m.group(1), int(m.group(2))
            for k, code in by_name.items():
                mm = re.match(re.escape(prefix + base) + r'\[(\d+):(\d+)\]$', k)
                if mm:
                    hi, lo = int(mm.group(1)), int(mm.group(2))
                    v = value_at(changes.get(code), t)
                    v = v.rjust(hi - lo + 1, '0' if v[0] in '01' else v[0])
                    return v[hi - idx]
        if n.startswith("1'b"):
            return n[-1]
        return '?'
    return val

def main():
    nl, vcd, net, t = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
    depth = int(sys.argv[5]) if len(sys.argv) > 5 and not sys.argv[5].startswith('--') else 12
    show_all = '--all' in sys.argv
    driver = parse_netlist(nl)
    names, width, changes = parse(vcd)
    val = vcd_lookup(names, changes, 'tb.user_project.')
    seen = set()
    def walk(n, d, ind):
        v = val(n, t)
        drv = driver.get(n)
        tag = f"{drv[0].replace('gf180mcu_fd_sc_mcu7t5v0__','')} {drv[1]}" if drv else 'INPUT/const'
        rep = ' (seen)' if n in seen else ''
        print(f"{'  '*ind}{n} = {v}   <- {tag}{rep}")
        if n in seen or not drv or d == 0:
            return
        seen.add(n)
        typ = drv[0]
        if '__dff' in typ or '__sdff' in typ or '__latq' in typ:
            return
        for pin, inn in drv[2].items():
            if pin in outputs(typ) or pin in PWR:
                continue
            vi = val(inn, t)
            if show_all or vi not in '01':
                print(f"{'  '*(ind+1)}.{pin}:")
                walk(inn, d - 1, ind + 2)
            else:
                print(f"{'  '*(ind+1)}.{pin}: {inn} = {vi}")
    walk(net, depth, 0)

if __name__ == '__main__':
    main()
