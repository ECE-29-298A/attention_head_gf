# Verifier stage 6, A.3, second method: KLayout's own layout comparison (no hashing, no timestamps involved).
# usage: klayout -b -r a3_layout_diff.py -rd a=<gds> -rd b=<gds>
# LayoutDiff compares cells, their names and hierarchy, shapes per layer/datatype, texts, boxes, paths and
# instances (with properties). Prints LAYOUT_DIFF: SAME or DIFFERENT, with counts.
import pya

la, lb = pya.Layout(), pya.Layout()
la.read(a)  # noqa: F821 (a, b come from -rd)
lb.read(b)  # noqa: F821
flags = pya.LayoutDiff.Verbose | pya.LayoutDiff.WithMetaInfo
same = pya.LayoutDiff().compare(la, lb, flags)


def stats(l):
    n = 0
    for ci in range(l.cells()):
        c = l.cell(ci)
        for li in l.layer_indexes():
            n += c.shapes(li).size()
    return l.cells(), len(l.layer_indexes()), n, l.dbu


print(f'a: cells/layers/shapes/dbu = {stats(la)}  {a}')  # noqa: F821
print(f'b: cells/layers/shapes/dbu = {stats(lb)}  {b}')  # noqa: F821
print('LAYOUT_DIFF: ' + ('SAME' if same else 'DIFFERENT'))
