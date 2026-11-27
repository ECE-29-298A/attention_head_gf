#!/usr/bin/env python3
"""Write a hash list for a LibreLane run: every file under final/ plus the synthesis
netlist and the detailed-placement DEF. Columns: normalized sha256, raw sha256, path.
Normalization is the one in cip_compare.py (GDS timestamps zeroed, SDF/SPEF DATE
lines and .mag timestamps dropped, absolute path prefixes replaced).

Usage: cip_hashlist.py RUN_DIR OUT.txt
"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cip_compare import file_hashes  # noqa: E402

TOP = 'tt_um_attention_head_gf'


def main():
    run, out = sys.argv[1], sys.argv[2]
    rels = [f'06-yosys-synthesis/{TOP}.nl.v', f'34-openroad-detailedplacement/{TOP}.def',
            f'34-openroad-detailedplacement/{TOP}.odb']
    for dp, dn, fn in os.walk(os.path.join(run, 'final')):
        for f in fn:
            rels.append(os.path.relpath(os.path.join(dp, f), run))
    rels = sorted(set(rels), key=lambda r: (not r.startswith('0') and not r.startswith('3'), r))
    with open(out, 'w') as fh:
        fh.write(f'# run: {os.path.abspath(run)}\n# normalized_sha256 raw_sha256 path\n')
        for r in rels:
            p = os.path.join(run, r)
            if os.path.exists(p):
                raw, norm = file_hashes(p)
                fh.write(f'{norm} {raw} {r}\n')


if __name__ == '__main__':
    main()
