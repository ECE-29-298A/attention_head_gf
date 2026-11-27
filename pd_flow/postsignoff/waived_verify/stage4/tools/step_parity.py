#!/usr/bin/env python3
"""Stage 3: every step of a candidate harden against the reference's, P&R steps included (A3 covers signoff steps
only). Per step pair (same position, same name): every config.json key (paths normalised as in A3), and the set of
file names the step wrote (a skipped step writes only config.json, state_in/out.json, runtime.txt).
FAIL on: a different step list; a config key difference not in --expect (comma list); a step that ran in one run
and was skipped in the other, except the steps named in --ran-only-in-cand. Everything else is printed.
usage: step_parity.py <ref_run> <cand_run> --expect K1,K2 [--ran-only-in-cand step-name,...]
"""
import argparse, glob, json, os, re, sys

ENV_PREFIXES = ['/nix/store/f8bhalkl3s4vjwd7g271xz92bra8yrm5-python3-3.13.9-env',
                '/nix/store/8y4m6wgn5kqlbig1qwnwbxijqqp0jwib-python3-3.13.9-env']
SKIPPED_FILES = {'config.json', 'state_in.json', 'state_out.json', 'runtime.txt'}


def norm(v, roots):
    if isinstance(v, str):
        for r, t in roots:
            v = v.replace(r, t)
        return v
    if isinstance(v, list):
        return [norm(x, roots) for x in v]
    if isinstance(v, dict):
        return {k: norm(x, roots) for k, x in v.items()}
    return v


def steps(run):
    return sorted(glob.glob(os.path.join(run, '[0-9]*-*')), key=lambda p: int(os.path.basename(p).split('-')[0]))


def files(d):
    out = set()
    for root, _, fs in os.walk(d):
        for f in fs:
            out.add(os.path.relpath(os.path.join(root, f), d))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ref'); ap.add_argument('cand'); ap.add_argument('--expect', default='')
    ap.add_argument('--ran-only-in-cand', default='')
    a = ap.parse_args()
    ref, cand = os.path.abspath(a.ref), os.path.abspath(a.cand)
    rr = [(ref, '<RUN>'), (os.path.dirname(os.path.dirname(ref)), '<MIRROR>')] + [(p, '<LL_ENV>') for p in ENV_PREFIXES]
    rc = [(cand, '<RUN>'), (os.path.dirname(os.path.dirname(cand)), '<MIRROR>')] + [(p, '<LL_ENV>') for p in ENV_PREFIXES]
    expect = {k for k in a.expect.split(',') if k}
    ran_only = {k for k in a.ran_only_in_cand.split(',') if k}
    sr, sc = steps(ref), steps(cand)
    nr = [os.path.basename(s) for s in sr]; nc = [os.path.basename(s) for s in sc]
    fails = []
    if nr != nc:
        fails.append(f'step lists differ: only in ref {sorted(set(nr) - set(nc))}, only in cand {sorted(set(nc) - set(nr))}')
    keyhits, filediff, ran = {}, [], []
    for a_, b_ in zip(sr, sc):
        n = os.path.basename(b_)
        A = norm(json.load(open(os.path.join(a_, 'config.json'))), rr) if os.path.exists(os.path.join(a_, 'config.json')) else {}
        B = norm(json.load(open(os.path.join(b_, 'config.json'))), rc) if os.path.exists(os.path.join(b_, 'config.json')) else {}
        for k in sorted(set(A) | set(B)):
            if k == 'meta':
                if A.get(k) != B.get(k):
                    fails.append(f'{n}: meta differs')
                continue
            if A.get(k, '<absent>') != B.get(k, '<absent>'):
                keyhits.setdefault(k, []).append(n)
                if k not in expect:
                    fails.append(f'{n}: config key {k} differs (not expected)')
        fa, fb = files(a_), files(b_)
        skip_a, skip_b = fa <= SKIPPED_FILES, fb <= SKIPPED_FILES
        sname = re.sub(r'^\d+-', '', n)
        if skip_a != skip_b:
            ran.append(f'{n}: {"ran" if not skip_a else "skipped"} in ref, {"ran" if not skip_b else "skipped"} in cand')
            if not (skip_a and not skip_b and sname in ran_only):
                fails.append(f'{n}: ran in one run only')
        elif fa != fb:
            filediff.append(f'{n}: files only in ref {sorted(fa - fb)[:6]}, only in cand {sorted(fb - fa)[:6]}')
    print(f'reference {ref}\ncandidate {cand}\nsteps: {len(nr)} vs {len(nc)}, names and order identical: {nr == nc}')
    print('config keys that differ, and the steps whose config.json holds the difference:')
    for k, v in sorted(keyhits.items()):
        print(f'   {k:32s} {"expected" if k in expect else "NOT EXPECTED"}: {len(v)} steps: {", ".join(re.sub(r"-.*", "", x) for x in v)}')
    print('steps that ran in one run only:', ran if ran else 'none')
    print('steps with different file-name sets (both ran):', len(filediff))
    for l in filediff:
        print('   ', l)
    for f in fails:
        print('FAIL', f)
    print('PASS' if not fails else 'FAIL')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
