#!/usr/bin/env python3
"""Write the round-2 proposal files and their patch against HEAD (git apply at the repo root).

usage: make_patch.py <candidate> <out_dir>
  candidate  primary_n03   no F3 (W1 + W3): PnR SDC with 37 set_loads, frozen placement placements/fz_n03,
                           DESIGN_REPAIR_MAX_WIRE_LENGTH 0, no post-GRT repair (trial n03)
             alt_g02       F3 kept (W1 only): t37's W1 configuration with comments corrected, PnR SDC with 27
                           set_loads, frozen placement placements/fz_it1 (trial g02_mgpit1)
Writes <out_dir>/{config.json, w1_pnr.sdc, w1_signoff.sdc, <candidate>.patch, MANIFEST.txt}.

Checks (assert): the new config.json parses, and its keys and values (comments excluded) equal those of the trial
mirror's src/config.json that was built, plus MAX_SLEW_VIOLATION_CORNERS ["*"] (the checker setting, layout-neutral)
for g02, whose trial lacked it; MANUAL_GLOBAL_PLACEMENTS equals the placement's manual_global_placements.json;
w1_signoff.sdc is base.sdc byte for byte (sha256 34c8f331...); w1_pnr.sdc starts with base.sdc and its set_load
lines equal the trial's; the patch applies to HEAD's src/config.json and reproduces the new text."""
import sys, os, json, hashlib, difflib, subprocess, re

REPO = '/Users/samuelzhang/Desktop/2B ECE/attention_head_gf'
WV = os.path.join(REPO, 'pd_flow/postsignoff/waived')
BASE_SHA = '34c8f331c366db51a78ed8a0d2a7bbac3b6c1cfe0277a04c6aca9ba4948e7f78'
cand, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
head = subprocess.run(['git', '-C', REPO, 'show', 'HEAD:src/config.json'], capture_output=True, text=True, check=True).stdout
head_rev = subprocess.run(['git', '-C', REPO, 'rev-parse', 'HEAD'], capture_output=True, text=True, check=True).stdout.strip()

C = {
    'primary_n03': dict(trial='n03', placement='placements/fz_n03', sdc='scripts/sdc/n01', nets=37, f3=False,
                        ratio='0.53 to 1.44', moved='2 loads moved next to their drivers (_1583_, _1336_)'),
    'alt_g02': dict(trial='g02_mgpit1', placement='placements/fz_it1', sdc='scripts/sdc/fz_it1', nets=27, f3=True,
                    ratio='0.82 to 1.17', moved='no other cell was moved'),
}[cand]
mirror = os.path.expanduser('~/ttharden/wv_' + C['trial'])


def rep(txt, old, new):
    assert txt.count(old) == 1, ('not unique', old[:80])
    return txt.replace(old, new)


def q(s):
    return '  "//": ' + json.dumps(s) + ','


t = head
if not C['f3']:
    # line 29-30: the fanout comment named the 300 um F3 limit, which W3 removes
    t = rep(t, '''  "//": "16 with a 300 um repair wire length (chip_flow_area/cap_zero F3, user decision D13): zero max-cap",
  "//": "violations at signoff. At 20 the post-GPL split buffers on mux-select nets exceed 0.2 pF. +144.9 um2.",
''', '\n'.join([
        q("16 (chip_flow_area/cap_zero F3, user decision D13; F3 also set a 300 um repair wire length, which W3"),
        q("below turns off): zero max-cap violations at signoff. At 20 the post-GPL split buffers on mux-select"),
        q("nets exceed 0.2 pF. +144.9 um2."), '']))
    # line 37-38: F3 itself
    t = rep(t, '''  "//": "Buffer wires longer than 300 um during repair (cap_zero F3, D13; with MAX_FANOUT_CONSTRAINT 16).",
  "DESIGN_REPAIR_MAX_WIRE_LENGTH": 300,
''', '\n'.join([
        q("No wire-length repair (0 = off; W3, pd_flow/postsignoff/waived). It was 300 um (cap_zero F3, D13): below"),
        q("the resizer's own threshold, so every harden printed RSZ-0065. Without it max cap and max slew are 0 at"),
        q("all 9 corners (the W1 set_loads and placement below)."),
        '  "DESIGN_REPAIR_MAX_WIRE_LENGTH": 0,', '']))

w1 = [
    q("Max slew: * fails on any of the 9 corners (W1: no max-slew violation at signoff; was waived, D15)."),
    '  "MAX_SLEW_VIOLATION_CORNERS": ["*"],',
    '',
    q("W1 slow-corner max slew (pd_flow/postsignoff/waived/plan/PLAN_round2.txt). The P&R estimate of wire cap is"),
    q("about 1/3 of the signoff (OpenRCX) value, so repair left nets over 3.0 ns at the ss corners (D15)."),
    q("PNR_SDC_FILE = LibreLane's base.sdc plus set_load on %d nets: the P&R steps see that lumped load on those" % C['nets']),
    q("nets and the repair steps size their drivers for it. The values were fitted over trial layouts; they"),
    q("are not the final RCX caps (shipped RCX wire cap / set_load = %s). RCX, CheckAntennas and" % C['ratio']),
    q("FillInsertion read the file too (RCX and antenna results unchanged), and so does IRDropReport: its power"),
    q("and IR drop include the set_loads (+1.1 to +1.7 % on t37; power__total comes from STAPostPNR, unchanged)."),
    q("SIGNOFF_SDC_FILE = a byte copy of LibreLane's base.sdc, so the signoff STA constraints are unchanged."),
    '  "PNR_SDC_FILE": "dir::w1_pnr.sdc",',
    '  "SIGNOFF_SDC_FILE": "dir::w1_signoff.sdc",',
]
if C['f3']:
    tm = json.load(open(os.path.join(mirror, 'src/config.json')))
    w1 += ['',
           q("Post-GRT repair on a global-route estimate calibrated to the signoff RCX at the ss corners (0.85 x fit)."),
           q("Metal4/Metal5 carry today's H/V averages of Metal2..Metal5 at every corner, so the placement estimate"),
           q("(set_wire_rc on these two layers) is exactly as before. Metal5 is never routed (forbidden for TT)."),
           '  "SIGNAL_WIRE_RC_LAYERS": ["Metal4", "Metal5"],',
           '  "CLOCK_WIRE_RC_LAYERS": ["Metal4", "Metal5"],',
           '  "LAYERS_RC": ' + json.dumps(tm['LAYERS_RC']) + ',',
           '  "RUN_POST_GRT_DESIGN_REPAIR": true,',
           '  "GRT_DESIGN_REPAIR_MAX_SLEW_PCT": 0,']
mgp = json.load(open(os.path.join(WV, C['placement'], 'manual_global_placements.json')))
mgp_sha = hashlib.sha256(json.dumps(mgp, sort_keys=True).encode()).hexdigest()
w1 += ['',
       q("W1 placement, %d instances: every standard cell of the RepairDesignPostGPL netlist at a legal site. It is" % len(mgp)),
       q("the 17808ff harden's post-CTS placement, with the cells that step resized or added re-legalized at minimum"),
       q("displacement; %s. The stock step Odb.ManualGlobalPlacement" % C['moved']),
       q("applies it right after RepairDesignPostGPL (PLACED: detailed placement, CTS and every later step run as"),
       q("before); an instance name that does not exist fails that step. It belongs to this netlist: regenerate it"),
       q("(pd_flow/postsignoff/waived/scripts/tetris/freeze.py) after any change that reaches synthesis or placement."),
       '  "MANUAL_GLOBAL_PLACEMENTS": {']
items = sorted(mgp.items())
for i, (n, v) in enumerate(items):
    w1.append('    ' + json.dumps(n) + ': ' + json.dumps(v, sort_keys=True) + (',' if i < len(items) - 1 else ''))
w1 += ['  },', '']
t = rep(t, '''  "//": "Max slew stays at the default (no corner, warn only): slow-corner slew is waived (D15).",
''', '\n'.join(w1) + '\n')
open(os.path.join(out, 'config.json'), 'w').write(t)

# --- checks of the config text
new = json.loads(t)
built = json.load(open(os.path.join(mirror, 'src/config.json')))
strip = lambda d: {k: v for k, v in d.items() if k != '//'}
want = strip(built)
want.setdefault('MAX_SLEW_VIOLATION_CORNERS', ['*'])
assert strip(new) == want, sorted(set(strip(new).items()) ^ set(want.items()) if False else
                                  [k for k in set(strip(new)) | set(want) if strip(new).get(k) != want.get(k)])
assert new['MANUAL_GLOBAL_PLACEMENTS'] == mgp
assert new['MAX_SLEW_VIOLATION_CORNERS'] == ['*']
assert new['DESIGN_REPAIR_MAX_WIRE_LENGTH'] == (300 if C['f3'] else 0)

# --- SDC files: signoff = base.sdc; PnR = base.sdc + new comment block + the trial's set_load lines
base = open(os.path.join(WV, C['sdc'], 'w1_signoff.sdc'), 'rb').read()
assert hashlib.sha256(base).hexdigest() == BASE_SHA
assert open(os.path.join(mirror, 'src/w1_signoff.sdc'), 'rb').read() == base
trial_pnr = open(os.path.join(mirror, 'src/w1_pnr.sdc'), 'rb').read()
assert trial_pnr.startswith(base)
loads = [l for l in trial_pnr[len(base):].decode().split('\n') if l.startswith('set_load')]
assert len(loads) == C['nets'], len(loads)
tail = ['',
        '# ---- P&R only (W1, pd_flow/postsignoff/waived/plan/PLAN_round2.txt). Everything above is LibreLane 3.0.14',
        '# scripts/base.sdc byte for byte. Signoff STA reads SIGNOFF_SDC_FILE (w1_signoff.sdc = base.sdc), not this file.',
        '# set_load on a net replaces its estimated wire parasitics in the P&R steps (a lumped C, no wire R), so',
        '# RepairDesignPostGPL sizes these %d drivers for the given load. Fitted over trial layouts, not the final RCX' % C['nets'],
        '# caps (on the shipped layout RCX wire cap / set_load = %s).' % C['ratio']] + loads
pnr = base + ('\n'.join(tail) + '\n').encode()
open(os.path.join(out, 'w1_pnr.sdc'), 'wb').write(pnr)
open(os.path.join(out, 'w1_signoff.sdc'), 'wb').write(base)
sl = lambda b: [l for l in b[len(base):].decode().split('\n') if l.startswith('set_load')]
assert sl(pnr) == sl(trial_pnr) == loads

# --- the patch (git format; two new files)
def udiff(a_txt, b_txt, path, new_file=False):
    a = [] if new_file else a_txt.splitlines(True)
    b = b_txt.splitlines(True)
    hdr = ['diff --git a/%s b/%s\n' % (path, path)] + (['new file mode 100644\n'] if new_file else [])
    d = list(difflib.unified_diff(a, b, '/dev/null' if new_file else 'a/' + path, 'b/' + path, n=3))
    assert all(x.endswith('\n') for x in d)
    return ''.join(hdr + d)


patch = udiff(head, t, 'src/config.json') + udiff('', pnr.decode(), 'src/w1_pnr.sdc', True) + \
    udiff('', base.decode(), 'src/w1_signoff.sdc', True)
pp = os.path.abspath(os.path.join(out, cand + '.patch'))
open(pp, 'w').write(patch)
chk = subprocess.run(['git', '-C', REPO, 'apply', '--check', pp], capture_output=True, text=True)
assert chk.returncode == 0, chk.stderr

sha = lambda b: hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()
man = ['candidate %s (trial %s, mirror %s)' % (cand, C['trial'], mirror), 'HEAD %s' % head_rev,
       'git apply --check at the repo root: OK',
       'patch %s  %s' % (sha(patch), os.path.basename(pp)),
       'src/config.json %s  (%d lines; HEAD %s)' % (sha(t), t.count('\n'), sha(head)),
       'src/w1_pnr.sdc %s  (%d set_load lines)' % (sha(pnr), len(loads)),
       'src/w1_signoff.sdc %s  (= base.sdc)' % sha(base),
       'MANUAL_GLOBAL_PLACEMENTS %d instances, sha256(json sort_keys) %s; placement file %s %s' % (
           len(mgp), mgp_sha, C['placement'] + '/manual_global_placements.json',
           sha(open(os.path.join(WV, C['placement'], 'manual_global_placements.json'), 'rb').read())),
       'config keys equal to the built trial mirror (comments excluded)%s' % (
           '' if 'MAX_SLEW_VIOLATION_CORNERS' in built else ', plus MAX_SLEW_VIOLATION_CORNERS ["*"] (not in the trial)')]
open(os.path.join(out, 'MANIFEST.txt'), 'w').write('\n'.join(man) + '\n')
print('\n'.join(man))
