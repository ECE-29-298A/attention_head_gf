#!/usr/bin/env python3
"""Text-level edit of a TT src/config.json (it has duplicate "//" keys, so it is never re-serialized).

usage: edit_config.py <config.json> <edits.json>

edits.json = {"set": {"KEY": value, ...}, "unset": ["KEY", ...]}
- set: if "KEY" appears exactly once above the DO-NOT-CHANGE line, its value is replaced in place;
       otherwise the pair is inserted just before the '"//": "Configuration docs:' line.
- unset: the line holding "KEY" (above the DO-NOT-CHANGE line) is removed.
Keys below the DO-NOT-CHANGE line are never touched (the script refuses).
Prints a unified diff of the change.
"""
import difflib
import json
import re
import sys

cfg_path, edits_path = sys.argv[1], sys.argv[2]
text = open(cfg_path).read()
edits = json.load(open(edits_path))
lines = text.splitlines(keepends=True)
stop = next(i for i, l in enumerate(lines) if 'DO NOT CHANGE ANYTHING BELOW THIS POINT' in l)
anchor = next(i for i, l in enumerate(lines) if l.strip().startswith('"//": "Configuration docs:'))
assert anchor < stop
orig = list(lines)


def key_lines(key):
    pat = re.compile(r'^\s*"' + re.escape(key) + r'"\s*:')
    return [i for i, l in enumerate(lines) if pat.match(l)]


for key in edits.get('unset', []):
    idx = key_lines(key)
    assert len(idx) == 1, (key, idx)
    assert idx[0] < stop, f'{key} is below the DO-NOT-CHANGE line'
    del lines[idx[0]]
    stop -= 1
    anchor = next(i for i, l in enumerate(lines) if l.strip().startswith('"//": "Configuration docs:'))

for key, val in edits.get('set', {}).items():
    idx = key_lines(key)
    new = f'  "{key}": {json.dumps(val)},\n'
    if idx:
        assert len(idx) == 1, (key, idx)
        assert idx[0] < stop, f'{key} is below the DO-NOT-CHANGE line'
        lines[idx[0]] = new
    else:
        lines.insert(anchor, new)
        anchor += 1
        stop += 1

out = ''.join(lines)
# the result must still parse as JSON (duplicate "//" keys are fine for json.loads)
parsed = json.loads(out)
for key, val in edits.get('set', {}).items():
    assert parsed[key] == val, key
for key in edits.get('unset', []):
    assert key not in parsed, key
open(cfg_path, 'w').write(out)
sys.stdout.writelines(difflib.unified_diff(orig, lines, 'a/src/config.json', 'b/src/config.json'))
