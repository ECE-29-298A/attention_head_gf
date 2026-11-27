#!/usr/bin/env python3
"""Max-slew violators of one LibreLane run at one corner, one row per violating net, with my own cause class.

usage: extract_violations.py <run_dir (.../runs/wokwi)> <corner> <out.csv> [--json out.json]
                             [--synth-nl PATH] [--cache DIR]

Sources (all read-only, all from the run directory unless noted):
  violators      <run>/55-openroad-stapostpnr/<corner>/checks.rpt, the report_check_types -max_slew table
                 (OpenSTA lists every pin whose slew exceeds its limit: drivers and loads both)
  pin -> net     <run>/final/nl/<top>.nl.v (own tokenizer); cross-checked against the DEF NETS connections and
                 the SPEF *CONN section of the same corner (any disagreement aborts)
  pin caps       the corner's Liberty from <run>/resolved.json LIB (own parser), output-port load from the
                 run's SDC set_load (OUTPUT_CAP_LOAD)
  wire cap       <run>/final/spef/<rc>/<top>.<rc>.spef D_NET total (wire to ground + coupling; PIN_CAP NONE)
  wire length    routed length summed from <run>/final/def/<top>.def, cross-checked against
                 <run>/50-odb-reportwirelength/wire_lengths.csv (flow's own per-net report)
  resizing       driver master in the synthesized netlist (06-yosys-synthesis) vs final

Cause classes (mine; first match wins):
  PORT         the driver is a top-level input port (SDC set_driving_cell inv_1 drives it)
  DRV-WIRE     the driver pin itself violates and wire cap >= pin cap: driver too weak for a long wire
  DRV-PIN      the driver pin itself violates and pin cap > wire cap: driver too weak for its fan-out load
  RC-WIRE      the driver pin does not violate, only load pins do: slew degraded along the wire's resistance
Tags added to the class: FLOP-Q (driver is a flop output), RSZBUF (driver is a repair buffer inserted by
repair_design), UPSIZED (driver master differs from synthesis), X1 (driver is a _1 drive strength).
"""
import argparse
import csv
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wvlib  # noqa: E402

REPAIR_PREFIX = ('fanout', 'load_slew', 'wire', 'max_length', 'split', 'rebuffer', 'max_cap')


def corner_lib(resolved, corner):
    """LIB is {wildcard: [files]}; pick the entry whose wildcard matches the corner."""
    import fnmatch
    for pat, files in resolved['LIB'].items():
        if fnmatch.fnmatch(corner, pat):
            return files[0]
    raise KeyError(corner)


def output_load_pf(resolved):
    return float(resolved['OUTPUT_CAP_LOAD']) / 1000.0


def origin(inst):
    if inst == 'PIN':
        return 'port'
    if inst.startswith(REPAIR_PREFIX):
        return 'repair_buffer'
    if inst.startswith('clkbuf') or inst.startswith('clkload'):
        return 'cts'
    if inst.startswith('_'):
        return 'synth'
    return 'other'


def load_run(run, corner, cache=None, synth_nl=None):
    resolved = json.load(open(os.path.join(run, 'resolved.json')))
    top = resolved['DESIGN_NAME']
    insts, ports, assigns = wvlib.read_netlist(os.path.join(run, 'final', 'nl', f'{top}.nl.v'))
    lib = wvlib.read_liberty(corner_lib(resolved, corner), cache_dir=cache)
    rc = corner.split('_')[0]
    spef_tot, spef_conn = wvlib.read_spef(os.path.join(run, 'final', 'spef', rc, f'{top}.{rc}.spef'))
    defn = wvlib.read_def_nets(os.path.join(run, 'final', 'def', f'{top}.def'))
    wl_csv = {}
    p = os.path.join(run, '50-odb-reportwirelength', 'wire_lengths.csv')
    if os.path.exists(p):
        for row in csv.DictReader(open(p, encoding='utf8')):
            wl_csv[row['net']] = float(row['length_um'].replace('µm', '').replace('um', ''))
    synth = {}
    sp = synth_nl or os.path.join(run, '06-yosys-synthesis', f'{top}.nl.v')
    if os.path.exists(sp):
        si, _, _ = wvlib.read_netlist(sp)
        synth = {k: v[0] for k, v in si.items()}
    return dict(resolved=resolved, top=top, insts=insts, ports=ports, assigns=assigns, lib=lib,
                spef_tot=spef_tot, spef_conn=spef_conn, defn=defn, wl_csv=wl_csv, synth=synth)


def build_nets(R):
    """net -> {'drivers': [(inst, pin, cell)], 'loads': [(inst, pin, cell)]} from the Verilog netlist."""
    lib = R['lib']
    nets = {}
    for name, (cell, conns) in R['insts'].items():
        if cell not in lib:
            continue  # physical-only cells (fill, tap, endcap) have no liberty entry used here
        for pin, net in conns.items():
            d = lib[cell]['pins'].get(pin, {}).get('dir')
            if d is None:
                continue  # power pins are not in the logical netlist
            e = nets.setdefault(net, {'drivers': [], 'loads': []})
            (e['drivers'] if d == 'output' else e['loads']).append((name, pin, cell))
    # `assign <output port> = <net>;` (OpenROAD's write_verilog for ports driven by a differently named net):
    # the port is a load of <net>, as the DEF shows (- net55 ( PIN uio_oe[0] ) ...).
    port_net = {p: p for p in R['ports']}
    for lhs, rhs in R['assigns']:
        if R['ports'].get(lhs) != 'output':
            raise SystemExit(f'unexpected assign {lhs} = {rhs}: only output-port aliases are handled')
        port_net[lhs] = rhs
    for port, kind in R['ports'].items():
        e = nets.setdefault(port_net[port], {'drivers': [], 'loads': []})
        if kind == 'input':
            e['drivers'].append(('PIN', port, 'port'))
        else:
            e['loads'].append(('PIN', port, 'port'))
    R['port_net'] = port_net
    return nets


def cross_check_connectivity(R, nets):
    """Every routed signal net: same pin set in netlist, DEF and SPEF. Returns list of problems."""
    problems = []
    for net, e in nets.items():
        nl = sorted((i, p) for i, p, _ in e['drivers'] + e['loads'])
        d = R['defn'].get(net)
        if d is None:
            if len(nl) > 1:
                problems.append(f'{net}: in netlist, missing in DEF')
            continue
        dd = sorted((i, p) for i, p in d['conns'])
        if dd != nl:
            problems.append(f'{net}: netlist {nl[:4]}... != DEF {dd[:4]}...')
        if net in R['spef_conn']:
            ss = sorted((i, p) for i, p, _ in R['spef_conn'][net])
            if ss != nl:
                problems.append(f'{net}: netlist != SPEF *CONN')
    return problems


def pin_to_net(R):
    m = {}
    for name, (cell, conns) in R['insts'].items():
        for pin, net in conns.items():
            m[f'{name}/{pin}'] = net
    for port in R['ports']:
        m[port] = R['port_net'][port]
    return m


def analyse(run, corner, cache=None, synth_nl=None):
    R = load_run(run, corner, cache, synth_nl)
    nets = build_nets(R)
    problems = cross_check_connectivity(R, nets)
    if problems:
        raise SystemExit('connectivity cross-check failed:\n  ' + '\n  '.join(problems[:20]))
    p2n = pin_to_net(R)
    rpt = os.path.join(run, '55-openroad-stapostpnr', corner, 'checks.rpt')
    chk = wvlib.read_checks_rpt(rpt)
    lib, outload = R['lib'], output_load_pf(R['resolved'])
    by_net = {}
    for pin, limit, slew, slack in chk['slew']:
        pin = wvlib.unescape_report_name(pin)
        net = p2n.get(pin)
        if net is None:
            raise SystemExit(f'violating pin {pin} not found in the netlist')
        by_net.setdefault(net, []).append((pin, limit, slew, slack))
    rows = []
    for net, vpins in by_net.items():
        e = nets[net]
        assert len(e['drivers']) == 1, (net, e['drivers'])
        di, dp, dc = e['drivers'][0]
        drv_pin = dp if di == 'PIN' else f'{di}/{dp}'
        pin_cap = 0.0
        for li, lp, lc in e['loads']:
            pin_cap += outload if li == 'PIN' else (lib[lc]['pins'][lp]['cap'] or 0.0)
        wire_cap = R['spef_tot'].get(net, 0.0)
        tot = pin_cap + wire_cap
        drv_viol = any(p == drv_pin for p, *_ in vpins)
        worst = max(v[2] for v in vpins)
        limit = min(v[1] for v in vpins)
        drv_slew = next((v[2] for v in vpins if v[0] == drv_pin), None)
        max_cap = None if di == 'PIN' else lib[dc]['pins'][dp]['max_cap']
        synth_cell = R['synth'].get(di)
        tags = []
        if di != 'PIN' and dc.split('__')[-1].startswith('dff'):
            tags.append('FLOP-Q')
        if origin(di) == 'repair_buffer':
            tags.append('RSZBUF')
        if synth_cell and synth_cell != dc:
            tags.append('UPSIZED')
        if re.search(r'_1$', dc):
            tags.append('X1')
        if di == 'PIN':
            cls = 'PORT'
        elif drv_viol:
            cls = 'DRV-WIRE' if wire_cap >= pin_cap else 'DRV-PIN'
        else:
            cls = 'RC-WIRE'
        d = R['defn'].get(net, {})
        rows.append({
            'corner': corner, 'net': net,
            'driver_inst': di, 'driver_cell': dc.replace('gf180mcu_fd_sc_mcu7t5v0__', ''), 'driver_pin': dp,
            'driver_origin': origin(di),
            'synth_cell': (synth_cell or '').replace('gf180mcu_fd_sc_mcu7t5v0__', ''),
            'fanout': len(e['loads']),
            'loads': ';'.join(f'{i}/{p}({c.replace("gf180mcu_fd_sc_mcu7t5v0__", "")})' for i, p, c in e['loads']),
            'violating_pins': len(vpins),
            'driver_pin_violates': 'Y' if drv_viol else 'N',
            'driver_slew_ns': '' if drv_slew is None else f'{drv_slew:.4f}',
            'worst_slew_ns': f'{worst:.4f}', 'limit_ns': f'{limit:.4f}',
            'excess_ns': f'{worst - limit:.4f}',
            'wire_cap_pf': f'{wire_cap:.5f}', 'pin_cap_pf': f'{pin_cap:.5f}', 'total_cap_pf': f'{tot:.5f}',
            'driver_max_cap_pf': '' if max_cap is None else f'{max_cap:.4f}',
            'wire_len_um': f'{d.get("len_um", 0.0):.2f}',
            'wire_len_flow_um': '' if net not in R['wl_csv'] else f'{R["wl_csv"][net]:.2f}',
            'cause': cls + ('' if not tags else ' ' + '+'.join(tags)),
        })
    rows.sort(key=lambda r: -float(r['worst_slew_ns']))
    summary = {
        'run': os.path.abspath(run), 'corner': corner, 'report': rpt,
        'violating_pins_in_table': len(chk['slew']),
        'report_count_line': chk['counts'].get('slew'),
        'metrics_json': json.load(open(os.path.join(run, 'final', 'metrics.json'))).get(
            f'design__max_slew_violation__count__corner:{corner}'),
        'violating_nets': len(rows),
        'driver_pins_violating': sum(r['driver_pin_violates'] == 'Y' for r in rows),
        'load_pins_violating': len(chk['slew']) - sum(r['driver_pin_violates'] == 'Y' for r in rows),
        'cap_violators_in_table': len(chk['cap']), 'fanout_violators_in_table': len(chk['fanout']),
        'classes': {},
        'wirelength_def_vs_flow_max_abs_diff_um': max(
            (abs(float(r['wire_len_um']) - float(r['wire_len_flow_um'])) for r in rows if r['wire_len_flow_um']),
            default=None),
        'connectivity_cross_check': 'netlist == DEF == SPEF for every signal net',
    }
    for r in rows:
        c = r['cause'].split()[0]
        summary['classes'][c] = summary['classes'].get(c, 0) + 1
    return rows, summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('run')
    ap.add_argument('corner')
    ap.add_argument('out_csv')
    ap.add_argument('--json')
    ap.add_argument('--synth-nl')
    ap.add_argument('--cache', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '.cache'))
    a = ap.parse_args()
    rows, summary = analyse(a.run, a.corner, a.cache, a.synth_nl)
    fields = list(rows[0].keys()) if rows else ['corner', 'net']
    with open(a.out_csv, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    if a.json:
        json.dump(summary, open(a.json, 'w'), indent=1)
    print(json.dumps(summary, indent=1))
    ok = summary['violating_pins_in_table'] == summary['report_count_line'] == summary['metrics_json']
    print('COUNTS AGREE' if ok else 'COUNTS DISAGREE')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
