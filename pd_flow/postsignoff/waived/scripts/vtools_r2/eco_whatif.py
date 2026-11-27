#!/usr/bin/env python3
"""What-if driver upsizing with the signoff parasitics held fixed (calibration, not a fix).

Starting from a finished run, repeatedly: run my independent STA (run_sta_spef.sh, all 9 corners, the run's own
RCX SPEFs, the reference SDC environment) with OpenSTA replace_cell ECOs; for every net that still has a max-slew
violation at any corner, move its driver one drive strength up within the same cell family (skipping cells the
run excludes from PnR); stop when no corner has a violation. Routing is not redone, so the result is an estimate:
it ignores the wider footprints (legalisation moves, re-route) and the extra coupling they could bring.

usage: eco_whatif.py <run_dir> <out_dir> [--max-iter N]
Writes <out_dir>/eco.txt (instance cell), <out_dir>/eco_summary.json, and the last STA reports in <out_dir>/sta/.
"""
import argparse, fnmatch, json, os, re, shutil, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wvlib, extract_violations as ev

TOOLS = os.path.dirname(os.path.abspath(__file__))
CORNERS = wvlib.CORNERS
PFX = 'gf180mcu_fd_sc_mcu7t5v0__'


def excluded_patterns(resolved, run):
    pats = list(resolved.get('EXTRA_EXCLUDED_CELLS') or [])
    p = resolved.get('PNR_EXCLUDED_CELL_FILE')
    if p and os.path.exists(p):
        pats += [l.strip() for l in open(p) if l.strip() and not l.startswith('#')]
    return pats


def family_sizes(lib, pats):
    fam = {}
    for c in lib:
        m = re.match(r'^(.*)_(\d+)$', c)
        if not m or any(fnmatch.fnmatch(c, p) for p in pats):
            continue
        fam.setdefault(m.group(1), []).append((int(m.group(2)), c))
    return {k: [c for _, c in sorted(v)] for k, v in fam.items()}


def next_size(cell, fams):
    m = re.match(r'^(.*)_(\d+)$', cell)
    if not m:
        return None
    sizes = fams.get(m.group(1), [])
    cur = int(m.group(2))
    for c in sizes:
        if int(re.match(r'^.*_(\d+)$', c).group(1)) > cur:
            return c
    return None


def run_sta(run, out, eco_path):
    env = dict(os.environ, WV_ECO=eco_path)
    env.pop('WV_PROBE_LIMITS', None); env.pop('WV_NETS', None); env.pop('WV_NO_SPEF', None)
    if os.path.exists(out):
        shutil.rmtree(out)
    r = subprocess.run(['bash', os.path.join(TOOLS, 'run_sta_spef.sh'), run, out] + CORNERS, env=env,
                       capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'STA failed: {r.stdout[-2000:]} {r.stderr[-2000:]}')
    res = {}
    for c in CORNERS:
        counts = dict(l.split()[:2] for l in open(os.path.join(out, f'{c}.counts')) if len(l.split()) >= 2)
        chk = wvlib.read_checks_rpt(os.path.join(out, f'{c}.violators.rpt'), whole_file=True)
        t = {}
        for l in open(os.path.join(out, f'{c}.timing.rpt')):
            m = re.match(r'^(tns max|wns max|worst slack max|worst slack min)\s+(\S+)', l)
            if m:
                t[m.group(1)] = float(m.group(2))
        log = open(os.path.join(out, f'{c}.log')).read()
        res[c] = dict(slew=int(counts['slew']), cap=int(counts['cap']), fanout=int(counts['fanout']),
                      slew_pins=[p for p, *_ in chk['slew']], timing=t,
                      eco_lines=len(re.findall(r'^ECO replace_cell', log, re.M)))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('run'); ap.add_argument('out'); ap.add_argument('--max-iter', type=int, default=10)
    a = ap.parse_args()
    run = os.path.abspath(a.run); os.makedirs(a.out, exist_ok=True); out = os.path.abspath(a.out)
    R = ev.load_run(run, 'max_ss_125C_3v00', cache=os.path.join(TOOLS, '.cache'))
    nets = ev.build_nets(R); p2n = ev.pin_to_net(R); lib = R['lib']
    fams = family_sizes(lib, excluded_patterns(R['resolved'], run))
    master = {i: c for i, (c, _) in R['insts'].items()}
    eco, history = {}, []
    eco_path = os.path.join(out, 'eco.txt')
    for it in range(a.max_iter + 1):
        with open(eco_path, 'w') as f:
            for i in sorted(eco):
                f.write(f'{i} {eco[i]}\n')
        res = run_sta(run, os.path.join(out, 'sta'), eco_path)
        bad_nets = set()
        for c in CORNERS:
            assert res[c]['eco_lines'] == len(eco), f'{c}: ECO lines applied {res[c]["eco_lines"]} != {len(eco)}'
            for p in res[c]['slew_pins']:
                bad_nets.add(p2n[wvlib.unescape_report_name(p)])
        area = sum(lib[eco[i]]['area'] - lib[master[i]]['area'] for i in eco)
        history.append(dict(iter=it, changes=len(eco), area_delta_um2=round(area, 4),
                            slew={c: res[c]['slew'] for c in CORNERS}, cap={c: res[c]['cap'] for c in CORNERS},
                            fanout={c: res[c]['fanout'] for c in CORNERS}, violating_nets=sorted(bad_nets)))
        print(f'iter {it}: changes {len(eco)} area +{area:.4f} um2; slew ' +
              ' '.join(f'{c.split("_")[0]}_{c.split("_")[1]}={res[c]["slew"]}' for c in CORNERS if res[c]['slew']) +
              f'; violating nets {len(bad_nets)}')
        if not bad_nets:
            break
        stuck = []
        for n in sorted(bad_nets):
            di, dp, dc = nets[n]['drivers'][0]
            cur = eco.get(di, master[di])
            nx = next_size(cur, fams)
            if nx is None:
                stuck.append((n, di, cur))
            else:
                eco[di] = nx
        if stuck:
            print('no larger size for:', stuck)
            break
    summ = dict(run=run, iterations=history,
                changes=[dict(inst=i, from_cell=master[i].replace(PFX, ''), to_cell=eco[i].replace(PFX, ''),
                              area_delta_um2=round(lib[eco[i]]['area'] - lib[master[i]]['area'], 4))
                         for i in sorted(eco)],
                final_timing={c: res[c]['timing'] for c in CORNERS})
    json.dump(summ, open(os.path.join(out, 'eco_summary.json'), 'w'), indent=1)
    print('final timing (setup ws / hold ws):')
    for c in CORNERS:
        t = res[c]['timing']
        print(f'  {c}: setup {t.get("worst slack max")} hold {t.get("worst slack min")} tns {t.get("tns max")}')
    return 0 if not bad_nets else 1


if __name__ == '__main__':
    sys.exit(main())
