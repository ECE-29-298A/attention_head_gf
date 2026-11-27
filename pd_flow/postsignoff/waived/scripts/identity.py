#!/usr/bin/env python3
"""Layout identity of two hardens (W1-1): the final views that define the layout, hashed the same way for both.

usage: identity.py <run_a> <run_b> [--amd64] [--json out.json]
  nl, pnl, DEF, ODB          sha256 of final/{nl,pnl,def,odb}/<top>.*
  gds_notime                 pd_flow/postsignoff/flow_gate/scripts/gds_notime_sha.py (BGNLIB/BGNSTR timestamps zeroed)
  spef_nodate_{max,nom,min}  sha256 of final/spef/<c>/<top>.<c>.spef with the *DATE line removed
  metrics                    final/metrics.json parsed: every key equal; with --amd64 power__leakage__total is
                             exempt (CI's amd64 image differs in its 8th significant digit, verifier stage 2 W1-1)
Exit 0 iff all equal."""
import sys, os, json, hashlib, re, subprocess, argparse
REPO = '/Users/samuelzhang/Desktop/2B ECE/attention_head_gf'
TOP = 'tt_um_attention_head_gf'
ap = argparse.ArgumentParser(); ap.add_argument('a'); ap.add_argument('b'); ap.add_argument('--amd64', action='store_true')
ap.add_argument('--json'); a = ap.parse_args()


def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def views(run):
    f = os.path.join(run, 'final')
    v = {k: sha(os.path.join(f, k, f'{TOP}.{e}')) for k, e in (('nl', 'nl.v'), ('pnl', 'pnl.v'), ('def', 'def'), ('odb', 'odb'))}
    g = subprocess.run(['python3', os.path.join(REPO, 'pd_flow/postsignoff/flow_gate/scripts/gds_notime_sha.py'),
                        os.path.join(f, 'gds', f'{TOP}.gds')], capture_output=True, text=True, check=True).stdout.split()[0]
    v['gds_notime'] = g
    for c in ('max', 'nom', 'min'):
        # the *DATE line deleted (as grep -v '^\*DATE' does: the verifier's stage-2 identity/hashes.txt method)
        t = open(os.path.join(f, 'spef', c, f'{TOP}.{c}.spef'), 'rb').read()
        v['spef_nodate_' + c] = hashlib.sha256(b''.join(l for l in t.splitlines(True) if not l.startswith(b'*DATE'))).hexdigest()
    return v


A, B = views(a.a), views(a.b)
ma = json.load(open(os.path.join(a.a, 'final', 'metrics.json'))); mb = json.load(open(os.path.join(a.b, 'final', 'metrics.json')))
exempt = {'power__leakage__total'} if a.amd64 else set()
mdiff = {k: [ma.get(k), mb.get(k)] for k in sorted(set(ma) | set(mb)) if ma.get(k) != mb.get(k)}
bad_m = {k: v for k, v in mdiff.items() if k not in exempt}
res = dict(a=a.a, b=a.b, amd64=a.amd64, views={k: dict(a=A[k], b=B[k], equal=A[k] == B[k]) for k in A},
           metrics_keys=len(set(ma) | set(mb)), metrics_differ=mdiff, metrics_differ_not_exempt=bad_m)
res['PASS'] = all(v['equal'] for v in res['views'].values()) and not bad_m
for k, v in res['views'].items():
    print(f"{k:16s} {v['a'][:16]} {v['b'][:16]} {'same' if v['equal'] else 'DIFFERENT'}")
print(f"metrics: {res['metrics_keys']} keys, differ {len(mdiff)} {list(mdiff)[:5]}, not exempt {len(bad_m)}")
print('identity:', 'PASS' if res['PASS'] else 'FAIL')
if a.json:
    json.dump(res, open(a.json, 'w'), indent=1)
sys.exit(0 if res['PASS'] else 1)
