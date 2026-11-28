#!/usr/bin/env python3
"""Verifier stage 6, A.2: does anything that remains at <new> name a path that <old> -> <new> deleted?

usage: a2_refs.py <repo> <old> <new> [<extra dir to scan, e.g. the TT tools checkout> ...]
Every text file of <new> (and of each extra dir) is cut into path-like tokens. A token is a hit when, as written,
with leading ./ and ../ removed, or resolved against the file's own directory, it names a deleted file or a directory
that no longer exists, or when its last component is the basename of a deleted file that no remaining file has.
Prints every hit with file:line and the line, for a decision by hand. Exit 0 always; the count is in the last line.
"""
import os
import re
import subprocess
import sys

repo, old, new, *extra = sys.argv[1:]


def git(*a):
    return subprocess.run(['git', '-C', repo, *a], capture_output=True, check=True).stdout


deleted = set(git('diff', '--name-only', '--no-renames', '--diff-filter=D', old, new).decode().splitlines())
remaining = git('ls-tree', '-r', '--name-only', '--full-tree', new).decode().splitlines()


def ancestors(p):
    parts = p.split('/')
    return {'/'.join(parts[:i]) for i in range(1, len(parts))}


live_dirs = set().union(*(ancestors(p) for p in remaining))
gone_dirs = set().union(*(ancestors(p) for p in deleted)) - live_dirs
live_base = {os.path.basename(p) for p in remaining}
gone_base = {os.path.basename(p) for p in deleted} - live_base
gone_tops = sorted(d for d in gone_dirs if '/' not in d)
print(f'{old[:8]} -> {new[:8]}: {len(deleted)} deleted files, {len(gone_dirs)} directories gone '
      f'(top level: {" ".join(gone_tops)}), {len(gone_base)} basenames gone; scanning {len(remaining)} remaining files'
      + (f' and {len(extra)} extra dirs' if extra else ''))
TOK = re.compile(r'[A-Za-z0-9_.@+~-]+(?:/[A-Za-z0-9_.@+~-]+)*/?')
GENERIC = {'Makefile', 'README.md', 'SKILL.md', 'LICENSE', '__init__.py', 'config.json', 'run.py', 'info.md',
           'requirements.txt', 'results.json', 'SUMMARY', 'NOTES.md', 'REPORT.md'}


def scan(label, path, text):
    hits = []
    d = os.path.dirname(label)
    for n, line in enumerate(text.splitlines(), 1):
        for m in TOK.finditer(line):
            t = m.group().rstrip('/.')
            if not t:
                continue
            s = t
            while s.startswith(('./', '../')):
                s = s[s.index('/') + 1:]
            r = os.path.normpath(os.path.join(d, t)) if d else os.path.normpath(t)
            why = None
            for cand in (t, s, r):
                if cand in deleted:
                    why = f'deleted file {cand}'
                elif cand in gone_dirs:
                    why = f'gone directory {cand}'
                if why:
                    break
            if not why:
                b = os.path.basename(t)
                if b in gone_base and b not in GENERIC and ('.' in b or len(b) >= 6):
                    why = f'basename of a deleted file ({b})'
            if why:
                hits.append(f'{label}:{n}: [{why}] {line.strip()[:150]}')
    return hits


all_hits = []
for p in remaining:
    data = git('show', f'{new}:{p}')
    if b'\0' in data[:8000]:
        continue
    all_hits += scan(p, p, data.decode('utf-8', 'replace'))
for e in extra:
    for root, dirs, files in os.walk(e):
        dirs[:] = [x for x in dirs if x not in ('.git', '__pycache__')]
        for fn in files:
            f = os.path.join(root, fn)
            try:
                data = open(f, 'rb').read()
            except OSError:
                continue
            if b'\0' in data[:8000] or len(data) > 5_000_000:
                continue
            all_hits += scan(os.path.relpath(f, e), f, data.decode('utf-8', 'replace'))
for h in all_hits:
    print('HIT ' + h)
print(f'A2_REFS: {len(all_hits)} hits')
