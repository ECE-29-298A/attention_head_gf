#!/usr/bin/env python3
"""A3 of acceptance.txt: nothing signoff measures changed. Lists EVERY difference between a reference and a candidate
harden, then fails closed: a difference is allowed only if its key is on the P&R allowlist below.

Compared (mirror = <run_dir>/../..):
  1. resolved.json, every key (mirror paths normalised to <MIRROR>);
  2. the flow's step list (step names without numbers);
  3. the signoff STA step (last *-openroad-stapostpnr): per-corner env files (all keys, paths normalised), the SDC
     file each corner read and its sha256, the corner directories;
  4. every *-checker-* step's config.json and every signoff step's config.json (KLayout DRC, Magic DRC, LVS, antenna,
     XOR, illegal overlap, STA) - all keys, paths normalised;
  5. files: src/klayout_drc/ (every file, sha256), src/*.v src/*.sv, info.yaml, test/ (tree hash), the tt/ tools
     commit, src/config.json (text diff shown, keys judged in 1.).
usage: diff_signoff_config.py <ref_run_dir> <cand_run_dir> [--json out.json]
Exit 0 = no difference outside the allowlist, 1 = at least one, 2 = cannot read.
"""
import argparse, difflib, fnmatch, glob, hashlib, json, os, re, subprocess, sys

# Keys that only steer placement / CTS / resizer / routing effort. Changing them is "making P&R work harder";
# none of them is read by RCX, STAPostPNR, the checkers, Magic/KLayout DRC, LVS or the TT precheck.
# (Verified against LibreLane 3.0.14 steps/openroad.py, flows/classic.py: they are config_vars of PnR steps only.)
PNR_ALLOW = [
    'DESIGN_REPAIR_MAX_SLEW_PCT', 'DESIGN_REPAIR_MAX_CAP_PCT', 'DESIGN_REPAIR_MAX_WIRE_LENGTH',
    'DESIGN_REPAIR_BUFFER_INPUT_PORTS', 'DESIGN_REPAIR_TIE_FANOUT', 'DESIGN_REPAIR_TIE_SEPARATION',
    'DESIGN_REPAIR_REMOVE_BUFFERS',
    'RUN_POST_GRT_DESIGN_REPAIR', 'GRT_DESIGN_REPAIR_MAX_SLEW_PCT', 'GRT_DESIGN_REPAIR_MAX_CAP_PCT',
    'GRT_DESIGN_REPAIR_MAX_WIRE_LENGTH', 'GRT_DESIGN_REPAIR_RUN_GRT',
    'RUN_POST_GRT_RESIZER_TIMING', 'RUN_POST_CTS_RESIZER_TIMING',
    'LAYERS_RC', 'VIAS_R', 'SIGNAL_WIRE_RC_LAYERS', 'CLOCK_WIRE_RC_LAYERS', 'SET_RC_VERBOSE',
    'RSZ_CORNERS', 'CTS_CORNERS', 'PNR_CORNERS',
    'PL_TARGET_DENSITY_PCT', 'PL_ROUTABILITY_DRIVEN', 'PL_TIMING_DRIVEN', 'PL_SKIP_INITIAL_PLACEMENT',
    'PL_WIRE_LENGTH_COEF', 'PL_MAX_DISPLACEMENT_X', 'PL_MAX_DISPLACEMENT_Y', 'PL_OPTIMIZE_MIRRORING',
    'PL_RESIZER_*', 'GRT_RESIZER_*', 'GPL_*', 'DPL_*',
    'CTS_SINK_CLUSTERING_SIZE', 'CTS_SINK_CLUSTERING_MAX_DIAMETER', 'CTS_CLK_MAX_WIRE_LENGTH', 'CTS_DISTANCE_BETWEEN_BUFFERS',
    'CTS_CLK_BUFFERS', 'CTS_ROOT_BUFFER', 'CTS_MAX_CAP', 'CTS_MAX_SLEW', 'CTS_BALANCE_LEVELS', 'CTS_OBSTRUCTION_AWARE',
    'GRT_OVERFLOW_ITERS', 'GRT_ANTENNA_ITERS', 'GRT_ANTENNA_MARGIN', 'GRT_MACRO_EXTENSION', 'GRT_LAYER_ADJUSTMENTS',
    'DRT_OPT_ITERS', 'DRT_ANTENNA_REPAIR_ITERS', 'DRT_ANTENNA_MARGIN', 'DRT_SAVE_SNAPSHOTS', 'DRT_SAVE_DRC_REPORT_ITERS',
    'DIODE_ON_PORTS', 'RUN_HEURISTIC_DIODE_INSERTION', 'HEURISTIC_ANTENNA_THRESHOLD', 'RUN_ANTENNA_REPAIR',
    'EXTRA_EXCLUDED_CELLS', 'PNR_EXCLUDED_CELL_FILE',
]
# Never allowed to differ even though they look like P&R knobs (the DO-NOT-CHANGE block of src/config.json, D2/F*):
NEVER = ['RUN_KLAYOUT_XOR', 'RUN_KLAYOUT_DRC', 'DESIGN_REPAIR_BUFFER_OUTPUT_PORTS', 'TOP_MARGIN_MULT',
         'BOTTOM_MARGIN_MULT', 'LEFT_MARGIN_MULT', 'RIGHT_MARGIN_MULT', 'FP_SIZING', 'GRT_ALLOW_CONGESTION',
         'FP_PDN_VPITCH', 'RUN_CTS', 'FP_PDN_MULTILAYER', 'MAGIC_DEF_LABELS', 'MAGIC_WRITE_LEF_PINONLY',
         'CLOCK_PERIOD', 'MAX_TRANSITION_CONSTRAINT', 'MAX_CAPACITANCE_CONSTRAINT', 'MAX_FANOUT_CONSTRAINT',
         'FALLBACK_SDC', 'STA_CORNERS', 'DEFAULT_CORNER']
# Allowed only if every signoff corner read an SDC whose sha256 is the frozen base.sdc (so they can only have changed
# what P&R optimised against, e.g. a PNR_SDC_FILE with tighter per-pin limits plus SIGNOFF_SDC_FILE = a byte-identical
# copy of base.sdc). Setting PNR_SDC_FILE alone makes signoff read it (openroad.py line 325, 973) -> caught by the hash.
SDC_COND = ['PNR_SDC_FILE', 'SIGNOFF_SDC_FILE']
BASE_SDC_SHA = '34c8f331c366db51a78ed8a0d2a7bbac3b6c1cfe0277a04c6aca9ba4948e7f78'
SIGNOFF_STEP_PAT = ['*-checker-*', '*-openroad-stapostpnr', '*-openroad-rcx', '*-klayout-*', '*-magic-*',
                    '*-netgen-*', '*-odb-checkdesignantennaproperties', '*-openroad-checkantennas*',
                    '*-odb-reportwirelength', '*-openroad-irdropreport']


SIGNOFF_SDC_IS_BASE = [None]  # set in main() once every corner's SDC has been hashed


def allowed(key):
    if any(fnmatch.fnmatch(key, p) for p in NEVER):
        return False
    if key in SDC_COND:
        return bool(SIGNOFF_SDC_IS_BASE[0])
    return any(fnmatch.fnmatch(key, p) for p in PNR_ALLOW)


def sha_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def tree_hash(root, pats=('**/*',), exclude=('__pycache__', '/sim_build', '/results.xml', '.vcd', '.fst', '.pyc')):
    out = {}
    for pat in pats:
        for p in glob.glob(os.path.join(root, pat), recursive=True):
            if os.path.isfile(p) and not any(e in p for e in exclude):
                out[os.path.relpath(p, root)] = sha_file(p)
    return out


def norm(v, roots):
    if isinstance(v, str):
        for r, tag in roots:
            v = v.replace(r, tag)
        return v
    if isinstance(v, list):
        return [norm(x, roots) for x in v]
    if isinstance(v, dict):
        return {k: norm(x, roots) for k, x in v.items()}
    return v


IMG_LL = '/nix/store/f8bhalkl3s4vjwd7g271xz92bra8yrm5-python3-3.13.9-env/lib/python3.13/site-packages/librelane/'
HOST_LL = '/Users/samuelzhang/ttharden/fx_src/librelane/'  # host copy, sha256-identical to the image's scripts


def host_path(p):
    # files inside the LibreLane image are hashed through the verified host copy
    return HOST_LL + p[len(IMG_LL):] if p.startswith(IMG_LL) else p


def tcl_env(path):
    env = {}
    for l in open(path, encoding='utf8', errors='replace'):
        m = re.match(r'^set ::env\((\w+)\) (.*)$', l.rstrip('\n'))
        if m:
            env[m.group(1)] = m.group(2)
    return env


def step_name(d):
    return re.sub(r'^\d+-', '', os.path.basename(d))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ref'); ap.add_argument('cand'); ap.add_argument('--json')
    a = ap.parse_args()
    ref, cand = os.path.abspath(a.ref), os.path.abspath(a.cand)
    mref, mcand = os.path.dirname(os.path.dirname(ref)), os.path.dirname(os.path.dirname(cand))
    rr = [(ref, '<RUN>'), (mref, '<MIRROR>')]
    rc = [(cand, '<RUN>'), (mcand, '<MIRROR>')]
    diffs = []  # (area, key, ref, cand, allowed)

    # 0. did every signoff corner of the candidate read the frozen base.sdc content?
    def last0(run, pat):
        ds = sorted(glob.glob(os.path.join(run, pat)), key=lambda p: int(os.path.basename(p).split('-')[0]))
        return ds[-1] if ds else None
    s0 = last0(cand, '*-openroad-stapostpnr')
    verdicts = []
    if s0:
        for corner in sorted(d for d in os.listdir(s0) if os.path.isdir(os.path.join(s0, d))):
            lp = os.path.join(s0, corner, 'sta.log')
            f0 = re.findall(r"Reading design constraints file at '([^']+)'", open(lp, encoding='utf8', errors='replace').read()) if os.path.exists(lp) else []
            verdicts.append(len(f0) == 1 and os.path.exists(host_path(f0[0])) and sha_file(host_path(f0[0])) == BASE_SDC_SHA)
    SIGNOFF_SDC_IS_BASE[0] = bool(verdicts) and all(verdicts)

    # 1. resolved.json
    R = norm(json.load(open(os.path.join(ref, 'resolved.json'))), rr)
    C = norm(json.load(open(os.path.join(cand, 'resolved.json'))), rc)
    for k in sorted(set(R) | set(C)):
        if R.get(k, '<absent>') != C.get(k, '<absent>'):
            diffs.append(('resolved.json', k, R.get(k, '<absent>'), C.get(k, '<absent>'), allowed(k)))

    # 2. step list
    sr = [step_name(d) for d in sorted(glob.glob(os.path.join(ref, '[0-9]*-*')), key=lambda p: int(os.path.basename(p).split('-')[0]))]
    sc = [step_name(d) for d in sorted(glob.glob(os.path.join(cand, '[0-9]*-*')), key=lambda p: int(os.path.basename(p).split('-')[0]))]
    if sr != sc:
        for tag, x in (('only in reference', [s for s in sr if s not in sc]), ('only in candidate', [s for s in sc if s not in sr])):
            for s in x:
                ok = tag == 'only in candidate' and s in ('openroad-repairdesignpostgrt', 'openroad-resizertimingpostgrt',
                                                          'openroad-globalrouting', 'openroad-detailedplacement')
                diffs.append(('steps', s, tag, '', ok))
        if [s for s in sr if s in sc] != [s for s in sc if s in sr]:
            diffs.append(('steps', 'order', 'common steps in a different order', '', False))

    # 3. signoff STA step
    def last(run, pat):
        ds = sorted(glob.glob(os.path.join(run, pat)), key=lambda p: int(os.path.basename(p).split('-')[0]))
        return ds[-1] if ds else None
    s55r, s55c = last(ref, '*-openroad-stapostpnr'), last(cand, '*-openroad-stapostpnr')
    if not s55r or not s55c:
        print('cannot find the STAPostPNR step'); return 2
    cr = sorted(d for d in os.listdir(s55r) if os.path.isdir(os.path.join(s55r, d)))
    cc = sorted(d for d in os.listdir(s55c) if os.path.isdir(os.path.join(s55c, d)))
    if cr != cc:
        diffs.append(('signoff STA', 'corner dirs', cr, cc, False))
    for corner in sorted(set(cr) & set(cc)):
        er = glob.glob(os.path.join(s55r, corner, '_env*.tcl')); ec = glob.glob(os.path.join(s55c, corner, '_env*.tcl'))
        if len(er) != 1 or len(ec) != 1:
            diffs.append(('signoff STA', f'{corner} env files', len(er), len(ec), False)); continue
        Er = norm(tcl_env(er[0]), rr); Ec = norm(tcl_env(ec[0]), rc)
        for k in sorted(set(Er) | set(Ec)):
            if k in ('STEP_DIR', 'SAVE_SDC', 'SAVE_LIB', 'SAVE_SDF') or k.startswith('SAVE_'):
                continue
            if Er.get(k) != Ec.get(k):
                diffs.append(('signoff STA env', f'{corner}:{k}', Er.get(k), Ec.get(k), allowed(k) and not k.startswith('CURRENT_')))
        lr = open(os.path.join(s55r, corner, 'sta.log'), encoding='utf8', errors='replace').read()
        lc = open(os.path.join(s55c, corner, 'sta.log'), encoding='utf8', errors='replace').read()
        fr = re.findall(r"Reading design constraints file at '([^']+)'", lr)
        fc = re.findall(r"Reading design constraints file at '([^']+)'", lc)
        hr = [sha_file(host_path(p)) for p in fr if os.path.exists(host_path(p))]
        hc = [sha_file(host_path(p)) for p in fc if os.path.exists(host_path(p))]
        if fr != fc or hr != hc or len(hc) != len(fc):
            same_content = len(fc) == 1 and len(hc) == 1 and hc[0] == BASE_SDC_SHA
            diffs.append(('signoff STA', f'{corner} SDC read' + (' (path only: content = frozen base.sdc)' if same_content else ''),
                          list(zip(fr, hr)), list(zip(fc, hc)), same_content))

    # 4. checker / signoff step configs
    def step_dirs(run):
        out = {}
        for d in glob.glob(os.path.join(run, '[0-9]*-*')):
            if any(fnmatch.fnmatch(os.path.basename(d), p) for p in SIGNOFF_STEP_PAT):
                out.setdefault(step_name(d), []).append(d)
        return out
    dr, dc = step_dirs(ref), step_dirs(cand)
    for s in sorted(set(dr) | set(dc)):
        if s not in dr or s not in dc:
            diffs.append(('signoff steps', s, 'present' if s in dr else 'absent', 'present' if s in dc else 'absent', False)); continue
        for i, (a_, b_) in enumerate(zip(sorted(dr[s]), sorted(dc[s]))):
            pa, pb = os.path.join(a_, 'config.json'), os.path.join(b_, 'config.json')
            if not (os.path.exists(pa) and os.path.exists(pb)):
                continue
            A = norm(json.load(open(pa)), rr); B = norm(json.load(open(pb)), rc)
            for k in sorted(set(A) | set(B)):
                if k == 'meta':
                    continue
                if A.get(k, '<absent>') != B.get(k, '<absent>'):
                    diffs.append((f'step {s} config', k, A.get(k, '<absent>'), B.get(k, '<absent>'), allowed(k)))

    # 5. files in the mirrors
    def mir_files(m):
        out = {}
        out['src/klayout_drc'] = tree_hash(os.path.join(m, 'src', 'klayout_drc'))
        out['src/*.v,*.sv'] = tree_hash(os.path.join(m, 'src'), ('*.v', '*.sv'))
        out['info.yaml'] = {'info.yaml': sha_file(os.path.join(m, 'info.yaml'))}
        out['test/'] = tree_hash(os.path.join(m, 'test'))
        try:
            out['tt tools commit'] = {'HEAD': subprocess.run(['git', '-C', os.path.join(m, 'tt'), 'rev-parse', 'HEAD'],
                                                              capture_output=True, text=True).stdout.strip()}
        except Exception as e:
            out['tt tools commit'] = {'HEAD': f'error {e}'}
        return out
    Fr, Fc = mir_files(mref), mir_files(mcand)
    for area in Fr:
        for f in sorted(set(Fr[area]) | set(Fc[area])):
            if Fr[area].get(f) != Fc[area].get(f):
                diffs.append((area, f, Fr[area].get(f, '<absent>'), Fc[area].get(f, '<absent>'), False))
    cfg_diff = list(difflib.unified_diff(open(os.path.join(mref, 'src', 'config.json')).read().splitlines(),
                                         open(os.path.join(mcand, 'src', 'config.json')).read().splitlines(),
                                         'reference src/config.json', 'candidate src/config.json', lineterm='', n=0))

    bad = [d for d in diffs if not d[4]]
    print(f'reference {ref}\ncandidate {cand}')
    print(f'{len(diffs)} differences, {len(bad)} outside the P&R allowlist; every signoff corner read the frozen '
          f'base.sdc content: {SIGNOFF_SDC_IS_BASE[0]}')
    for area, k, x, y, ok in diffs:
        xs, ys = json.dumps(x)[:160], json.dumps(y)[:160]
        print(f'  [{"allowed P&R" if ok else "NOT ALLOWED"}] {area}: {k}\n      ref:  {xs}\n      cand: {ys}')
    print('src/config.json text diff:' + ('' if cfg_diff else ' none'))
    for l in cfg_diff:
        print('   ', l[:200])
    print('PASS' if not bad else 'FAIL')
    if a.json:
        json.dump(dict(ref=ref, cand=cand, diffs=[dict(area=d[0], key=d[1], ref=d[2], cand=d[3], allowed=d[4]) for d in diffs],
                       config_diff=cfg_diff, pass_=not bad), open(a.json, 'w'), indent=1, default=str)
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
