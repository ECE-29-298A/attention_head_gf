#!/usr/bin/env python3
"""gl_verify: single-gate mutants of a gate-level netlist (text edit of one instance).

usage: mutate.py <in.v> <out.v> <instance> <op>
ops:
  swapfn   change the cell function, keeping pins: nand2<->nor2, and2<->or2, nand3<->nor3,
           and3<->or3, aoi21<->oai21, aoi22<->oai22, aoi211<->oai211, nand4<->nor4
  xorflip  xor2<->xnor2 / xor3<->xnor3 (output pin Z<->ZN renamed)
  muxswap  mux2: swap I0 and I1
  invbuf   buf_*/clkbuf_* <-> clkinv_1 (output pin Z<->ZN), inv/clkinv -> buf_1
Prints the original and the mutated instance text.
"""
import re
import sys

SWAP = [("nand2", "nor2"), ("and2", "or2"), ("nand3", "nor3"), ("and3", "or3"), ("aoi21", "oai21"),
        ("aoi22", "oai22"), ("aoi211", "oai211"), ("nand4", "nor4"), ("and4", "or4")]


def main():
    src, dst, inst, op = sys.argv[1:5]
    s = open(src).read()
    m = re.search(r"^( gf180mcu_fd_sc_mcu7t5v0__(\w+?)_(\d+) " + re.escape(inst) + r" \((.*?)\);)", s, re.S | re.M)
    assert m, f"instance {inst} not found"
    text, base, drive, body = m.group(1), m.group(2), m.group(3), m.group(4)
    new = None
    if op == "swapfn":
        for a, b in SWAP:
            if base in (a, b):
                nb = b if base == a else a
                new = text.replace(f"__{base}_{drive} {inst} ", f"__{nb}_{'1' if nb.startswith(('or3','and4','or4')) else drive} {inst} ")
                break
    elif op == "xorflip":
        if base in ("xor2", "xor3"):
            new = text.replace(f"__{base}_{drive} ", f"__x{'n'}{base[1:]}_1 ".replace("xn", "xn", 1)).replace(".Z(", ".ZN(")
            new = new.replace(f"__x{'n'}{base[1:]}_1", f"__xnor{base[3:]}_1")
        elif base in ("xnor2", "xnor3"):
            new = text.replace(f"__{base}_{drive} ", f"__xor{base[4:]}_1 ").replace(".ZN(", ".Z(")
    elif op == "muxswap":
        if base == "mux2":
            i0 = re.search(r"\.I0\(([^()]*)\)", text).group(1)
            i1 = re.search(r"\.I1\(([^()]*)\)", text).group(1)
            new = text.replace(f".I0({i0})", "\0").replace(f".I1({i1})", f".I1({i0})").replace("\0", f".I0({i1})")
    elif op == "invbuf":
        if base in ("buf", "clkbuf"):
            new = re.sub(r"__(clk)?buf_\d+ ", "__clkinv_1 ", text, count=1).replace(".Z(", ".ZN(")
        elif base in ("inv", "clkinv"):
            new = re.sub(r"__(clk)?inv_\d+ ", "__buf_1 ", text, count=1).replace(".ZN(", ".Z(")
    assert new and new != text, f"op {op} not applicable to {base}_{drive}"
    s = s[:m.start(1)] + new + s[m.end(1):]
    open(dst, "w").write(s)
    print("ORIG:", " ".join(text.split()))
    print("MUT: ", " ".join(new.split()))


if __name__ == "__main__":
    main()
