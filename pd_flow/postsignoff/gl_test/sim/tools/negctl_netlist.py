#!/usr/bin/env python3
"""Negative-control netlist for the gate-level test: the chip EQY negative control
(pd_flow/final_assembly/eqy_chip/run_chip_equiv.sh, NEGCTL=1) applied to a powered netlist:
swap I0/I1 of the first mux2_1. Usage: negctl_netlist.py <in.pnl.v> <out.v>"""
import re
import sys

src, dst = sys.argv[1], sys.argv[2]
s = open(src).read()
m = re.search(r"gf180mcu_fd_sc_mcu7t5v0__mux2_1 (\S+) \(\.I0\(([^)]*)\),\s*\.I1\(([^)]*)\),", s)
assert m, "no mux2_1"
cell = m.group(0)
swapped = cell.replace(f".I0({m.group(2)})", "\0").replace(f".I1({m.group(3)})", f".I1({m.group(2)})").replace("\0", f".I0({m.group(3)})")
assert swapped != cell
s = s[:m.start()] + swapped + s[m.end():]
open(dst, "w").write(s)
print(f"NEGCTL: swapped I0/I1 of {m.group(1)}: I0 {m.group(2).strip()} <-> I1 {m.group(3).strip()}")
