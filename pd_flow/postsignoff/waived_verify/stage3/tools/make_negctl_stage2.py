#!/usr/bin/env python3
"""Stage-2 controls for the new A3/A1 rules: build a FAKE candidate (small files only) from a finished harden in a
scratch mirror, with ONE planted change per variant.

Variants (expected verdict of stage2/tools/diff_signoff_config.py against the reference):
  base          the copy itself, nothing planted                                         as the source run
  pnr_sdc_bad   src/w1_pnr.sdc gets `set_false_path -from [all_inputs]` appended          NOT ALLOWED (PNR_SDC_FILE)
  cap_narrow    MAX_CAP_VIOLATION_CORNERS ['*'] -> ['max_*'] (resolved + checker config)  NOT ALLOWED (tighten-only)
  r32           resolved meta = the pinned r32 mapping, MACRO_PLACEMENT_CFG set, step dirs renamed as LibreLane
                does for that mapping (ManualMacroPlacement removed at its place, ManualGlobalPlacement -> it)
                                                                                          NOT ALLOWED by default;
                                                                                          allowed with --allow-r32-handoff
  r32_plus      as r32, plus {Checker.MaxSlewViolations: null} in the mapping and that checker's dir removed
                                                                                          NOT ALLOWED even with the flag
usage: make_negctl_stage2.py <source_run_dir> <scratch_mirror ~/ttharden/wvv_*> <variant>
"""
import glob, json, os, re, shutil, sys

src, mir, variant = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]), sys.argv[3]
assert os.path.basename(mir).startswith('wvv_'), 'scratch mirror must be wvv_*'
assert not os.path.exists(mir), 'scratch mirror must not exist'
srcm = os.path.dirname(os.path.dirname(src))
run = os.path.join(mir, 'runs', 'wokwi')
os.makedirs(run)


def cp(a, b):
    os.makedirs(os.path.dirname(b), exist_ok=True)
    shutil.copy2(a, b)


shutil.copytree(os.path.join(srcm, 'src'), os.path.join(mir, 'src'))
cp(os.path.join(srcm, 'info.yaml'), os.path.join(mir, 'info.yaml'))
shutil.copytree(os.path.join(srcm, 'test'), os.path.join(mir, 'test'),
                ignore=shutil.ignore_patterns('sim_build', '*.vcd', '*.fst', '__pycache__', 'results.xml'))
os.symlink(os.path.join(srcm, 'tt'), os.path.join(mir, 'tt'))
cp(os.path.join(src, 'resolved.json'), os.path.join(run, 'resolved.json'))
for sub in ('nl', 'spef'):
    shutil.copytree(os.path.join(src, 'final', sub), os.path.join(run, 'final', sub))
cp(os.path.join(src, 'final', 'metrics.json'), os.path.join(run, 'final', 'metrics.json'))
for d in glob.glob(os.path.join(src, '[0-9]*-*')):
    nd = os.path.join(run, os.path.basename(d))
    os.makedirs(nd)
    if os.path.exists(os.path.join(d, 'config.json')):
        cp(os.path.join(d, 'config.json'), os.path.join(nd, 'config.json'))
    if d.endswith('-openroad-stapostpnr'):
        for c in os.listdir(d):
            if os.path.isdir(os.path.join(d, c)):
                for f in glob.glob(os.path.join(d, c, '_env*.tcl')) + [os.path.join(d, c, 'sta.log'), os.path.join(d, c, 'checks.rpt')]:
                    cp(f, os.path.join(nd, c, os.path.basename(f)))
for p in [glob.glob(os.path.join(src, '*-openroad-fillinsertion', '*.nl.v'))[0]] + glob.glob(os.path.join(src, '*-openroad-rcx', '*', '*.spef')):
    cp(p, os.path.join(run, os.path.relpath(p, src)))
for root_, _, files in os.walk(run):
    for f in files:
        if f.endswith(('.json', '.tcl', '.log', '.rpt')):
            fp = os.path.join(root_, f)
            t = open(fp, encoding='utf8', errors='replace').read()
            t2 = t.replace(src, run).replace(srcm, mir)
            if t2 != t:
                open(fp, 'w', encoding='utf8').write(t2)

R = json.load(open(os.path.join(run, 'resolved.json')))


def steps():
    return sorted(glob.glob(os.path.join(run, '[0-9]*-*')), key=lambda p: int(os.path.basename(p).split('-')[0]))


def renumber():
    # rename step dirs to consecutive numbers, as LibreLane numbers them, and rewrite run paths in the copied files
    mapping = {}
    for i, d in enumerate(steps(), 1):
        name = re.sub(r'^\d+-', '', os.path.basename(d))
        new = f'{i:02d}-{name}'
        if new != os.path.basename(d):
            mapping[os.path.basename(d)] = new
            os.rename(d, os.path.join(run, new + '.tmp'))
    for d in glob.glob(os.path.join(run, '*.tmp')):
        os.rename(d, d[:-4])
    for root_, _, files in os.walk(run):
        for f in files:
            if f.endswith(('.json', '.tcl', '.log', '.rpt')):
                fp = os.path.join(root_, f)
                t = open(fp, encoding='utf8', errors='replace').read()
                t2 = t
                for i, (o, n) in enumerate(mapping.items()):
                    t2 = t2.replace(f'{run}/{o}/', f'{run}/@@{i}@@/')
                for i, (o, n) in enumerate(mapping.items()):
                    t2 = t2.replace(f'{run}/@@{i}@@/', f'{run}/{n}/')
                if t2 != t:
                    open(fp, 'w', encoding='utf8').write(t2)
    sp = os.path.join(run, 'resolved.json')
    return mapping


if variant == 'base':
    pass
elif variant == 'pnr_sdc_bad':
    p = R['PNR_SDC_FILE']
    open(p, 'a').write('set_false_path -from [all_inputs]\n')
elif variant == 'cap_narrow':
    R['MAX_CAP_VIOLATION_CORNERS'] = ['max_*']
    c = glob.glob(os.path.join(run, '*-checker-maxcapviolations', 'config.json'))[0]
    C = json.load(open(c)); C['MAX_CAP_VIOLATION_CORNERS'] = ['max_*']; json.dump(C, open(c, 'w'), indent=4)
elif variant in ('r32', 'r32_plus'):
    R['meta'] = {'version': 1, 'flow': 'Classic', 'step': None, 'librelane_version': '3.0.14',
                 'substituting_steps': {'Odb.ManualMacroPlacement': None, 'Odb.ManualGlobalPlacement': 'Odb.ManualMacroPlacement'}}
    cfg = os.path.join(mir, 'src', 'macro_placement.cfg')
    open(cfg, 'w').write('_0998_ 266.00 148.96 S\n')
    R['MACRO_PLACEMENT_CFG'] = cfg
    mm = glob.glob(os.path.join(run, '*-odb-manualmacroplacement'))[0]
    shutil.rmtree(mm)
    mg = glob.glob(os.path.join(run, '*-odb-manualglobalplacement'))[0]
    os.rename(mg, mg.replace('odb-manualglobalplacement', 'odb-manualmacroplacement'))
    if variant == 'r32_plus':
        R['meta']['substituting_steps']['Checker.MaxSlewViolations'] = None
        shutil.rmtree(glob.glob(os.path.join(run, '*-checker-maxslewviolations'))[0])
    renumber()
else:
    sys.exit(f'unknown variant {variant}')
json.dump(R, open(os.path.join(run, 'resolved.json'), 'w'), indent=4)
print(f'fake candidate ({variant}) at {run}')
