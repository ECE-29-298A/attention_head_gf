#!/usr/bin/env python3
"""Write the round-3 proposal files and their patch against HEAD (git apply at the repo root).

usage: make_patch_r3.py <candidate> <out_dir>
  candidate  r3d | r3c | r3a | n03: the trial whose built mirror ~/ttharden/wv_<trial> the patch must reproduce.
             All are W1 + W3: PnR SDC with the trial's set_loads, the trial's frozen placement, F3 off
             (DESIGN_REPAIR_MAX_WIRE_LENGTH 0), no post-GRT repair, MAX_SLEW_VIOLATION_CORNERS ["*"].
Writes <out_dir>/{config.json, w1_pnr.sdc, w1_signoff.sdc, <candidate>.patch, MANIFEST.txt}.

Round-3 changes against make_patch.py (round 2), from the verifier's stage-3 required changes:
  9a  the MANUAL_GLOBAL_PLACEMENTS comment says that a netlist instance missing from the dictionary is not an error
      (it keeps its global-placement position and detailed placement legalizes it), that the gate's completeness
      check catches it, and that after a change reaching synthesis or step 32 the set_loads are invalid too;
  9b  the W3 comment states the candidate's max-cap margin (worst pin and value at max_ss, read from the trial's
      cap_margin.py output) and the t36 result (the same buffer violated when only the limit was removed);
  8   every path the comments cite is a file under pd_flow/postsignoff/waived/, given exactly (asserted: exists).
Numbers in the comments are read from files, not typed: the RCX wire cap / set_load range from the trial's max_ss
net report (analysis/<trial>/nets_spef_max_ss_125C_3v00.tsv), the cap margin from
analysis/r3_trials/<trial>/cap_margin.txt (scripts/vtools_r3/cap_margin.py), t36 from
analysis/r3_trials/t36/cap_margin.txt.

Checks (assert), as round 2: the new config.json parses and its keys and values (comments excluded) equal those of
the built trial mirror's src/config.json; MANUAL_GLOBAL_PLACEMENTS equals the placement's
manual_global_placements.json; w1_signoff.sdc is base.sdc byte for byte; w1_pnr.sdc starts with base.sdc and its
set_load lines equal the trial's; the patch passes `git apply --check` at the repo root.
MANIFEST.txt pins: file sha256s, both dictionary hashes (JSON sort_keys and the dbu-canonical form of
check_mgp_handoff.py), the full sha256 of the trial's step-32 DEF and of the generator's three input DEFs, and the
eight layout hashes of the trial (the rehearsals must reproduce them)."""
import sys, os, json, hashlib, difflib, subprocess, re, csv, textwrap
from decimal import Decimal

REPO = '/Users/samuelzhang/Desktop/2B ECE/attention_head_gf'
WV = os.path.join(REPO, 'pd_flow/postsignoff/waived')
WVR = 'pd_flow/postsignoff/waived'
BASE_SHA = '34c8f331c366db51a78ed8a0d2a7bbac3b6c1cfe0277a04c6aca9ba4948e7f78'
TOP = 'tt_um_attention_head_gf'
cand, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
head = subprocess.run(['git', '-C', REPO, 'show', 'HEAD:src/config.json'], capture_output=True, text=True, check=True).stdout
head_rev = subprocess.run(['git', '-C', REPO, 'rev-parse', 'HEAD'], capture_output=True, text=True, check=True).stdout.strip()

MV2 = "2 loads moved next to their drivers (_1583_, _1336_)"
C = {
    'r3d': dict(trial='r3d', placement='placements/fz_r3d', sdc='scripts/sdc/r3a', nets=33,
                moves=MV2 + " and the flop _2091_ moved %.0f um toward its driver _1152_ (an oai21_1, %.0f um from it otherwise)"),
    'r3c': dict(trial='r3c', placement='placements/fz_r3c', sdc='scripts/sdc/r3c', nets=34, moves=MV2),
    'r3a': dict(trial='r3a', placement='placements/fz_r3a', sdc='scripts/sdc/r3a', nets=33, moves=MV2),
    'n03': dict(trial='n03', placement='placements/fz_n03', sdc='scripts/sdc/n01', nets=37, moves=MV2),
}[cand]
if cand == 'r3d':  # the flop move, measured: its position in fz_r3a (no move) and fz_r3d, and _1152_'s
    _pa = json.load(open(os.path.join(WV, 'placements/fz_r3a/placement.json')))['cells']
    _pd = json.load(open(os.path.join(WV, 'placements/fz_r3d/placement.json')))['cells']
    _mv = abs(_pa['_2091_']['x'] - _pd['_2091_']['x']) + abs(_pa['_2091_']['y'] - _pd['_2091_']['y'])
    _d0 = abs(_pa['_2091_']['x'] - _pa['_1152_']['x']) + abs(_pa['_2091_']['y'] - _pa['_1152_']['y'])
    C['moves'] = C['moves'] % (_mv, _d0)
mirror = os.path.expanduser('~/ttharden/wv_' + C['trial'])
run = os.path.join(mirror, 'runs', 'wokwi')
PLAN2, PLAN3 = WVR + '/plan/PLAN_round2.txt', WVR + '/plan/PLAN_round3.txt'
FREEZE, ARGS = WVR + '/scripts/tetris/freeze.py', WVR + '/' + C['placement'] + '/freeze_args.json'
A13 = WVR + '/scripts/vtools_r3/check_mgp_handoff.py'


def rep(txt, old, new):
    assert txt.count(old) == 1, ('not unique', old[:80])
    return txt.replace(old, new)


def q(s):
    return '  "//": ' + json.dumps(s) + ','


def para(text, width=104):
    """a comment paragraph as "//" lines of at most `width` characters of text (paths are never broken)"""
    nb = re.sub(r'(\d) (um2|um|pF|fF|ns|%)', '\\1\u00a0\\2', text).replace('CORNERS *', 'CORNERS\u00a0*')
    return [q(x.replace('\u00a0', ' ')) for x in textwrap.wrap(nb, width, break_long_words=False, break_on_hyphens=False)]


# ---- measured numbers for the comments
trial_pnr = open(os.path.join(mirror, 'src/w1_pnr.sdc'), 'rb').read()
sl = {}
for l in trial_pnr.decode().split('\n'):
    m = re.match(r'set_load\s+([\d.]+)\s+\[get_nets\s+(.+)\]$', l.strip())
    if m:
        sl[m.group(2).strip().strip('{}').replace('\\', '')] = float(m.group(1))
assert len(sl) == C['nets'], len(sl)
rows = {r['net']: r for r in csv.DictReader(open(os.path.join(WV, 'analysis', C['trial'], 'nets_spef_max_ss_125C_3v00.tsv')), delimiter='\t')}
rat = sorted(float(rows[n]['wire_cap']) / v for n, v in sl.items())
ratio = '%.2f to %.2f' % (rat[0], rat[-1])


def cap_worst(path):
    """(pin, cell, cap pF, limit pF) of the max_ss row of a cap_margin.py table"""
    for l in open(path):
        t = l.split()
        if t and t[0] == 'max_ss_125C_3v00':
            return t[3], t[4], float(t[5]), float(t[6])
    raise SystemExit('no max_ss row in ' + path)


cpin, ccell, ccap, clim = cap_worst(os.path.join(WV, 'analysis', 'r3_trials', C['trial'], 'cap_margin.txt'))
tpin, tcell, tcap, tlim = cap_worst(os.path.join(WV, 'analysis', 'r3_trials', 't36', 'cap_margin.txt'))
assert tcap > tlim, 't36 is the violating control'
cnet = {'fanout24/Z': 'net24'}.get(cpin, cpin)

t = head
# line 29-30: the fanout comment named the 300 um F3 limit, which W3 removes
t = rep(t, '''  "//": "16 with a 300 um repair wire length (chip_flow_area/cap_zero F3, user decision D13): zero max-cap",
  "//": "violations at signoff. At 20 the post-GPL split buffers on mux-select nets exceed 0.2 pF. +144.9 um2.",
''', '\n'.join([
    q("16 (chip_flow_area/cap_zero F3, user decision D13; F3 also set a 300 um repair wire length, which W3"),
    q("below turns off): zero max-cap violations at signoff. At 20 the post-GPL split buffers on mux-select"),
    q("nets exceed 0.2 pF. +144.9 um2."), '']))
# line 37-38: F3 itself (W3), with the cap margin (9b)
t = rep(t, '''  "//": "Buffer wires longer than 300 um during repair (cap_zero F3, D13; with MAX_FANOUT_CONSTRAINT 16).",
  "DESIGN_REPAIR_MAX_WIRE_LENGTH": 300,
''', '\n'.join(para(
    "No wire-length repair (0 = off; W3, %s). It was 300 um (cap_zero F3, D13): below the resizer's own "
    "threshold, so every harden printed RSZ-0065. Without it max cap and max slew are 0 at all 9 corners with this "
    "layout, but the max-cap margin is small: %s (%s, %s) carries %.4f of %.1f pF at max_ss (%.1f fF margin). The "
    "same buffer violated (%.4f pF) in trial t36, where only this limit was removed from the previous config. "
    "MAX_CAP_VIOLATION_CORNERS * fails any harden that goes over." % (
        PLAN3, cnet, cpin, ccell, ccap, clim, (clim - ccap) * 1000, tcap)) +
    ['  "DESIGN_REPAIR_MAX_WIRE_LENGTH": 0,', '']))

w1 = [
    q("Max slew: * fails on any of the 9 corners (W1: no max-slew violation at signoff; was waived, D15)."),
    '  "MAX_SLEW_VIOLATION_CORNERS": ["*"],',
    '',
    *para("W1 slow-corner max slew (%s and %s). The P&R estimate of wire cap is about 1/3 of the signoff "
          "(OpenRCX) value, so repair left nets over 3.0 ns at the ss corners (D15). PNR_SDC_FILE = LibreLane's base.sdc "
          "plus set_load on %d nets: the P&R steps see that lumped load on those nets and the repair steps size their "
          "drivers for it. The values were fitted over trial layouts; they are not the final RCX caps (shipped RCX wire "
          "cap / set_load = %s). RCX, CheckAntennas and FillInsertion read the file too (RCX and antenna results "
          "unchanged), and so does IRDropReport: its power and IR drop include the set_loads (+1.1 to +1.7 %% on t37; "
          "power__total comes from STAPostPNR, unchanged). SIGNOFF_SDC_FILE = a byte copy of LibreLane's base.sdc, so "
          "the signoff STA constraints are unchanged." % (PLAN2, PLAN3, C['nets'], ratio)),
    '  "PNR_SDC_FILE": "dir::w1_pnr.sdc",',
    '  "SIGNOFF_SDC_FILE": "dir::w1_signoff.sdc",',
]
mgp = json.load(open(os.path.join(WV, C['placement'], 'manual_global_placements.json')))
mgp_sha = hashlib.sha256(json.dumps(mgp, sort_keys=True).encode()).hexdigest()
w1 += [''] + para(
    "W1 placement, %d instances: every standard cell of the RepairDesignPostGPL netlist at a legal site. It is the "
    "17808ff harden's post-CTS placement, with the cells that step resized or added re-legalized at minimum "
    "displacement; %s. The stock step Odb.ManualGlobalPlacement applies it right after RepairDesignPostGPL (PLACED: "
    "detailed placement, CTS and every later step run as before). A name that is not in the netlist, or a FIXED "
    "cell, fails that step. An instance of the netlist that is missing here is NOT an error: it keeps its "
    "global-placement position and detailed placement legalizes it, so another layout would ship. The gate's "
    "completeness check (%s, P2) is what catches that. After any change that reaches synthesis or step 32, the "
    "set_loads above are invalid as well as this dictionary: re-fit both. Generator: %s with %s." % (
        len(mgp), C['moves'], A13, FREEZE, ARGS)) + ['  "MANUAL_GLOBAL_PLACEMENTS": {']
items = sorted(mgp.items())
for i, (n, v) in enumerate(items):
    w1.append('    ' + json.dumps(n) + ': ' + json.dumps(v, sort_keys=True) + (',' if i < len(items) - 1 else ''))
w1 += ['  },', '']
t = rep(t, '''  "//": "Max slew stays at the default (no corner, warn only): slow-corner slew is waived (D15).",
''', '\n'.join(w1) + '\n')
open(os.path.join(out, 'config.json'), 'w').write(t)

# ---- every cited path exists (required change 8)
cited = sorted(set(re.findall(r'pd_flow/postsignoff/waived/[A-Za-z0-9_./-]*[A-Za-z0-9_]', t)))
for p in cited:
    assert os.path.exists(os.path.join(REPO, p)), 'cited path missing: ' + p

# ---- checks of the config text
new = json.loads(t)
built = json.load(open(os.path.join(mirror, 'src/config.json')))
strip = lambda d: {k: v for k, v in d.items() if k != '//'}
want = strip(built)
assert strip(new) == want, [k for k in set(strip(new)) | set(want) if strip(new).get(k) != want.get(k)]
assert new['MANUAL_GLOBAL_PLACEMENTS'] == mgp
assert new['MAX_SLEW_VIOLATION_CORNERS'] == ['*']
assert new['DESIGN_REPAIR_MAX_WIRE_LENGTH'] == 0

# ---- SDC files: signoff = base.sdc; PnR = base.sdc + new comment block + the trial's set_load lines
base = open(os.path.join(WV, C['sdc'], 'w1_signoff.sdc'), 'rb').read()
assert hashlib.sha256(base).hexdigest() == BASE_SHA
assert open(os.path.join(mirror, 'src/w1_signoff.sdc'), 'rb').read() == base
assert trial_pnr.startswith(base)
loads = [l for l in trial_pnr[len(base):].decode().split('\n') if l.startswith('set_load')]
assert len(loads) == C['nets'], len(loads)
tail = ['',
        '# ---- P&R only (W1, %s and' % PLAN2,
        '# %s). Everything above is LibreLane 3.0.14 scripts/base.sdc byte for byte.' % PLAN3,
        '# Signoff STA reads SIGNOFF_SDC_FILE (w1_signoff.sdc = base.sdc), not this file. set_load on a net replaces its',
        '# estimated wire parasitics in the P&R steps (a lumped C, no wire R), so RepairDesignPostGPL sizes these %d' % C['nets'],
        '# drivers for the given load. Fitted over trial layouts, not the final RCX caps (on the shipped layout RCX wire',
        '# cap / set_load = %s).' % ratio] + loads
pnr = base + ('\n'.join(tail) + '\n').encode()
for p in set(re.findall(r'pd_flow/postsignoff/waived/[A-Za-z0-9_./-]*[A-Za-z0-9_]', pnr.decode())):
    assert os.path.exists(os.path.join(REPO, p)), 'cited path missing: ' + p
open(os.path.join(out, 'w1_pnr.sdc'), 'wb').write(pnr)
open(os.path.join(out, 'w1_signoff.sdc'), 'wb').write(base)
sll = lambda b: [l for l in b[len(base):].decode().split('\n') if l.startswith('set_load')]
assert sll(pnr) == sll(trial_pnr) == loads


# ---- the patch (git format; two new files)
def udiff(a_txt, b_txt, path, new_file=False):
    a = [] if new_file else a_txt.splitlines(True)
    b = b_txt.splitlines(True)
    hdr = ['diff --git a/%s b/%s\n' % (path, path)] + (['new file mode 100644\n'] if new_file else [])
    d = list(difflib.unified_diff(a, b, '/dev/null' if new_file else 'a/' + path, 'b/' + path, n=3))
    assert all(x.endswith('\n') for x in d)
    return ''.join(hdr + d)


patch = udiff(head, t, 'src/config.json') + udiff('', pnr.decode(), 'src/w1_pnr.sdc', True) + \
    udiff('', base.decode(), 'src/w1_signoff.sdc', True)
pp = os.path.abspath(os.path.join(out, os.path.basename(os.path.abspath(out)) + '.patch'))
open(pp, 'w').write(patch)
chk = subprocess.run(['git', '-C', REPO, 'apply', '--check', pp], capture_output=True, text=True)
assert chk.returncode == 0, chk.stderr

# ---- pins
sha = lambda b: hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()
fsha = lambda p: sha(open(p, 'rb').read())
DBU = 2000


def canon_dbu(d):  # check_mgp_handoff.py canon(): "<name> <x_dbu> <y_dbu> <orient>", sorted, joined with "\n"
    lines = []
    for n in sorted(d):
        x, y = (Decimal(str(c)) * DBU for c in d[n]['location'])
        assert x == x.to_integral_value() and y == y.to_integral_value(), ('sub-dbu position', n)
        lines.append(f'{n} {int(x)} {int(y)} {d[n]["orientation"]}')
    return '\n'.join(lines)


mgp_dec = json.load(open(os.path.join(WV, C['placement'], 'manual_global_placements.json')), parse_float=Decimal)
pin_dbu = sha(canon_dbu(mgp_dec))
s32 = [os.path.join(run, d, TOP + '.def') for d in os.listdir(run) if re.match(r'^32-openroad-repairdesignpostgpl$', d)][0]
fa = json.load(open(os.path.join(WV, C['placement'], 'freeze_args.json')))
gen_inputs = [('REF step 35 (positions)', fa['ref_def']), ('REF step 32 (connectivity)', fa['ref32_def']),
              ('candidate step 32 (instance set)', fa['s32_def'])]
f = os.path.join(run, 'final')
lay = [('nl', fsha(os.path.join(f, 'nl', TOP + '.nl.v'))), ('pnl', fsha(os.path.join(f, 'pnl', TOP + '.pnl.v'))),
       ('def', fsha(os.path.join(f, 'def', TOP + '.def'))), ('odb', fsha(os.path.join(f, 'odb', TOP + '.odb'))),
       ('gds_notime', subprocess.run(['python3', os.path.join(REPO, 'pd_flow/postsignoff/flow_gate/scripts/gds_notime_sha.py'),
                                      os.path.join(f, 'gds', TOP + '.gds')], capture_output=True, text=True, check=True).stdout.split()[0])]
for c in ('max', 'nom', 'min'):
    raw = open(os.path.join(f, 'spef', c, f'{TOP}.{c}.spef'), 'rb').read()
    lay.append(('spef_nodate_' + c, sha(b''.join(l for l in raw.splitlines(True) if not l.startswith(b'*DATE')))))
man = ['candidate %s (trial %s, mirror %s)' % (cand, C['trial'], mirror), 'HEAD %s' % head_rev,
       'git apply --check at the repo root: OK (apply with plain `git apply`, never --whitespace=fix)',
       '',
       '[input pins: check 0]',
       'patch                    %s  %s' % (sha(patch), os.path.basename(pp)),
       'src/config.json          %s  (%d lines; HEAD %s)' % (sha(t), t.count('\n'), sha(head)),
       'src/w1_pnr.sdc           %s  (%d set_load lines)' % (sha(pnr), len(loads)),
       'src/w1_signoff.sdc       %s  (= base.sdc)' % sha(base),
       '',
       '[placement dictionary: A3 v3 --allow-mgp-handoff and A13 --pin]',
       'MANUAL_GLOBAL_PLACEMENTS %d instances' % len(mgp),
       '  dbu-canonical sha256   %s  (check_mgp_handoff.py canon)' % pin_dbu,
       '  json sort_keys sha256  %s' % mgp_sha,
       '  placement file         %s %s' % (fsha(os.path.join(WV, C['placement'], 'manual_global_placements.json')),
                                          C['placement'] + '/manual_global_placements.json'),
       '',
       '[step-32 DEF of the trial: A13 / generator input]',
       'step32_def sha256        %s  %s' % (fsha(s32), s32),
       '',
       '[generator provenance: freeze.py inputs (outside the repo; keep these run directories)]'] + \
      ['%-24s %s  %s' % (k, fsha(p), p) for k, p in gen_inputs] + \
      ['freeze_args.json         %s  %s' % (fsha(os.path.join(WV, C['placement'], 'freeze_args.json')), C['placement'] + '/freeze_args.json'),
       '',
       '[layout pins of the trial (scripts/identity.py views; the rehearsals must reproduce them)]'] + \
      ['%-24s %s' % (k, v) for k, v in lay] + \
      ['',
       'comment numbers: RCX wire cap / set_load %s (analysis/%s max_ss net report); cap margin %s %.6f / %.4f pF at '
       'max_ss (analysis/r3_trials/%s/cap_margin.txt); t36 %s %.6f pF (analysis/r3_trials/t36/cap_margin.txt)' % (
           ratio, C['trial'], cpin, ccap, clim, C['trial'], tpin, tcap),
       'cited paths (all exist): ' + ', '.join(cited)]
open(os.path.join(out, 'MANIFEST.txt'), 'w').write('\n'.join(man) + '\n')
print('\n'.join(man))
