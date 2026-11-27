#!/usr/bin/env python3
"""gl_verify: decide whether an X seen in 4-state gate-level simulation is an artefact.

  xcheck.py gen <netlist.v> <out.vh>
      writes a Verilog snippet (to paste into a tb copy before endmodule) that, at +DUMPT=<ns>,
      prints every flop Q and every input port of user_project as "DUMP <net> <bit>".
  xcheck.py prove <netlist_fv.v> <netlist.v> <dump.log> <workdir> <net> [<net> ...]
      For each <net> (a flop D net or any internal net): fixes every flop Q / input that the dump
      shows as 0/1, leaves every X one free, and asks Yosys SAT whether <net> is constant
      (tries 0 and 1). Reports CONST0 / CONST1 (X is a 4-state artefact: the Boolean function is
      constant over all completions of the X bits) or DEPENDS (a real dependence, with the model).
"""
import os
import re
import subprocess
import sys
import importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("nltool", os.path.join(HERE, "nltool.py"))
nt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nt)
INPUTS = [f"ui_in[{i}]" for i in range(8)] + [f"uio_in[{i}]" for i in range(8)] + ["rst_n", "ena"]


def esc(net):
    return net if re.fullmatch(r"[A-Za-z_]\w*", net) else f"\\{net} "


def flop_qs(netlist):
    insts, _ = nt.parse(netlist)
    return [p["Q"] for c, n, p in insts if nt.is_seq(c)]


def gen(netlist, out):
    qs = flop_qs(netlist)
    lines = ["  real gv_dumpt; integer gv_fd;", "  initial if ($value$plusargs(\"DUMPT=%f\", gv_dumpt)) begin", "    #(gv_dumpt);",
             "    gv_fd = $fopen(\"gv_dump.txt\", \"w\");"]
    for q in qs:
        lines.append(f"    $fdisplay(gv_fd, \"DUMP {q} %b\", user_project.{esc(q)});")
    for i in range(8):
        lines.append(f"    $fdisplay(gv_fd, \"DUMP ui_in[{i}] %b\", ui_in[{i}]);")
        lines.append(f"    $fdisplay(gv_fd, \"DUMP uio_in[{i}] %b\", uio_in[{i}]);")
    lines.append("    $fdisplay(gv_fd, \"DUMP rst_n %b\", rst_n);")
    lines.append("    $fdisplay(gv_fd, \"DUMP ena %b\", ena); $fclose(gv_fd);")
    lines.append("  end")
    open(out, "w").write("\n".join(lines) + "\n")
    print(f"{len(qs)} flops")


def prove(fv, netlist, dump, work, targets):
    os.makedirs(work, exist_ok=True)
    vals = {}
    for line in open(dump):
        m = re.match(r"\s*DUMP (\S+) ([01xz])\s*$", line)
        if m:
            vals[m.group(1)] = m.group(2)
    qs = flop_qs(netlist)
    missing = [q for q in qs if q not in vals]
    assert not missing, f"dump lacks {missing[:5]}"
    ports = {}
    pairs = []
    for i, q in enumerate(qs):
        ports[q] = f"gvq{i}"
        pairs.append((f"gvq{i}", q))
    for i, t in enumerate(targets):
        pairs.append((f"gvt{i}", t))
    # exposed copy
    s = open(fv).read()
    m = re.search(r"module tt_um_attention_head_gf\s*\(", s)
    s = s[:m.end()] + ", ".join(n for n, _ in pairs) + ",\n    " + s[m.end():]
    end = s.index("endmodule", m.end())
    s = s[:end] + "".join(f" output {n};\n assign {n} = {esc(net)};\n" for n, net in pairs) + s[end:]
    xv = os.path.join(work, "x.v")
    open(xv, "w").write(s)
    sets = []
    nfree = 0
    for q in qs:
        v = vals[q]
        if v in "01":
            sets.append(f"-set {ports[q]} {v}")
        else:
            nfree += 1
    for p in INPUTS:
        v = vals.get(p, "x")
        if v in "01":
            name, idx = (p.split("[")[0], p.split("[")[1][:-1]) if "[" in p else (p, None)
            sets.append(f"-set {name}{'' if idx is None else '[' + idx + ']'} {v}")
        else:
            nfree += 1
    results = []
    for i, t in enumerate(targets):
        outcome = {}
        for c in "01":
            ys = os.path.join(work, f"t{i}_{c}.ys")
            log = os.path.join(work, f"t{i}_{c}.log")
            open(ys, "w").write(
                f"read_verilog -sv {xv}\nhierarchy -check -top tt_um_attention_head_gf\n"
                f"proc; flatten; opt_clean; expose -evert-dff; opt_clean\n"
                f"sat {' '.join(sets)} -prove gvt{i} {c} -show-ports\n")
            subprocess.run(["yosys", "-q", "-l", log, ys], capture_output=True, text=True)
            txt = open(log).read()
            outcome[c] = "SUCCESS" in txt
            if "ERROR" in txt:
                outcome[c] = None
        if outcome["0"]:
            r = "CONST0"
        elif outcome["1"]:
            r = "CONST1"
        elif outcome["0"] is None or outcome["1"] is None:
            r = "ERROR"
        else:
            r = "DEPENDS"
        results.append((t, r))
        print(f"{t}: {r}  (free X bits: {nfree}, fixed: {len(sets)}; logs {work}/t{i}_*.log)")
    return results


if __name__ == "__main__":
    if sys.argv[1] == "gen":
        gen(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == "prove":
        prove(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6:])
    else:
        sys.exit(__doc__)
