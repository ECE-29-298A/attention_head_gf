#!/usr/bin/env python3
"""Whole-tile metal coverage as the gf180mcu density deck computes it (drawn + dummy, merged, / chip extent).
usage: coverage.py <gds> [...]   (run with ~/ttsetup/precheck_venv/bin/python: needs the klayout module)"""
import sys
import klayout.db as db
LAY = [('Metal1', 34), ('Metal2', 36), ('Metal3', 42), ('Metal4', 46), ('Metal5', 81)]
for g in sys.argv[1:]:
    ly = db.Layout(); ly.read(g); top = ly.cell("tt_um_attention_head_gf")
    box = top.dbbox(); chip = box.width() * box.height()
    out = [f'{g.split("/")[-1]}: extent {box.width():.2f} x {box.height():.2f} um = {chip:.1f} um2']
    for name, l in LAY:
        reg = db.Region()
        for dt in (0, 4):
            li = ly.find_layer(l, dt)
            if li is not None:
                reg += db.Region(top.begin_shapes_rec(li))
        reg.merge()
        dummy = ly.find_layer(l, 4)
        da = db.Region(top.begin_shapes_rec(dummy)).merged().area() * ly.dbu ** 2 if dummy is not None else 0.0
        out.append(f'  {name:7s} {100 * reg.area() * ly.dbu ** 2 / chip:6.2f} %  (dummy {100 * da / chip:5.2f} %)')
    print('\n'.join(out))
