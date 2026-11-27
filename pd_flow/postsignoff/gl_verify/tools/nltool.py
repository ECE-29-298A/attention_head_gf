#!/usr/bin/env python3
"""gl_verify netlist helper (read-only on its input).

  nltool.py <netlist.v> flops                 list every sequential instance: type name D Q CLK
  nltool.py <netlist.v> cone <net> [<net>..]  flops (Q nets) and primary inputs in the combinational
                                              fan-in cone of the given nets (stops at flop Q / ports)
  nltool.py <netlist.v> celltypes             cell type histogram (sequential types flagged)
Nets are written as in the netlist without the leading backslash, e.g. core.spi_sck, uio_out[3].
"""
import re
import sys
from collections import defaultdict

OUT_PINS = {"Q", "Z", "ZN"}
SEQ_HINT = ("dff", "lat", "sdff", "icg", "dffr", "dffs")


def norm(net):
    net = net.strip()
    if net.startswith("\\"):
        net = net[1:]
    return net.strip()


def parse(path):
    text = open(path).read()
    insts = []
    for m in re.finditer(r"^\s*(gf180mcu_fd_sc_mcu7t5v0__\w+)\s+(\S+)\s*\((.*?)\);", text, re.S | re.M):
        ctype, name, body = m.group(1), m.group(2), m.group(3)
        pins = {}
        for pm in re.finditer(r"\.(\w+)\(([^()]*)\)", body):
            pins[pm.group(1)] = norm(pm.group(2))
        insts.append((ctype, name, pins))
    assigns = []
    for m in re.finditer(r"^\s*assign\s+(.+?)\s*=\s*(.+?);", text, re.M):
        assigns.append((norm(m.group(1)), norm(m.group(2))))
    return insts, assigns


def is_seq(ctype):
    short = ctype.split("__")[1]
    return short.startswith(SEQ_HINT)


def main():
    path, cmd = sys.argv[1], sys.argv[2]
    insts, assigns = parse(path)
    if cmd == "celltypes":
        h = defaultdict(int)
        for c, _, _ in insts:
            h[c] += 1
        for c, n in sorted(h.items(), key=lambda x: -x[1]):
            print(f"{n:6d} {c}{'  SEQUENTIAL' if is_seq(c) else ''}")
        return
    if cmd == "flops":
        for c, n, p in insts:
            if is_seq(c):
                print(c, n, "D=" + p.get("D", "?"), "Q=" + p.get("Q", "?"), "CLK=" + p.get("CLK", "?"))
        return
    if cmd == "cone":
        driver = {}
        for c, n, p in insts:
            for pin, net in p.items():
                if pin in OUT_PINS:
                    driver[net] = (c, n, p)
        alias = {l: r for l, r in assigns}
        flops, inputs, seen = set(), set(), set()
        todo = list(sys.argv[3:])
        while todo:
            net = todo.pop()
            if net in seen:
                continue
            seen.add(net)
            if net in alias:
                todo.append(alias[net])
                continue
            d = driver.get(net)
            if d is None:
                inputs.add(net)
                continue
            c, n, p = d
            if is_seq(c):
                flops.add(net)
                continue
            for pin, src in p.items():
                if pin not in OUT_PINS and pin not in ("VDD", "VSS", "VNW", "VPW"):
                    todo.append(src)
        print("FLOPS", len(flops))
        for f in sorted(flops):
            print("  F", f)
        print("INPUTS", len(inputs))
        for i in sorted(inputs):
            print("  I", i)
        return
    sys.exit("unknown command")


if __name__ == "__main__":
    main()
