#!/usr/bin/env python3
"""Routed wire length per net (and per layer) from a routed DEF's NETS section.

usage: def_wires.py <def> [out.json]
Length: sum over every routed segment of the Manhattan distance between consecutive points
(an '*' coordinate repeats the previous one); via-only points add nothing. Names are normalised by
removing DEF escape backslashes. Units: microns (DEF UNITS DISTANCE MICRONS).
"""
import json
import re
import sys

path = sys.argv[1]
txt = open(path).read()
units = int(re.search(r'UNITS DISTANCE MICRONS (\d+)', txt).group(1))
nets_sec = txt[txt.index('\nNETS '):txt.index('\nEND NETS')]
res = {}
for blk in nets_sec.split('\n    - ')[1:]:
    name = blk.split()[0].replace('\\', '')
    tot = 0
    per = {}
    vias = 0
    # route statements: split the net block at ROUTED / NEW; each piece is "<layer> [width] (pts) [via] ..."
    body_all = blk.split(';')[0]
    pieces = re.split(r'\b(?:ROUTED|NEW|FIXED|COVER)\b', body_all)[1:]
    for piece in pieces:
        piece = piece.split('+')[0]          # drop "+ SHAPE", "+ USE" and the like
        toks = piece.split()
        if not toks:
            continue
        layer = toks[0]
        pts = re.findall(r'\(\s*([-\d*]+)\s+([-\d*]+)(?:\s+[-\d]+)?\s*\)', piece)
        px = py = None
        seglen = 0
        for x, y in pts:
            x = px if x == '*' else int(x)
            y = py if y == '*' else int(y)
            if px is not None:
                seglen += abs(x - px) + abs(y - py)
            px, py = x, y
        rest = re.sub(r'\([^)]*\)', ' ', piece).split()[1:]
        vias += sum(1 for t in rest if re.match(r'(?i)via', t))
        per[layer] = per.get(layer, 0) + seglen / units
        tot += seglen / units
    res[name] = {'routed_um': round(tot, 3), 'per_layer': {k: round(v, 3) for k, v in per.items()}, 'vias': vias}
if len(sys.argv) > 2:
    json.dump(res, open(sys.argv[2], 'w'), indent=0)
print(f'def_wires: {len(res)} nets, total {sum(v["routed_um"] for v in res.values()):.1f} um')
