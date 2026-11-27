#!/usr/bin/env python3
"""A1/A2 of acceptance.txt: max slew / cap / fanout of all 9 corners read from the flow's signoff STA reports
themselves (the last OpenROAD.STAPostPNR step's <corner>/checks.rpt), against the unchanged limits.

For every corner it checks, and prints, one line:
  - the corner directory exists, and the step ran exactly the 9 expected corners (no more, no fewer);
  - the report's violator tables, the report's own "violation count" lines and final/metrics.json agree;
  - every violator row carries the reference limit (slew 3.0 ns, cap 0.2 pF, fanout 16);
  - the corner's step env sets the reference SDC values (MAX_TRANSITION_CONSTRAINT 3.0, MAX_CAPACITANCE 0.2, ...),
    and sta.log read exactly one SDC whose sha256 is the frozen base.sdc (34c8f331...): the image's base.sdc, or a
    byte-identical copy named by SIGNOFF_SDC_FILE (base.sdc is self-contained and env-driven, so with the same env
    the constraints are identical). A PNR_SDC_FILE (P&R-only constraints) is reported as a NOTE, never as a pass
    reason: whatever P&R used, the SDC that signoff read must hash to the frozen base.sdc;
  - sta.log read the netlist and the SPEF that final/ ships (sha256 equal), so the reports are about the shipped views;
  - unannotated nets after the flow's filter: 0 (metrics).
Verdict: PASS only if slew = 0 and cap = 0 at all 9 corners, fanout <= --max-fanout (default 0, today's value), and
every consistency check holds. Exit 0 = PASS, 1 = FAIL, 2 = cannot read.
usage: check_drv_reports.py <run_dir> [--max-fanout N] [--allow-r32-handoff] [--json out.json]
Stage-2 copy: an SDC read from CI's amd64 image path (/nix/store/8y4m6wgn...) is hashed through the same host copy
(the two images' librelane/ trees are identical except 4 shebang lines, stage2/image_parity/); --allow-r32-handoff
accepts exactly the pinned r32 meta (see diff_signoff_config.py R32_META) instead of requiring no substitution.
"""
import argparse, glob, hashlib, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wvlib

TOOLS = os.path.dirname(os.path.abspath(__file__))
REF_ENV = {  # the reference run's step-55 env (orch_head_17808ff), frozen in tools/ref_sdc_env.tcl
    'MAX_TRANSITION_CONSTRAINT': '3.0', 'MAX_CAPACITANCE_CONSTRAINT': '0.2', 'MAX_FANOUT_CONSTRAINT': '16',
    'OUTPUT_CAP_LOAD': '72.91', 'CLOCK_PERIOD': '100.0', 'CLOCK_PORT': 'clk', 'IO_DELAY_CONSTRAINT': '20.0',
    'TIME_DERATING_CONSTRAINT': '5.0', 'CLOCK_UNCERTAINTY_CONSTRAINT': '0.25',
    'CLOCK_TRANSITION_CONSTRAINT': '0.1499999999999999944488848768742172978818416595458984375',
    'SYNTH_DRIVING_CELL': 'gf180mcu_fd_sc_mcu7t5v0__inv_1/ZN', 'SYNTH_CLK_DRIVING_CELL': 'gf180mcu_fd_sc_mcu7t5v0__inv_4/ZN',
    'OPENLANE_SDC_IDEAL_CLOCKS': '0',
}
LIMITS = {'slew': 3.0, 'cap': 0.2, 'fanout': 16.0}
BASE_SDC_SHA = '34c8f331c366db51a78ed8a0d2a7bbac3b6c1cfe0277a04c6aca9ba4948e7f78'
IMG_LL = '/nix/store/f8bhalkl3s4vjwd7g271xz92bra8yrm5-python3-3.13.9-env/lib/python3.13/site-packages/librelane/'
IMG_LL_AMD64 = '/nix/store/8y4m6wgn5kqlbig1qwnwbxijqqp0jwib-python3-3.13.9-env/lib/python3.13/site-packages/librelane/'
R32_META = {'version': 1, 'flow': 'Classic', 'step': None, 'librelane_version': '3.0.14',
            'substituting_steps': {'Odb.ManualMacroPlacement': None,
                                   'Odb.ManualGlobalPlacement': 'Odb.ManualMacroPlacement'}}
HOST_LL = '/Users/samuelzhang/ttharden/fx_src/librelane/'  # host copy, sha256-identical to the image's scripts


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def tcl_env(path):
    env = {}
    for l in open(path, encoding='utf8', errors='replace'):
        m = re.match(r'^set ::env\((\w+)\) (.*)$', l.rstrip('\n'))
        if m:
            v = m.group(2).strip()
            if len(v) >= 2 and v[0] == '{' and v[-1] == '}':
                v = v[1:-1]
            env[m.group(1)] = v.strip('"')
    return env


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('run'); ap.add_argument('--max-fanout', type=int, default=0); ap.add_argument('--json')
    ap.add_argument('--allow-r32-handoff', action='store_true')
    a = ap.parse_args()
    run = os.path.abspath(a.run)
    steps = sorted(glob.glob(os.path.join(run, '*-openroad-stapostpnr')), key=lambda p: int(os.path.basename(p).split('-')[0]))
    if not steps:
        print('FAIL cannot find an OpenROAD.STAPostPNR step'); return 2
    step = steps[-1]
    metrics = json.load(open(os.path.join(run, 'final', 'metrics.json')))
    meta = json.load(open(os.path.join(run, 'resolved.json'))).get('meta', {})
    if a.allow_r32_handoff and meta == R32_META:
        problems_meta = []
    elif meta.get('librelane_version') != '3.0.14' or meta.get('substituting_steps') or meta.get('flow'):
        problems_meta = [f'resolved.json meta {meta} (expected LibreLane 3.0.14, stock flow, no substituting_steps'
                         + (', or exactly the pinned r32 meta' if a.allow_r32_handoff else '') + ')']
    else:
        problems_meta = []
    top = json.load(open(os.path.join(run, 'resolved.json')))['DESIGN_NAME']
    final_nl = os.path.join(run, 'final', 'nl', f'{top}.nl.v')
    problems, rows, notes = list(problems_meta), [], []
    present = sorted(d for d in os.listdir(step) if os.path.isdir(os.path.join(step, d)))
    if sorted(present) != sorted(wvlib.CORNERS):
        problems.append(f'corner dirs in {os.path.basename(step)} are {present}, expected the 9 reference corners')
    tot = {'slew': 0, 'cap': 0, 'fanout': 0}
    for c in wvlib.CORNERS:
        cd = os.path.join(step, c)
        rp = os.path.join(cd, 'checks.rpt')
        if not os.path.exists(rp):
            problems.append(f'{c}: no checks.rpt'); continue
        r = wvlib.read_checks_rpt(rp)
        if not r['section_found']:
            problems.append(f'{c}: no report_check_types section in checks.rpt')
        line = {}
        for k, mk in (('slew', 'max_slew'), ('cap', 'max_cap'), ('fanout', 'max_fanout')):
            n_tab = len(r[k]); n_line = r['counts'].get(k); n_met = metrics.get(f'design__{mk}_violation__count__corner:{c}')
            line[k] = n_tab
            tot[k] += n_tab
            if not (n_tab == n_line == n_met):
                problems.append(f'{c} {k}: table {n_tab}, count line {n_line}, metrics {n_met} disagree')
            bad = [row for row in r[k] if abs(float(row[1]) - LIMITS[k]) > 1e-6]
            if bad:
                problems.append(f'{c} {k}: {len(bad)} rows carry a limit other than {LIMITS[k]} (e.g. {bad[0]})')
        envs = glob.glob(os.path.join(cd, '_env*.tcl'))
        if len(envs) != 1:
            problems.append(f'{c}: expected one _env*.tcl, found {len(envs)}')
        else:
            env = tcl_env(envs[0])
            for k, v in REF_ENV.items():
                if env.get(k) != v:
                    problems.append(f'{c}: env {k} = {env.get(k)!r}, reference {v!r}')
            if env.get('PNR_SDC_FILE'):
                notes.append(f'{c}: PNR_SDC_FILE = {env["PNR_SDC_FILE"]} (P&R constraints; signoff judged by the SDC it read)')
            sof = env.get('SIGNOFF_SDC_FILE')
        log = open(os.path.join(cd, 'sta.log'), encoding='utf8', errors='replace').read()
        sdcs = re.findall(r"Reading design constraints file at '([^']+)'", log)
        nls = re.findall(r"Reading top-level netlist at '([^']+)'", log)
        spefs = re.findall(r"Reading top-level design parasitics for the '[^']+' corner at '([^']+)'", log)
        if len(sdcs) != 1:
            problems.append(f'{c}: SDC read {sdcs}, expected exactly one file')
        else:
            hp = sdcs[0]
            for pre in (IMG_LL, IMG_LL_AMD64):
                if sdcs[0].startswith(pre):
                    hp = HOST_LL + sdcs[0][len(pre):]
            if sdcs[0].startswith('/nix/store/') and not sdcs[0].startswith((IMG_LL, IMG_LL_AMD64)):
                problems.append(f'{c}: SDC {sdcs[0]} is inside a different LibreLane image than 3.0.14')
            elif not os.path.exists(hp) or sha(hp) != BASE_SDC_SHA:
                problems.append(f'{c}: SDC read {sdcs[0]} (hashed at {hp}) differs from the frozen base.sdc')
            elif sdcs[0] not in (IMG_LL + 'scripts/base.sdc', IMG_LL_AMD64 + 'scripts/base.sdc'):
                notes.append(f'{c}: signoff read {sdcs[0]}, a byte-identical copy of base.sdc')
            if len(envs) == 1 and sof and sof != sdcs[0]:
                problems.append(f'{c}: SIGNOFF_SDC_FILE = {sof} but sta.log read {sdcs[0]}')
        if len(nls) != 1 or not os.path.exists(nls[0]) or sha(nls[0]) != sha(final_nl):
            problems.append(f'{c}: netlist read {nls} is not byte-identical to final/nl')
        rc = c.split('_')[0]
        fsp = os.path.join(run, 'final', 'spef', rc, f'{top}.{rc}.spef')
        if len(spefs) != 1 or not os.path.exists(spefs[0]) or sha(spefs[0]) != sha(fsp):
            problems.append(f'{c}: SPEF read {spefs} is not byte-identical to {fsp}')
        un = metrics.get(f'timing__unannotated_net_filtered__count__corner:{c}')
        if un != 0:
            problems.append(f'{c}: unannotated nets after filter = {un}')
        rows.append(dict(corner=c, **line))
        print(f'{c:18s} slew {line["slew"]:4d}  cap {line["cap"]:3d}  fanout {line["fanout"]:3d}')
    verdict_drv = tot['slew'] == 0 and tot['cap'] == 0 and all(r['fanout'] <= a.max_fanout for r in rows)
    print(f'step {os.path.basename(step)}; totals slew {tot["slew"]} cap {tot["cap"]} fanout {tot["fanout"]}')
    for n in notes:
        print('NOTE', n)
    for p in problems:
        print('PROBLEM', p)
    ok = verdict_drv and not problems
    print('PASS' if ok else ('FAIL: ' + ('violations present' if not verdict_drv else '') +
                             ('; ' if (not verdict_drv and problems) else '') + (f'{len(problems)} consistency problems' if problems else '')))
    if a.json:
        json.dump(dict(run=run, step=step, corners=rows, totals=tot, notes=notes, problems=problems, pass_=ok), open(a.json, 'w'), indent=1)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
