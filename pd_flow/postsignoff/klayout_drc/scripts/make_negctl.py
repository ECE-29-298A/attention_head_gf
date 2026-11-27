#!/usr/bin/env python3
"""Negative-control GDS for the in-flow KLayout DRC: the shipped GDS plus deliberate violations in the top cell,
all at x < 0, outside the die (0..346.64 x 0..160.72 um) and away from each other.
usage: make_negctl.py <in.gds> <out.gds>
  V1-V3 = pd_flow/drc_klayout/scripts/make_negctl.py (same shapes, same places):
  V1 Metal1 34/0: two 1x1 um boxes 0.10 um apart        -> M1.2a   (main check)
  V2 Metal2 36/0: one 0.10 x 2 um box                   -> M2.1    (main check)
  V3 Poly2  30/0: one 0.10 x 2 um box                   -> PL.1_LV (main check)
  V4 (new) an antenna: Poly2 0.5 x 200 um crossing a 1.5 x 0.6 um COMP (22/0) under Nplus (32/0):
     gate 0.5 x 0.6 = 0.30 um2, poly perimeter 401 um x 0.2 um = 80.2 um2, ratio 267 > 200 -> ANT.1 (antenna check)
     (the main check may also flag the bare transistor; whatever it reports, the comparison is in-flow vs precheck)"""
import sys
import klayout.db as db

src, out = sys.argv[1], sys.argv[2]
TOP = "tt_um_attention_head_gf"
ly = db.Layout()
ly.read(src)
top = ly.cell(TOP)
assert top is not None, TOP
L = lambda l, d: ly.layer(l, d)
box = lambda x1, y1, x2, y2: db.DBox(x1, y1, x2, y2)
top.shapes(L(34, 0)).insert(box(-20.0, 10.0, -19.0, 11.0))
top.shapes(L(34, 0)).insert(box(-18.9, 10.0, -17.9, 11.0))   # gap 0.10 um
top.shapes(L(36, 0)).insert(box(-20.0, 20.0, -19.9, 22.0))   # width 0.10 um
top.shapes(L(30, 0)).insert(box(-20.0, 30.0, -19.9, 32.0))   # width 0.10 um
top.shapes(L(30, 0)).insert(box(-40.25, 0.0, -39.75, 200.0))  # long poly
top.shapes(L(22, 0)).insert(box(-40.75, 100.0, -39.25, 100.6))  # COMP across it
top.shapes(L(32, 0)).insert(box(-41.25, 99.5, -38.75, 101.1))   # Nplus over the COMP
ly.write(out)
print("wrote", out)
