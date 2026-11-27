#!/usr/bin/env python3
"""Compare two step directories file by file (stage 2 signoff-path probe).
usage: compare_step.py <dir_a> <dir_b> [--norm A=B ...] [--json out.json]
Every file present in either directory is compared after normalising the directory paths themselves (and any extra
--norm pairs) to one tag. Files that are inherently run-specific are listed but not judged: runtime.txt,
*.process_stats.json, COMMANDS, config.json, state_in.json (paths), _env*.tcl, toolbox_tmp/.
SPEF '*DATE' and SDF '(DATE' lines are ignored. state_out.json is compared by its metrics dict (every key).
Prints SAME/DIFF per file and a final count; exit 0 if no judged file differs, 1 otherwise.
"""
import argparse, json, os, re, sys

SKIP = re.compile(r'(runtime\.txt|\.process_stats\.json|COMMANDS|config\.json|state_in\.json|_env[^/]*\.tcl|toolbox_tmp/.*|probe_config\.json|PROBE\.json)$')


def files(d):
    out = set()
    for root, _, fs in os.walk(d):
        for f in fs:
            out.add(os.path.relpath(os.path.join(root, f), d))
    return out


def text(p, norms):
    try:
        s = open(p, encoding='utf8', errors='replace').read()
    except Exception:
        return None
    for a, b in norms:
        s = s.replace(a, b)
    if p.endswith('.spef'):
        s = '\n'.join(l for l in s.split('\n') if not l.startswith('*DATE'))
    if p.endswith('.sdf'):
        s = '\n'.join(l for l in s.split('\n') if not l.strip().startswith('(DATE '))
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('a'); ap.add_argument('b'); ap.add_argument('--norm', action='append', default=[]); ap.add_argument('--json')
    x = ap.parse_args()
    A, B = os.path.abspath(x.a), os.path.abspath(x.b)
    na = [(A, '<STEP>')] + [tuple(n.split('=', 1)) for n in x.norm]
    nb = [(B, '<STEP>')] + [tuple(n.split('=', 1)) for n in x.norm]
    fa, fb = files(A), files(B)
    res = []
    for f in sorted(fa | fb):
        if SKIP.search(f):
            res.append((f, 'not judged')); continue
        if f not in fa or f not in fb:
            res.append((f, 'only in ' + ('a' if f in fa else 'b'))); continue
        if f.endswith('state_out.json'):
            ma = json.load(open(os.path.join(A, f))).get('metrics', {})
            mb = json.load(open(os.path.join(B, f))).get('metrics', {})
            d = sorted(k for k in set(ma) | set(mb) if ma.get(k) != mb.get(k))
            res.append((f, 'SAME (metrics %d keys)' % len(ma) if not d else 'DIFF metrics: ' + '; '.join(f'{k}: {ma.get(k)} -> {mb.get(k)}' for k in d[:40])))
            continue
        ta, tb = text(os.path.join(A, f), na), text(os.path.join(B, f), nb)
        if ta is None or tb is None:
            same = open(os.path.join(A, f), 'rb').read() == open(os.path.join(B, f), 'rb').read()
            res.append((f, 'SAME (bytes)' if same else 'DIFF (bytes)')); continue
        if ta == tb:
            res.append((f, 'SAME')); continue
        la, lb = ta.split('\n'), tb.split('\n')
        nd = sum(1 for i in range(max(len(la), len(lb))) if (la[i] if i < len(la) else None) != (lb[i] if i < len(lb) else None))
        first = next(i for i in range(max(len(la), len(lb))) if (la[i] if i < len(la) else None) != (lb[i] if i < len(lb) else None))
        res.append((f, f'DIFF ({nd} lines; first at line {first + 1}: {(la[first] if first < len(la) else "")[:120]!r} -> {(lb[first] if first < len(lb) else "")[:120]!r})'))
    judged = [r for r in res if r[1] != 'not judged']
    bad = [r for r in judged if not r[1].startswith('SAME')]
    for f, v in res:
        print(f'{f}: {v}')
    print(f'{len(judged)} judged files, {len(bad)} differ')
    if x.json:
        json.dump(dict(a=A, b=B, files=res, differ=len(bad)), open(x.json, 'w'), indent=1)
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
