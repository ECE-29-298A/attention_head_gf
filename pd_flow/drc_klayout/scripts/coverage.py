#!/usr/bin/env python3
"""Whole-die layer coverage (merged area / layout extent area) for the GF180 density rules.
usage: coverage.py <gds>..."""
import sys, klayout.db as db
L = {"Poly2 30/0 (PL.8 >=14%)": (30, 0), "Metal1 34/0 (M1.4 >30%)": (34, 0), "Metal2 36/0 (M2.4)": (36, 0),
     "Metal3 42/0 (M3.4)": (42, 0), "Metal4 46/0 (M4.4)": (46, 0), "Metal5 81/0 (M5.4)": (81, 0),
     "MetalTop 53/0 (MT.3)": (53, 0)}
for f in sys.argv[1:]:
    ly = db.Layout(); ly.read(f); t = ly.top_cell()
    ext = t.dbbox(); A = ext.area()
    print(f"{f.split('/')[-1]}: extent {ext.width():.2f} x {ext.height():.2f} um = {A:.1f} um2")
    for name, (l, d) in L.items():
        li = ly.find_layer(l, d)
        a = 0.0
        if li is not None:
            r = db.Region(t.begin_shapes_rec(li)); r.merge(); a = r.area() * ly.dbu ** 2
        print(f"  {name:28s} {100 * a / A:6.2f} %")
