#!/usr/bin/env python3
"""Make negative-control GDS files for the KLayout DRC audit.
usage: make_negctl.py <candidate.gds> <outdir>
Writes:
  negctl_tiny.gds  a tiny top cell (same top name) with only the deliberate violations
  negctl_chip.gds  the full candidate GDS plus the same violations in the top cell
Violations (all well outside existing geometry, at x<0):
  V1 Metal1 (34/0): two 1x1 um rectangles 0.10 um apart   -> M1.2a (min space 0.23)
  V2 Metal2 (36/0): one 0.10 x 2 um rectangle             -> M2.1  (min width 0.28)
  V3 Poly2  (30/0): one 0.10 x 2 um rectangle             -> PL.1_LV (min width 0.18)  [FEOL]
"""
import sys
import klayout.db as db

src, out = sys.argv[1], sys.argv[2]
TOP = "tt_um_attention_head_gf"

def add(layout, top):
    m1 = layout.layer(34, 0); m2 = layout.layer(36, 0); p2 = layout.layer(30, 0)
    um = lambda b: db.DBox(*b)
    top.shapes(m1).insert(um((-20.0, 10.0, -19.0, 11.0)))
    top.shapes(m1).insert(um((-18.9, 10.0, -17.9, 11.0)))   # gap 0.10 um
    top.shapes(m2).insert(um((-20.0, 20.0, -19.9, 22.0)))   # width 0.10 um
    top.shapes(p2).insert(um((-20.0, 30.0, -19.9, 32.0)))   # width 0.10 um

ly = db.Layout(); ly.dbu = 0.001
t = ly.create_cell(TOP); add(ly, t); ly.write(f"{out}/negctl_tiny.gds")

ly = db.Layout(); ly.read(src)
t = ly.cell(TOP); assert t is not None
add(ly, t); ly.write(f"{out}/negctl_chip.gds")
print("wrote", out)
