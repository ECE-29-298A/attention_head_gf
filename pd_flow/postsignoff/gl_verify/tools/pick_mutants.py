#!/usr/bin/env python3
"""gl_verify: pick single-gate mutation sites per block of the shipped netlist (deterministic).

usage: pick_mutants.py <netlist.v> <per_block> <seed>
A block's sites are the combinational cells in the fan-in cone of its flops' D pins (or of its
output ports), with extra filters (below). Prints: block instance celltype op
"""
import importlib.util, os, random, sys
from collections import defaultdict
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("nltool", os.path.join(HERE, "nltool.py"))
nt = importlib.util.module_from_spec(spec); spec.loader.exec_module(nt)

nl, per, seed = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
insts, assigns = nt.parse(nl)
drv = {}; cells = {}
for c, n, p in insts:
    cells[n] = (c, p)
    for k, v in p.items():
        if k in ("Z", "ZN", "Q"): drv[v] = n
alias = {}
for a, b in assigns: alias[nt.norm(a)] = nt.norm(b)
def src(net):
    seen = 0
    while net in alias and net not in drv and seen < 10: net = alias[net]; seen += 1
    return net
flops = {p["Q"]: n for c, n, p in insts if nt.is_seq(c)}
def cone(nets):
    out = set(); todo = [src(x) for x in nets]; seen = set()
    while todo:
        x = todo.pop()
        if x in seen: continue
        seen.add(x)
        n = drv.get(x)
        if n is None or nt.is_seq(cells[n][0]): continue
        out.add(n)
        todo += [src(v) for k, v in cells[n][1].items() if k not in ("Z", "ZN", "Q", "VDD", "VSS", "VNW", "VPW")]
    return out
def leaves(n):  # flop Q nets reaching cell n
    res = set(); todo = [src(v) for k, v in cells[n][1].items() if k not in ("Z", "ZN", "Q", "VDD", "VSS", "VNW", "VPW")]; seen = set()
    while todo:
        x = todo.pop()
        if x in seen: continue
        seen.add(x)
        if x in flops: res.add(x); continue
        m = drv.get(x)
        if m is None: res.add(x); continue
        todo += [src(v) for k, v in cells[m][1].items() if k not in ("Z", "ZN", "Q", "VDD", "VSS", "VNW", "VPW")]
    return res
def dnets(pred):
    return [cells[n][1]["D"] for q, n in flops.items() if pred(q)]
OPS = {"nand2": "swapfn", "nor2": "swapfn", "and2": "swapfn", "or2": "swapfn", "nand3": "swapfn", "nor3": "swapfn",
       "and3": "swapfn", "aoi21": "swapfn", "oai21": "swapfn", "aoi22": "swapfn", "oai22": "swapfn",
       "aoi211": "swapfn", "oai211": "swapfn", "nand4": "swapfn", "nor4": "swapfn",
       "xor2": "xorflip", "xnor2": "xorflip", "xor3": "xorflip", "xnor3": "xorflip", "mux2": "muxswap",
       "inv": "invbuf", "clkinv": "invbuf"}
def base(c): return c.split("__")[1].rsplit("_", 1)[0]
blocks = {}
blocks["spi_target"] = cone(dnets(lambda q: q.startswith(("config_chain", "cs_sync", "sck_sync"))) + ["uo_out[0]"])
blocks["controller"] = cone(dnets(lambda q: q.startswith(("core.state", "core.pos", "core.token", "core.spi_", "core.flash_open", "core.nibble", "core.score_done", "core.out_valid", "core.output_index", "core.mac.sel"))) + ["uio_oe[1]", "uo_out[1]"])
blocks["mac"] = cone(dnets(lambda q: q.startswith(("core.mac.ring", "core.divider_unit.sum_in", "core.mac.qi", "core.mac.ki", "core.mac.subtract"))))
blocks["max_reg"] = cone(dnets(lambda q: q.startswith("core.mac.M[")))
Lq = set(q for q in flops if q.startswith("core.divider_unit.denominator"))
blocks["exp_lut"] = set(n for n in cone(dnets(lambda q: q in Lq)) if not (leaves(n) & Lq))
blocks["divider"] = cone(dnets(lambda q: q.startswith(("core.divider_unit.result", "core.divider_unit.dq", "core.divider_unit.remainder", "core.divider_unit.step", "core.divider_unit.negative", "core.div_done"))))
rng = random.Random(seed)
used = set()
for b, cs in blocks.items():
    cand = sorted(n for n in cs if base(cells[n][0]) in OPS and n not in used)
    # prefer cells unique to this block
    others = set().union(*[v for k, v in blocks.items() if k != b])
    uniq = [n for n in cand if n not in others]
    pool = uniq if len(uniq) >= per else cand
    pick = rng.sample(pool, min(per, len(pool)))
    for n in pick:
        used.add(n)
        print(b, n, cells[n][0].split("__")[1], OPS[base(cells[n][0])], f"cone={len(cs)} uniq={len(uniq)}")
