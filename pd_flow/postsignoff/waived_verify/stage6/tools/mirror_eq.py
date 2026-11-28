#!/usr/bin/env python3
"""Verifier stage 6, A.4: is a build mirror equal to a commit?

usage: mirror_eq.py <repo> <commit> <mirror>
For every file of the commit's tree: same bytes in the mirror (git blob hash of the mirror file = tree entry), same
executable bit, no symlink. Then every file in the mirror that the commit does not have, outside the build's own
outputs (.git/ of the clone, runs/, tt/ which is the TT tools checkout, harden.*, MIRROR_SYNC.txt, src/user_config.json and
src/config_merged.json that tt_tool.py writes), is listed and fails the check.
Exit 0 = equal, 1 = not.
"""
import hashlib
import os
import subprocess
import sys

repo, commit, mirror = sys.argv[1:4]
tree = subprocess.run(['git', '-C', repo, 'ls-tree', '-r', '-z', '--full-tree', commit], capture_output=True,
                      check=True).stdout.decode().split('\0')
entries = {}
for e in tree:
    if not e:
        continue
    meta, path = e.split('\t', 1)
    mode, typ, sha = meta.split()
    entries[path] = (mode, typ, sha)
bad = []
for path, (mode, typ, sha) in sorted(entries.items()):
    if typ == 'commit':
        bad.append(f'submodule entry in the commit: {path}')
        continue
    f = os.path.join(mirror, path)
    if os.path.islink(f) or not os.path.isfile(f):
        bad.append(f'missing or not a regular file in the mirror: {path}')
        continue
    data = open(f, 'rb').read()
    h = hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()
    if h != sha:
        bad.append(f'content differs: {path}')
    if (mode == '100755') != bool(os.stat(f).st_mode & 0o100):
        bad.append(f'executable bit differs: {path}')
OWN = ('.git/', 'runs/', 'tt/', 'harden.', 'MIRROR_SYNC.txt', 'src/user_config.json', 'src/config_merged.json')
extra = []
for root, dirs, files in os.walk(mirror):
    rel = os.path.relpath(root, mirror)
    for fn in files + [d for d in dirs if os.path.islink(os.path.join(root, d))]:
        p = fn if rel == '.' else f'{rel}/{fn}'
        if p not in entries and not p.startswith(OWN):
            extra.append(p)
for p in extra:
    bad.append(f'in the mirror, not in the commit: {p}')
head = open(os.path.join(mirror, '.git', 'HEAD')).read().strip() if os.path.exists(os.path.join(mirror, '.git', 'HEAD')) else 'no .git'
print(f'{mirror}: {len(entries)} files of {commit[:8]} compared, {len(extra)} extra files; .git/HEAD of the mirror: {head}')
for b in bad:
    print('  FAIL ' + b)
print('MIRROR_EQ: ' + ('PASS' if not bad else 'FAIL'))
sys.exit(1 if bad else 0)
