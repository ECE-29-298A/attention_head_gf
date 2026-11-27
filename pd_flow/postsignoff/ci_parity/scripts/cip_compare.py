#!/usr/bin/env python3
"""Compare two LibreLane run directories (runs/wokwi) for CI parity.

Usage:
  cip_compare.py RUN_A RUN_B [--json OUT.json] [--label-a A] [--label-b B]

What it compares
  1. Every file under final/ : raw sha256 and a normalized sha256.
     Normalization removes only volatile content:
       *.gds              BGNLIB/BGNSTR timestamp fields zeroed (gdsnorm)
       *.sdf              the (DATE "...") line
       *.spef             the *DATE line
       *.mag              'timestamp N' lines
       text files         absolute path prefixes (project dir, PDK version dir,
                          /nix/store/<hash>-) replaced by placeholders
       metrics.json       compared as parsed JSON (key order / float text ignored)
       metrics.csv        compared as a sorted set of rows (row order ignored)
       commit_id.json     reported, never counted as a design difference
  2. Design-data files in every step directory (odb, def, v, sdc, spef, sdf,
     lib, lef, gds, mag, spice): normalized sha256 per step, to locate the first
     step whose output differs.
  3. resolved.json: per-key diff after path normalization.
  4. Signoff metrics table (area, slack per corner, slew/cap/fanout, DRC/LVS/antenna).
"""
import argparse, hashlib, json, os, re, struct, sys

GDS_EXT = ('.gds', '.gds2', '.gdsii')
DESIGN_EXT = ('.odb', '.def', '.v', '.sdc', '.spef', '.sdf', '.lib', '.lef',
              '.gds', '.mag', '.spice', '.vh')

PATH_RES = [
    (re.compile(r'/nix/store/[0-9a-z]{32}-'), '/nix/store/<H>-'),
    (re.compile(r'[^\s"\'(){}]*?/ciel/gf180mcu/versions/[0-9a-f]{40}'), '<PDKV>'),
    (re.compile(r'/home/runner/work/attention_head_gf/attention_head_gf'), '<PROJ>'),
    (re.compile(r'/Users/samuelzhang/ttharden/[A-Za-z0-9_.\-]+'), '<PROJ>'),
    (re.compile(r'/home/runner/pdk'), '<PDKROOT>'),
    (re.compile(r'/Users/samuelzhang/ttsetup/pdk'), '<PDKROOT>'),
]


def norm_text(s):
    for r, rep in PATH_RES:
        s = r.sub(rep, s)
    return s


def gds_norm_hash(data):
    h = hashlib.sha256()
    i, L = 0, len(data)
    while i + 4 <= L:
        ln, rt, dt = struct.unpack('>HBB', data[i:i + 4])
        if ln < 4:
            break
        rec = data[i:i + ln]
        if rt in (0x01, 0x05):
            rec = rec[:4] + b'\x00' * (ln - 4)
        h.update(rec)
        i += ln
        if rt == 0x04:
            break
    return h.hexdigest()


def file_hashes(path):
    with open(path, 'rb') as f:
        data = f.read()
    raw = hashlib.sha256(data).hexdigest()
    low = path.lower()
    if low.endswith(GDS_EXT):
        return raw, gds_norm_hash(data)
    if low.endswith('.odb') or low.endswith('.png') or low.endswith('.oas'):
        return raw, raw
    try:
        txt = data.decode('utf-8')
    except UnicodeDecodeError:
        return raw, raw
    if low.endswith('.sdf'):
        txt = re.sub(r'^\s*\(DATE "[^"]*"\)\s*$', '', txt, flags=re.M)
    if low.endswith('.spef'):
        txt = re.sub(r'^\*DATE .*$', '', txt, flags=re.M)
    if low.endswith('.mag'):
        txt = re.sub(r'^timestamp \d+$', '', txt, flags=re.M)
    txt = norm_text(txt)
    return raw, hashlib.sha256(txt.encode()).hexdigest()


def walk(root):
    out = {}
    for dp, dn, fn in os.walk(root):
        for f in fn:
            p = os.path.join(dp, f)
            out[os.path.relpath(p, root)] = p
    return out


def cmp_final(a, b):
    fa, fb = walk(os.path.join(a, 'final')), walk(os.path.join(b, 'final'))
    rows = []
    for rel in sorted(set(fa) | set(fb)):
        if rel not in fa or rel not in fb:
            rows.append({'file': rel, 'status': 'only_' + ('a' if rel in fa else 'b')})
            continue
        if rel == 'metrics.json':
            ma, mb = json.load(open(fa[rel])), json.load(open(fb[rel]))
            dk = sorted(k for k in set(ma) | set(mb) if ma.get(k) != mb.get(k))
            rows.append({'file': rel, 'status': 'same' if not dk else 'DIFF',
                         'raw_equal': file_hashes(fa[rel])[0] == file_hashes(fb[rel])[0],
                         'differing_keys': len(dk)})
            continue
        if rel == 'metrics.csv':
            ca = sorted(open(fa[rel]).read().splitlines()[1:])
            cb = sorted(open(fb[rel]).read().splitlines()[1:])
            rows.append({'file': rel, 'status': 'same' if ca == cb else 'DIFF',
                         'raw_equal': file_hashes(fa[rel])[0] == file_hashes(fb[rel])[0],
                         'note': 'compared as a sorted set of rows'})
            continue
        ra, na = file_hashes(fa[rel])
        rb, nb = file_hashes(fb[rel])
        st = 'same' if na == nb else 'DIFF'
        if rel == 'commit_id.json':
            st = 'provenance'
        rows.append({'file': rel, 'status': st, 'raw_equal': ra == rb,
                     'norm_a': na[:16], 'norm_b': nb[:16], 'raw_a': ra[:16], 'raw_b': rb[:16]})
    return rows


def step_dirs(run):
    return sorted(d for d in os.listdir(run)
                  if os.path.isdir(os.path.join(run, d)) and re.match(r'^\d+-', d))


def cmp_steps(a, b):
    sa, sb = step_dirs(a), step_dirs(b)
    rows = []
    for s in sorted(set(sa) | set(sb), key=lambda x: int(x.split('-')[0])):
        if s not in sa or s not in sb:
            rows.append({'step': s, 'status': 'only_' + ('a' if s in sa else 'b')})
            continue
        fa, fb = walk(os.path.join(a, s)), walk(os.path.join(b, s))
        des = sorted(r for r in set(fa) | set(fb) if r.lower().endswith(DESIGN_EXT))
        diffs, n = [], 0
        for rel in des:
            if rel not in fa or rel not in fb:
                diffs.append(rel + ' (missing in ' + ('b' if rel in fa else 'a') + ')')
                continue
            n += 1
            if file_hashes(fa[rel])[1] != file_hashes(fb[rel])[1]:
                diffs.append(rel)
        rows.append({'step': s, 'design_files': n, 'status': 'same' if not diffs else 'DIFF',
                     'differing': diffs})
    return rows


def cmp_resolved(a, b):
    ra = json.load(open(os.path.join(a, 'resolved.json')))
    rb = json.load(open(os.path.join(b, 'resolved.json')))
    out = []
    for k in sorted(set(ra) | set(rb)):
        va = norm_text(json.dumps(ra.get(k), sort_keys=True))
        vb = norm_text(json.dumps(rb.get(k), sort_keys=True))
        if va != vb:
            out.append({'key': k, 'a': va, 'b': vb})
    return out


CORNERS = ['nom_tt_025C_3v30', 'nom_ss_125C_3v00', 'nom_ff_n40C_3v60',
           'min_tt_025C_3v30', 'min_ss_125C_3v00', 'min_ff_n40C_3v60',
           'max_tt_025C_3v30', 'max_ss_125C_3v00', 'max_ff_n40C_3v60']
KEYS = ['design__instance__area__stdcell', 'design__instance__count__stdcell',
        'design__instance__utilization',
        'timing__setup__ws', 'timing__hold__ws',
        'timing__setup_vio__count', 'timing__hold_vio__count',
        'design__max_slew_violation__count', 'design__max_cap_violation__count',
        'design__max_fanout_violation__count',
        'route__drc_errors', 'magic__drc_error__count', 'magic__illegal_overlap__count',
        'design__lvs_error__count', 'antenna__violating__nets', 'antenna__violating__pins',
        'route__antenna_violation__count', 'route__wirelength', 'power__total']


def metrics_table(run):
    m = json.load(open(os.path.join(run, 'final', 'metrics.json')))
    t = {k: m.get(k) for k in KEYS}
    for c in CORNERS:
        for k in ['timing__setup__ws', 'timing__hold__ws', 'design__max_slew_violation__count',
                  'design__max_cap_violation__count', 'design__max_fanout_violation__count',
                  'timing__setup_vio__count', 'timing__hold_vio__count']:
            t[f'{k}__corner:{c}'] = m.get(f'{k}__corner:{c}')
    return t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('a'); ap.add_argument('b')
    ap.add_argument('--json'); ap.add_argument('--label-a', default='A'); ap.add_argument('--label-b', default='B')
    args = ap.parse_args()
    res = {'a': os.path.abspath(args.a), 'b': os.path.abspath(args.b),
           'label_a': args.label_a, 'label_b': args.label_b,
           'final': cmp_final(args.a, args.b), 'steps': cmp_steps(args.a, args.b),
           'resolved_diff': cmp_resolved(args.a, args.b),
           'metrics_a': metrics_table(args.a), 'metrics_b': metrics_table(args.b)}
    fd = [r for r in res['final'] if r['status'] not in ('same', 'provenance')]
    sd = [r for r in res['steps'] if r['status'] != 'same']
    md = {k: (res['metrics_a'][k], res['metrics_b'][k]) for k in res['metrics_a']
          if res['metrics_a'][k] != res['metrics_b'][k]}
    res['summary'] = {'final_files': len(res['final']), 'final_diffs': [r['file'] for r in fd],
                      'steps': len(res['steps']), 'step_diffs': [r['step'] for r in sd],
                      'first_step_diff': sd[0]['step'] if sd else None,
                      'resolved_diff_keys': [d['key'] for d in res['resolved_diff']],
                      'metric_diffs': md}
    print(f"A={args.label_a}  {res['a']}\nB={args.label_b}  {res['b']}")
    print(f"final/ files: {len(res['final'])}, normalized differences: {len(fd)}")
    for r in res['final']:
        if r['status'] != 'same':
            print('  ', r['status'], r['file'], {k: v for k, v in r.items() if k not in ('file', 'status')})
    print(f"steps: {len(res['steps'])}, steps with differing design data: {len(sd)}; first: {res['summary']['first_step_diff']}")
    for r in sd[:10]:
        print('  ', r['step'], r.get('differing', '')[:6])
    print(f"resolved.json keys differing after path normalization: {len(res['resolved_diff'])}")
    for d in res['resolved_diff']:
        print('  ', d['key'], '| A:', d['a'][:150], '| B:', d['b'][:150])
    print(f"metric differences in signoff table: {len(md)}")
    for k, v in md.items():
        print('  ', k, v)
    if args.json:
        with open(args.json, 'w') as f:
            json.dump(res, f, indent=1)


if __name__ == '__main__':
    main()
