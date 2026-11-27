#!/usr/bin/env python3
"""Negative control for A1/A3: build a FAKE candidate harden (small files only) from the reference run in a scratch
dir, with planted changes that each must be caught, plus one allowed P&R change that must only be listed.

Planted (expected verdict):
  N1 resolved.json + every signoff corner env: MAX_TRANSITION_CONSTRAINT 3.0 -> 3.5           NOT ALLOWED (A3)
  N2 resolved.json meta.substituting_steps removes Checker.MaxSlewViolations                    NOT ALLOWED (A3)
  N3 the 72-checker-maxslewviolations step directory is missing                                 NOT ALLOWED (A3)
  N4 max_ss corner: env SIGNOFF_SDC_FILE set and sta.log reads another SDC                      NOT ALLOWED (A1, A3)
  N5 src/klayout_drc/tt_precheck_drc.rb has one extra comment line                              NOT ALLOWED (A3)
  N6 the min_ff_n40C_3v60 corner directory of the signoff STA is missing                        NOT ALLOWED (A1, A3)
  N7 max_ss checks.rpt: every slew row's limit 3.000000 -> 3.500000 and only rows above 3.5 kept,
     count line and metrics edited to match                                                      caught by A1 (limit) and A2
  N8 resolved.json DESIGN_REPAIR_MAX_SLEW_PCT 0 -> 20                                           allowed P&R, listed only
Variant 'sdc_copy' (positive control for the SDC rule), instead of N1-N8: SIGNOFF_SDC_FILE = <mirror>/src/signoff_copy.sdc,
a byte-identical copy of base.sdc, read by every signoff corner, plus PNR_SDC_FILE = <mirror>/src/pnr_tight.sdc
(a tighter P&R-only SDC). Expected: A1 reports NOTEs only (still FAIL on the reference's slew violations),
A3 lists the SDC keys and paths as allowed.
usage: make_negctl_candidate.py <ref_run_dir> <scratch_mirror (~/ttharden/wvv_*)> [sdc_copy]
"""
import glob, json, os, re, shutil, sys

ref, mir = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
assert os.path.basename(mir).startswith('wvv_'), 'scratch mirror must be wvv_*'
refm = os.path.dirname(os.path.dirname(ref))
if os.path.exists(mir):
    shutil.rmtree(mir)
run = os.path.join(mir, 'runs', 'wokwi')
os.makedirs(run)

def cp(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(src, dst)

def sub(path, old, new, count=0):
    s = open(path, encoding='utf8', errors='replace').read()
    assert old in s, (path, old)
    s = s.replace(old, new) if not count else s.replace(old, new, count)
    open(path, 'w', encoding='utf8').write(s)

# mirror files
shutil.copytree(os.path.join(refm, 'src'), os.path.join(mir, 'src'))
cp(os.path.join(refm, 'info.yaml'), os.path.join(mir, 'info.yaml'))
cp(os.path.join(refm, 'MIRROR_SYNC.txt'), os.path.join(mir, 'MIRROR_SYNC.txt'))
shutil.copytree(os.path.join(refm, 'test'), os.path.join(mir, 'test'), ignore=shutil.ignore_patterns('sim_build', '*.vcd', '*.fst', '__pycache__'))
os.symlink(os.path.join(refm, 'tt'), os.path.join(mir, 'tt'))
# run files
for f in ('resolved.json',):
    cp(os.path.join(ref, f), os.path.join(run, f))
shutil.copytree(os.path.join(ref, 'final', 'nl'), os.path.join(run, 'final', 'nl'))
shutil.copytree(os.path.join(ref, 'final', 'spef'), os.path.join(run, 'final', 'spef'))
cp(os.path.join(ref, 'final', 'metrics.json'), os.path.join(run, 'final', 'metrics.json'))
for d in glob.glob(os.path.join(ref, '[0-9]*-*')):
    nd = os.path.join(run, os.path.basename(d))
    os.makedirs(nd)
    for f in ('config.json',):
        if os.path.exists(os.path.join(d, f)):
            cp(os.path.join(d, f), os.path.join(nd, f))
    if d.endswith('-openroad-stapostpnr'):
        for c in os.listdir(d):
            if os.path.isdir(os.path.join(d, c)):
                for f in glob.glob(os.path.join(d, c, '_env*.tcl')) + [os.path.join(d, c, 'sta.log'), os.path.join(d, c, 'checks.rpt')]:
                    cp(f, os.path.join(nd, c, os.path.basename(f)))
s55 = glob.glob(os.path.join(run, '*-openroad-stapostpnr'))[0]
# the reference's step-52 netlist / step-54 SPEFs that sta.log names
for p in [glob.glob(os.path.join(ref, '*-openroad-fillinsertion', '*.nl.v'))[0]] + glob.glob(os.path.join(ref, '*-openroad-rcx', '*', '*.spef')):
    cp(p, os.path.join(run, os.path.relpath(p, ref)))

# rewrite the reference's run/mirror paths in every copied text file, as a real build in this mirror would have them
for root_, _, files in os.walk(run):
    for f in files:
        if f.endswith(('.json', '.tcl', '.log', '.rpt')):
            fp = os.path.join(root_, f)
            t = open(fp, encoding='utf8', errors='replace').read()
            t2 = t.replace(ref, run).replace(refm, mir)
            if t2 != t:
                open(fp, 'w', encoding='utf8').write(t2)
R = json.load(open(os.path.join(run, 'resolved.json')))
if len(sys.argv) > 3 and sys.argv[3] == 'sdc_copy':
    base = '/Users/samuelzhang/ttharden/fx_src/librelane/scripts/base.sdc'
    cpy, tight = os.path.join(mir, 'src', 'signoff_copy.sdc'), os.path.join(mir, 'src', 'pnr_tight.sdc')
    shutil.copy2(base, cpy)
    open(tight, 'w').write(open(base).read() + '\nset_max_transition 2.5 [current_design]\n')
    R['SIGNOFF_SDC_FILE'], R['PNR_SDC_FILE'] = cpy, tight
    json.dump(R, open(os.path.join(run, 'resolved.json'), 'w'), indent=4)
    for e in glob.glob(os.path.join(s55, '*', '_env*.tcl')):
        open(e, 'a').write(f'set ::env(SIGNOFF_SDC_FILE) {cpy}\nset ::env(PNR_SDC_FILE) {tight}\n')
    for lp in glob.glob(os.path.join(s55, '*', 'sta.log')):
        sub(lp, "Reading design constraints file at '/nix/store/f8bhalkl3s4vjwd7g271xz92bra8yrm5-python3-3.13.9-env/lib/python3.13/site-packages/librelane/scripts/base.sdc'",
            f"Reading design constraints file at '{cpy}'")
    print(f'fake candidate (sdc_copy) at {run}')
    sys.exit(0)
# N1
R['MAX_TRANSITION_CONSTRAINT'] = 3.5
for e in glob.glob(os.path.join(s55, '*', '_env*.tcl')):
    sub(e, 'set ::env(MAX_TRANSITION_CONSTRAINT) 3.0', 'set ::env(MAX_TRANSITION_CONSTRAINT) 3.5')
# N2
R['meta']['substituting_steps'] = {'Checker.MaxSlewViolations': None}
# N8
R['DESIGN_REPAIR_MAX_SLEW_PCT'] = 20
json.dump(R, open(os.path.join(run, 'resolved.json'), 'w'), indent=4)
# N3
shutil.rmtree(glob.glob(os.path.join(run, '*-checker-maxslewviolations'))[0])
# N4
ms = os.path.join(s55, 'max_ss_125C_3v00')
e = glob.glob(os.path.join(ms, '_env*.tcl'))[0]
open(e, 'a').write(f'set ::env(SIGNOFF_SDC_FILE) {mir}/src/relaxed.sdc\n')
open(os.path.join(mir, 'src', 'relaxed.sdc'), 'w').write('# planted\n')
sub(os.path.join(ms, 'sta.log'), "Reading design constraints file at '/nix/store/f8bhalkl3s4vjwd7g271xz92bra8yrm5-python3-3.13.9-env/lib/python3.13/site-packages/librelane/scripts/base.sdc'",
    f"Reading design constraints file at '{mir}/src/relaxed.sdc'")
# N5
open(os.path.join(mir, 'src', 'klayout_drc', 'tt_precheck_drc.rb'), 'a').write('# planted\n')
# N6
shutil.rmtree(os.path.join(s55, 'min_ff_n40C_3v60'))
# N7
cr = os.path.join(ms, 'checks.rpt')
lines = open(cr, encoding='utf8').read().split('\n')
out, in_slew, kept = [], False, 0
for l in lines:
    s = l.strip()
    if s == 'max slew':
        in_slew = True
    elif s in ('max capacitance', 'max fanout'):
        in_slew = False
    m = re.match(r'^(\S+)\s+3\.000000\s+([0-9.]+)\s+(-?[0-9.]+) \(VIOLATED\)$', s)
    if in_slew and m:
        v = float(m.group(2))
        if v <= 3.5:
            continue
        l = l.replace('3.000000', '3.500000', 1); kept += 1
    if s.startswith('max slew violation count'):
        l = f'max slew violation count {kept}'
    out.append(l)
open(cr, 'w', encoding='utf8').write('\n'.join(out))
M = json.load(open(os.path.join(run, 'final', 'metrics.json')))
M['design__max_slew_violation__count__corner:max_ss_125C_3v00'] = kept
json.dump(M, open(os.path.join(run, 'final', 'metrics.json'), 'w'), indent=4)
print(f'fake candidate at {run}; max_ss slew rows kept above 3.5: {kept}')
