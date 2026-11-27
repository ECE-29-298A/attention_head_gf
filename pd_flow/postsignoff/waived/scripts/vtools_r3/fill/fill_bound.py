#!/usr/bin/env python3
"""Upper bound on whole-tile metal coverage reachable by ANY dummy fill that obeys DM.3 of TT's deck
(dummy metal >= 2 um from circuit metal of the same layer; DM.4-DM.7 are commented out in TT's deck):
    bound = area(drawn  OR  (tile_extent - drawn.sized(2 um))) / area(tile_extent)
A real fill is smaller: it must also leave DM.2b space between dummy shapes and cannot use slivers; the PDK filler
(2 um squares) is a lower reference. Optionally also removes a keep-out ring of R um at the tile edge
(the PDK filler's 'scribe line' ring is 26 um).
usage: fill_bound.py <gds> [ring_um ...]   (run with ~/ttsetup/precheck_venv/bin/python)"""
import sys
import klayout.db as db
g = sys.argv[1]; rings = [float(x) for x in sys.argv[2:]] or [0.0]
ly = db.Layout(); ly.read(g); top = ly.cell('tt_um_attention_head_gf'); dbu = ly.dbu
box = top.bbox(); frame = db.Region(box); chip = frame.area() * dbu ** 2
print(f'{g.split("/")[-1]}: tile {box.width()*dbu:.2f} x {box.height()*dbu:.2f} um = {chip:.1f} um2')
for name, l in (('Metal1', 34), ('Metal2', 36), ('Metal3', 42), ('Metal4', 46)):
    drawn = db.Region(top.begin_shapes_rec(ly.find_layer(l, 0))).merged()
    keep = drawn.sized(int(round(2.0 / dbu)), int(round(2.0 / dbu)), 2)   # mode 2: octagon-ish (close to euclidian)
    out = [f'  {name}: drawn {100*drawn.area()*dbu**2/chip:6.2f} %']
    for r in rings:
        f = frame - keep
        if r > 0:
            f = f & frame.sized(-int(round(r / dbu)))
        out.append(f'bound(ring {r:g} um) {100*(drawn + f).merged().area()*dbu**2/chip:6.2f} %')
    print('   '.join(out))
