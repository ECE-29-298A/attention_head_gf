#!/usr/bin/env python3
"""A2 of acceptance.txt: my own STA (tools/run_sta_spef.sh -> tools/sta_spef.tcl, OpenSTA of the LibreLane 3.0.14
image) on the candidate's shipped netlist and RCX SPEFs, with the REFERENCE SDC environment frozen in
tools/ref_sdc_env.tcl and the frozen base.sdc, at all 9 corners - whatever SDC or limits the candidate's own flow used.

PASS iff at every corner: slew 0, cap 0, fanout <= --max-fanout (0); setup worst slack >= 0 and hold worst slack >= 0;
every unannotated driver (report_parasitic_annotation -report_unannotated) drives NO load in the shipped netlist
(unused input ports, outputs of CTS dummy loads): an unannotated net with loads would be analysed without its wire
and look better than it is; 0 partially annotated drivers; and my counts equal the flow's own (final/metrics.json) -
a disagreement means one of the two analyses is not what we think.
On the reference: 9 unused input ports + clkload0/ZN, clkload1/ZN, all load-free.
usage: check_independent_sta.py <run_dir> <out_dir> [--max-fanout N]
"""
import argparse, json, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wvlib
import extract_violations as ev
TOOLS = os.path.dirname(os.path.abspath(__file__))


def unannotated(path):
    """(count, names, partial count) from report_parasitic_annotation -report_unannotated."""
    names, n, part, sect = [], None, None, None
    for l in open(path, errors='replace'):
        s = l.strip()
        m = re.match(r'^Found (\d+) unannotated drivers', s)
        if m:
            n = int(m.group(1)); sect = 'un'; continue
        m = re.match(r'^Found (\d+) partially unannotated drivers', s)
        if m:
            part = int(m.group(1)); sect = 'part'; continue
        if s and sect == 'un':
            names.append(wvlib.unescape_report_name(s.split()[0]))
    if n is not None and n != len(names):
        raise SystemExit(f'{path}: {n} unannotated drivers announced, {len(names)} listed')
    return n, sorted(set(names)), part


def load_free(run, names):
    """names of unannotated drivers that DO have loads in the shipped netlist (must be empty)."""
    R = ev.load_run(run, 'nom_tt_025C_3v30', cache=os.path.join(TOOLS, '.cache'))
    nets = ev.build_nets(R)
    bad = []
    for d in names:
        if '/' in d:
            inst, pin = d.rsplit('/', 1)
            if inst not in R['insts']:
                bad.append(d + ' (instance not in netlist)'); continue
            net = R['insts'][inst][1].get(pin)
        else:
            net = R['port_net'].get(d) if d in R['ports'] else None
            if d not in R['ports']:
                bad.append(d + ' (port not in netlist)'); continue
        if net is not None and nets.get(net, {}).get('loads'):
            bad.append(f'{d} drives {net} with {len(nets[net]["loads"])} loads')
    return bad


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('run'); ap.add_argument('out')
    ap.add_argument('--max-fanout', type=int, default=0)
    a = ap.parse_args()
    run, out = os.path.abspath(a.run), os.path.abspath(a.out)
    env = {k: v for k, v in os.environ.items() if not k.startswith('WV_')}
    env['WV_PROBE_LIMITS'] = '2.5'   # near-limit distribution, informational (fragility), not part of the verdict
    env['WV_CAP_PROBE'] = '0.0001'   # stage 3: per-pin load dump for cap margins (tools/cap_margin.py), informational
    r = subprocess.run(['bash', os.path.join(TOOLS, 'run_sta_spef.sh'), run, out] + wvlib.CORNERS, env=env,
                       capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout, r.stderr); print('FAIL: STA did not run'); return 2
    metrics = json.load(open(os.path.join(run, 'final', 'metrics.json')))
    problems, rows, all_un = [], [], set()
    for c in wvlib.CORNERS:
        cnt = dict(l.split()[:2] for l in open(os.path.join(out, f'{c}.counts')) if len(l.split()) >= 2)
        t = {}
        for l in open(os.path.join(out, f'{c}.timing.rpt')):
            m = re.match(r'^(tns max|wns max|worst slack max|worst slack min)\s+(\S+)', l)
            if m:
                t[m.group(1)] = float(m.group(2))
        n_un, un, n_part = unannotated(os.path.join(out, f'{c}.annot.rpt'))
        all_un |= set(un)
        if n_part != 0:
            problems.append(f'{c}: {n_part} partially annotated drivers')
        s, cp, fo = int(cnt['slew']), int(cnt['cap']), int(cnt['fanout'])
        rows.append(dict(corner=c, slew=s, cap=cp, fanout=fo, setup_ws=t.get('worst slack max'), hold_ws=t.get('worst slack min'),
                         unannotated=n_un))
        print(f'{c:18s} slew {s:4d} cap {cp:3d} fanout {fo:3d}  setup ws {t.get("worst slack max"):9.4f}  '
              f'hold ws {t.get("worst slack min"):8.4f}  unannotated drivers {n_un}')
        for k, mk in (('slew', 'max_slew'), ('cap', 'max_cap'), ('fanout', 'max_fanout')):
            fl = metrics.get(f'design__{mk}_violation__count__corner:{c}')
            if fl != {'slew': s, 'cap': cp, 'fanout': fo}[k]:
                problems.append(f'{c} {k}: mine {({"slew": s, "cap": cp, "fanout": fo})[k]}, flow {fl}')
        if t.get('worst slack max', -1) < 0 or t.get('worst slack min', -1) < 0:
            problems.append(f'{c}: negative worst slack {t}')
        pr = os.path.join(out, f'{c}.probe_2.5.rpt')
        if os.path.exists(pr):
            sl = [float(x[2]) for x in wvlib.read_checks_rpt(pr, whole_file=True)['slew']]
            rows[-1].update(worst_slew=max(sl) if sl else None, pins_gt_2p85=sum(v > 2.85 for v in sl),
                            pins_gt_2p95=sum(v > 2.95 for v in sl))
            print(f'{"":18s} near limit: worst slew {rows[-1]["worst_slew"]} ns, pins > 2.85: {rows[-1]["pins_gt_2p85"]}, '
                  f'> 2.95: {rows[-1]["pins_gt_2p95"]}')
            if rows[-1]['worst_slew'] is not None and 2.95 < rows[-1]['worst_slew'] <= 3.0:
                print(f'{"":18s} NOTE fragile: worst slew within 0.05 ns of the limit (A10 and a re-harden must reproduce it)')
        log = open(os.path.join(out, f'{c}.log'), errors='replace').read()
        for w in re.findall(r'^(?:Warning|Error).*$', log, re.M):
            if 'STA-' in w or 'not found' in w or 'Error' in w:
                problems.append(f'{c}: log: {w[:160]}')
    bad = load_free(run, sorted(all_un))
    print(f'unannotated drivers (union over corners): {len(all_un)}; with loads: {len(bad)}')
    problems += [f'unannotated driver with loads: {b}' for b in bad]
    drv_ok = all(r_['slew'] == 0 and r_['cap'] == 0 and r_['fanout'] <= a.max_fanout for r_ in rows)
    for p in problems:
        print('PROBLEM', p)
    ok = drv_ok and not problems
    print('PASS' if ok else 'FAIL' + ('' if drv_ok else ': violations present') + (f'; {len(problems)} problems' if problems else ''))
    json.dump(dict(run=run, corners=rows, unannotated=sorted(all_un), problems=problems, pass_=ok), open(os.path.join(out, 'A2_result.json'), 'w'), indent=1)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
