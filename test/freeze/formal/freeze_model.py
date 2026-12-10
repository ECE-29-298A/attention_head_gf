#!/usr/bin/env python3
"""Netlist helpers for the Tier A freeze proof (operate on Yosys JSON netlists).

Subcommands
  memcheck NETLIST.json
      Fail if a memory with write ports has initial contents.
  ports   GOLD.json CAND.json
      Fail unless the candidate top has the golden's name and exactly its ports.
  expose  IN.json OUT.json META.json
      Add output port `freeze_ffq` carrying the Q bits of every flip-flop of the
      (flattened, single) module, and write META (one entry per Q bit).
  couple  IN.json OUT.json META.json
      Same FF bit order as `expose`, but instead of exporting the bits, insert
      a mux on every FF output: Q_seen = freeze_first ? freeze_init[i] : Q_reg.
      Used for the golden copy, so its frame-0 state can be chosen as a function
      of the candidate's (arbitrary) initial state. See README (proof chain).
  match   GMETA.json CMETA.json MISR.txt PAIRS.json
      Pair golden FF bits with candidate FF bits that had identical value
      sequences in lockstep simulation (from two different shared initial
      states). Pure heuristic: it only affects how fast the proof converges,
      never its soundness.
  miter   PAIRS.json OUT.sv
      Emit the Tier A miter wrapper.

Only plain `$dff` cells on the single clock `clk` are supported (the prep script
runs proc/flatten/memory/async2sync/dffunmap first). Anything else is an error,
which makes Tier A report FAIL (unsupported), never PASS.
"""
import json
import sys


# Whitelist of cell types allowed in a flattened, prepared netlist: plain
# combinational word-level and gate-level cells, the `$dff` cells checked below,
# and flatten's `$scopeinfo` annotations. Anything else (latches, other FF types,
# memories, tri-state buffers, formal cells such as $assume/$anyseq/$initstate,
# $print, blackbox or unknown module instances) is rejected, so Tier A reports
# FAIL (unsupported) instead of proving something about a different model.
COMB_TYPES = {
    "$not", "$pos", "$neg", "$buf", "$and", "$or", "$xor", "$xnor", "$reduce_and", "$reduce_or",
    "$reduce_xor", "$reduce_xnor", "$reduce_bool", "$shl", "$shr", "$sshl", "$sshr", "$shift",
    "$shiftx", "$lt", "$le", "$eq", "$ne", "$eqx", "$nex", "$ge", "$gt", "$add", "$sub", "$mul",
    "$div", "$mod", "$divfloor", "$modfloor", "$pow", "$logic_not", "$logic_and", "$logic_or",
    "$mux", "$pmux", "$bmux", "$demux", "$bwmux", "$bweqx", "$lut", "$sop", "$alu", "$lcu",
    "$macc", "$macc_v2", "$fa", "$concat", "$slice",
    "$_BUF_", "$_NOT_", "$_AND_", "$_NAND_", "$_OR_", "$_NOR_", "$_XOR_", "$_XNOR_",
    "$_ANDNOT_", "$_ORNOT_", "$_MUX_", "$_NMUX_", "$_AOI3_", "$_OAI3_", "$_AOI4_", "$_OAI4_",
    "$scopeinfo",
}


def load(path):
    with open(path) as f:
        return json.load(f)


def single_module(nl):
    mods = {k: v for k, v in nl["modules"].items()
            if not v.get("attributes", {}).get("blackbox")}
    if len(mods) != 1:
        sys.exit(f"freeze_model: expected exactly one flattened module, got {sorted(mods)}")
    return next(iter(mods.items()))


def ff_cells(mod):
    clk = mod["ports"].get("clk", {}).get("bits")
    if not clk or len(clk) != 1:
        sys.exit("freeze_model: top has no 1-bit `clk` port")
    ffs = []
    for name in sorted(mod["cells"]):
        cell = mod["cells"][name]
        t = cell["type"]
        if t == "$dff":
            pol = int(str(cell["parameters"].get("CLK_POLARITY", "1")), 2)
            if pol != 1 or cell["connections"]["CLK"] != clk:
                sys.exit(f"freeze_model: unsupported clocking on FF {name} "
                         "(only posedge of the top-level clk is supported)")
            ffs.append(name)
        elif t not in COMB_TYPES:
            sys.exit(f"freeze_model: unsupported cell {name} ({t}); only posedge-clk $dff "
                     "and combinational cells are supported (no latches, other clocks, "
                     "tri-states, formal cells, $print or blackbox instances)")
    return ffs


def bit_names(mod):
    """Best human-readable name for every net bit (public names preferred)."""
    best = {}
    for nname, net in mod["netnames"].items():
        hidden = net.get("hide_name", 0)
        for i, b in enumerate(net["bits"]):
            if not isinstance(b, int):
                continue
            label = nname if len(net["bits"]) == 1 else f"{nname}[{i}]"
            key = (hidden, nname.count("."), len(nname), label)
            if b not in best or key < best[b][0]:
                best[b] = (key, label, nname, i, hidden)
    return best


def meta_for(mod, ffs):
    names = bit_names(mod)
    meta = []
    for name in ffs:
        for i, b in enumerate(mod["cells"][name]["connections"]["Q"]):
            entry = {"cell": name, "bit": i}
            if b in names:
                _, label, nname, idx, hidden = names[b]
                entry.update(label=label, net=nname, idx=idx, public=not hidden)
            else:
                entry.update(label=f"{name}.Q[{i}]", net=name, idx=i, public=False)
            meta.append(entry)
    return meta


def max_bit(mod):
    m = 1
    for p in mod["ports"].values():
        m = max([m] + [b for b in p["bits"] if isinstance(b, int)])
    for c in mod["cells"].values():
        for bits in c["connections"].values():
            m = max([m] + [b for b in bits if isinstance(b, int)])
    for n in mod["netnames"].values():
        m = max([m] + [b for b in n["bits"] if isinstance(b, int)])
    return m


def cmd_memcheck(path):
    """Reject memories that have write ports and initial contents (after memory -nomap)."""
    bad = []
    for mname, mod in load(path)["modules"].items():
        for cname, cell in mod.get("cells", {}).items():
            if cell["type"] in ("$mem", "$mem_v2"):
                wr = int(str(cell["parameters"].get("WR_PORTS", "0")), 2)
                init = str(cell["parameters"].get("INIT", ""))
                if wr > 0 and any(ch in "01" for ch in init):
                    bad.append(f"{mname}.{cell['parameters'].get('MEMID', cname)}")
    if bad:
        sys.exit("freeze_model: RAM with initial contents (silicon has none): " + ", ".join(bad))


def cmd_ports(gold_path, cand_path):
    """The candidate top must have exactly the golden's ports (name, direction, width)."""
    gname, g = single_module(load(gold_path))
    cname, c = single_module(load(cand_path))
    sig = lambda m: {n: (p["direction"], len(p["bits"])) for n, p in m["ports"].items()}
    gs, cs = sig(g), sig(c)
    bad = []
    if cname != gname:
        bad.append(f"top module is '{cname}', golden '{gname}'")
    for n in sorted(set(gs) | set(cs)):
        if gs.get(n) != cs.get(n):
            bad.append(f"port {n}: golden {gs.get(n)}, candidate {cs.get(n)}")
    if bad:
        sys.exit("freeze_model: interface differs from the golden: " + "; ".join(bad))
    print(f"ports: {len(gs)} ports match the golden interface of {gname}")


def cmd_expose(src, dst, meta_path):
    nl = load(src)
    _, mod = single_module(nl)
    ffs = ff_cells(mod)
    bits = []
    for name in ffs:
        bits += mod["cells"][name]["connections"]["Q"]
    meta = meta_for(mod, ffs)
    nxt = max_bit(mod) + 1
    out = list(range(nxt, nxt + len(bits)))
    mod["cells"]["$freeze_ffq_buf"] = {
        "hide_name": 1, "type": "$pos",
        "parameters": {"A_SIGNED": format(0, "032b"), "A_WIDTH": format(len(bits), "032b"),
                       "Y_WIDTH": format(len(bits), "032b")},
        "attributes": {},
        "port_directions": {"A": "input", "Y": "output"},
        "connections": {"A": bits, "Y": out},
    }
    mod["ports"]["freeze_ffq"] = {"direction": "output", "bits": out}
    mod["netnames"]["freeze_ffq"] = {"hide_name": 0, "bits": out, "attributes": {}}
    json.dump(nl, open(dst, "w"))
    json.dump(meta, open(meta_path, "w"), indent=0)
    print(f"expose: {len(ffs)} FF cells, {len(bits)} FF bits")


def cmd_couple(src, dst, meta_path):
    nl = load(src)
    _, mod = single_module(nl)
    ffs = ff_cells(mod)
    meta = meta_for(mod, ffs)
    nxt = max_bit(mod) + 1
    first = [nxt]
    nxt += 1
    width = sum(len(mod["cells"][n]["connections"]["Q"]) for n in ffs)
    init = list(range(nxt, nxt + width))
    nxt += width
    pos = 0
    for name in ffs:
        cell = mod["cells"][name]
        q = cell["connections"]["Q"]
        raw = list(range(nxt, nxt + len(q)))
        nxt += len(q)
        cell["connections"]["Q"] = raw
        mod["netnames"][f"freeze_raw_{len(mod['netnames'])}"] = {
            "hide_name": 1, "bits": raw, "attributes": {}}
        mod["cells"][f"$freeze_couple_{name}"] = {
            "hide_name": 1, "type": "$mux",
            "parameters": {"WIDTH": format(len(q), "032b")},
            "attributes": {},
            "port_directions": {"A": "input", "B": "input", "S": "input", "Y": "output"},
            "connections": {"A": raw, "B": init[pos:pos + len(q)], "S": first, "Y": q},
        }
        pos += len(q)
    mod["ports"]["freeze_first"] = {"direction": "input", "bits": first}
    mod["ports"]["freeze_init"] = {"direction": "input", "bits": init}
    mod["netnames"]["freeze_first"] = {"hide_name": 0, "bits": first, "attributes": {}}
    mod["netnames"]["freeze_init"] = {"hide_name": 0, "bits": init, "attributes": {}}
    json.dump(nl, open(dst, "w"))
    json.dump(meta, open(meta_path, "w"), indent=0)
    print(f"couple: {len(ffs)} FF cells, {width} FF bits")


def read_misr(path):
    """MISR dump: lines `<tag> <slice> <binary>`; returns tag -> per-bit signature."""
    raw = {}
    for line in open(path):
        parts = line.split()
        if len(parts) != 3:
            continue
        tag, sl, bits = parts[0], int(parts[1]), parts[2]
        raw.setdefault(tag, {})[sl] = bits[::-1]  # index 0 = bit 0
    sigs = {}
    for tag, slices in raw.items():
        width = len(slices[0])
        sig = []
        for i in range(width):
            word = "".join(slices[s][i] for s in sorted(slices))
            sig.append(word)
        sigs[tag] = sig
    return sigs


def cmd_match(gmeta_path, cmeta_path, misr_path, out_path):
    gmeta, cmeta = load(gmeta_path), load(cmeta_path)
    sigs = read_misr(misr_path)
    runs = sorted({t[1:] for t in sigs})  # tags g0/c0, g1/c1 ...
    for r in runs:
        if len(sigs["g" + r]) != len(gmeta) or len(sigs["c" + r]) != len(cmeta):
            sys.exit("freeze_model: MISR width does not match FF metadata")

    def key(side, i):
        return tuple(sigs[side + r][i] for r in runs)

    classes = {}
    for i in range(len(gmeta)):
        classes.setdefault(key("g", i), ([], []))[0].append(i)
    for i in range(len(cmeta)):
        classes.setdefault(key("c", i), ([], []))[1].append(i)
    pairs = {}
    for k, (gs, cs) in classes.items():
        if not gs or not cs:
            continue
        free_g, free_c = list(gs), list(cs)
        # 1) identical label, 2) identical bit index then name order
        by_label = {}
        for g in free_g:
            by_label.setdefault(gmeta[g]["label"], g)
        for c in list(free_c):
            g = by_label.get(cmeta[c]["label"])
            if g is not None and g in free_g:
                pairs[g] = c
                free_g.remove(g)
                free_c.remove(c)
        order = lambda m: (m["idx"], m["net"])
        free_g.sort(key=lambda g: order(gmeta[g]))
        free_c.sort(key=lambda c: order(cmeta[c]))
        for g, c in zip(free_g, free_c):
            pairs[g] = c
    out = {"gold_width": len(gmeta), "cand_width": len(cmeta),
           "pairs": sorted(pairs.items())}
    json.dump(out, open(out_path, "w"))
    unpaired_c = len(cmeta) - len(pairs)
    print(f"match: {len(pairs)} paired FF bits; gold unpaired {len(gmeta) - len(pairs)} "
          f"(init 0), candidate unpaired {unpaired_c} (free init)")
    if unpaired_c:
        names = [cmeta[i]["label"] for i in range(len(cmeta))
                 if i not in set(pairs.values())]
        print("match: candidate FF bits without a golden partner: "
              + ", ".join(names[:24]) + (" ..." if len(names) > 24 else ""))


# Golden internals the contract monitor (contract.v) reads; tier_a.sh exposes
# them as ports of the golden model (alias, flattened golden wire).
ENV_SIGNALS = [("csr", "cs_rise"), ("sckr", "sck_rise"), ("csl", "cs_low"),
               ("idle", "core_idle"), ("cfg", "config_chain"), ("sd", "core.score_done"),
               ("sp", "core.second_pass"), ("tok", "core.token")]


def cmd_miter(pairs_path, out_path, mode="masked"):
    """mode `masked`: the contract (README): constant pins always; the other pins
    from cycle 1 while the host behaviour is supported (monitor `ok`), and
    uio_out[1] (IO0 value, from the unreset core.pos) only once a run has
    started. With lemma A3 this gives equality to the golden from ANY initial
    state. mode `window`: the init-dependent windows (cycle 0, and uio_out[1]
    before the first run), compared with the golden started from psi(b)."""
    assert mode in ("masked", "window")
    p = load(pairs_path)
    gw, cw = p["gold_width"], p["cand_width"]
    lines = [
        "// generated by freeze_model.py miter; do not edit",
        "module freeze_miter (",
        "    input wire       clk,",
        "    input wire [7:0] ui_in,",
        "    input wire [7:0] uio_in,",
        "    input wire       ena,",
        "    input wire       rst_n",
        ");",
        "    wire cyc0, after_reset, ok, started, mok; wire [3:0] cfgn;",
        "    // contract: the core is held in reset (rst_n or ena low) in cycles 0..2",
        "    wire rst_eff = (!after_reset && ena) ? 1'b0 : rst_n;",
        "    wire [7:0] g_uo, g_uio, g_oe, c_uo, c_uio, c_oe;",
        "    wire g_csr, g_sckr, g_csl, g_idle, g_sd, g_sp; wire [8:0] g_cfg; wire [3:0] g_tok;",
        f"    wire [{cw - 1}:0] c_ffq;",
        f"    wire [{gw - 1}:0] g_init;",
        "    freeze_cand cand (.clk(clk), .ui_in(ui_in), .uio_in(uio_in), .ena(ena),",
        "        .rst_n(rst_eff), .uo_out(c_uo), .uio_out(c_uio), .uio_oe(c_oe),",
        "        .freeze_ffq(c_ffq));",
        "    freeze_gold gold (.clk(clk), .ui_in(ui_in), .uio_in(uio_in), .ena(ena),",
        "        .rst_n(rst_eff), .uo_out(g_uo), .uio_out(g_uio), .uio_oe(g_oe),",
        "        .freeze_first(cyc0), .freeze_init(g_init),",
        "        " + ", ".join(f".\\{w} (g_{a})" for a, w in ENV_SIGNALS) + ");",
        "    freeze_contract mon (.clk(clk), .ena(ena), .rst_n(rst_eff), .cs_rise(g_csr),",
        "        .sck_rise(g_sckr), .cs_low(g_csl), .core_idle(g_idle), .cont(g_cfg[8]),",
        "        .score_done(g_sd), .second_pass(g_sp), .token(g_tok), .cyc0(cyc0),",
        "        .after_reset(after_reset), .ok(ok), .started(started), .cfgn(cfgn), .mok(mok));",
    ]
    paired = dict((int(g), int(c)) for g, c in p["pairs"])
    for g in range(gw):
        src = f"c_ffq[{paired[g]}]" if g in paired else "1'b0"
        lines.append(f"    assign g_init[{g}] = {src};")
    lines.append("    always @* begin")
    if mode == "masked":
        lines += [
            "        // pins that are constant in the golden: every cycle",
            "        assert (c_uo[7:2] == g_uo[7:2]);",
            "        assert ({c_uio[7:4], c_uio[2]} == {g_uio[7:4], g_uio[2]});",
            "        assert ({c_oe[7:2], c_oe[0]} == {g_oe[7:2], g_oe[0]});",
            "        if (!cyc0 && ok) begin",
            "            assert (c_uo[1:0] == g_uo[1:0]);        // DRDY, MISO",
            "            assert (c_uio[3] == g_uio[3]);          // flash SCK",
            "            assert (c_uio[0] == g_uio[0]);          // flash CS#",
            "            assert (c_oe[1] == g_oe[1]);            // IO0 output enable",
            "            if (started) assert (c_uio[1] == g_uio[1]); // IO0 output value",
            "        end",
        ]
    else:
        lines += [
            "        // init-dependent windows: the candidate must show the golden's",
            "        // values for the matched power-up state psi(b), i.e. SOME golden behaviour",
            "        if (cyc0) begin",
            "            assert (c_uo[1:0] == g_uo[1:0]);",
            "            assert ({c_uio[3], c_uio[1:0]} == {g_uio[3], g_uio[1:0]});",
            "            assert (c_oe[1] == g_oe[1]);",
            "        end else if (ok && !started) assert (c_uio[1] == g_uio[1]);",
        ]
    lines += ["    end", "endmodule"]
    open(out_path, "w").write("\n".join(lines) + "\n")


def cmd_sigtb(gw, cw, cycles, init, out_path):
    """Lockstep signature testbench: golden and candidate from the same all-0 or
    all-1 initial state (`init`), identical inputs, per-FF-bit 32-bit MISR.
    Stimulus: 60 % without resets (random pins: runs start on random CS# rises
    and read random flash data, so the deep datapath registers get loaded),
    then 40 % reset/ena chaos so the shallow unreset registers see many
    different values."""
    gw, cw, cycles = int(gw), int(cw), int(cycles)
    poly = 0x04C11DB7
    calm = cycles * 6 // 10
    o = ["`timescale 1ns/1ps", "module freeze_sig_tb;",
         "    reg clk = 0; reg [7:0] ui_in = 0, uio_in = 0; reg ena = 1, rst_n = 0;",
         f"    reg [31:0] x = 32'h2545f491 ^ {int(init)};"]
    duts = [(f"g{init}", gw), (f"c{init}", cw)]
    for tag, w in duts:
        o.append(f"    wire [7:0] {tag}_uo, {tag}_uio, {tag}_oe; wire [{w - 1}:0] {tag}_q;")
        o.append(f"    reg [{w - 1}:0] {tag}_s [0:31];")
        o.append(f"    fz_{tag} {tag} (.clk(clk), .ui_in(ui_in), .uio_in(uio_in), .ena(ena), "
                 f".rst_n(rst_n), .uo_out({tag}_uo), .uio_out({tag}_uio), .uio_oe({tag}_oe), "
                 f".freeze_ffq({tag}_q));")
    o += ["    integer i, n;", "    task step; begin x = x ^ (x << 13); x = x ^ (x >> 17); "
          "x = x ^ (x << 5); end endtask",
          "    initial begin"]
    for tag, w in duts:
        o.append(f"        for (i = 0; i < 32; i = i + 1) {tag}_s[i] = 0;")
    o += [f"        for (n = 0; n < {cycles}; n = n + 1) begin",
          "            #1; step;",
          f"            if (n < {calm}) begin",
          "                rst_n = n >= 2; ena = 1'b1;",
          "                ui_in = (n[0] && x[9:8] != 0) ? 8'd1 : x[23:16];",
          "            end else begin",
          "                rst_n = x[4:0] != 0; ena = x[10:5] != 0;",
          "                ui_in = x[11] ? {4'd0, x[15:12]} : x[23:16];",
          "            end",
          "            step; uio_in = x[7:0];",
          "            #3;"]
    for tag, w in duts:
        o.append(f"            begin : m_{tag} reg [{w - 1}:0] fb; fb = {tag}_s[31];")
        for j in range(31, 0, -1):
            tap = " ^ fb" if (poly >> j) & 1 else ""
            o.append(f"                {tag}_s[{j}] = {tag}_s[{j - 1}]{tap};")
        o.append(f"                {tag}_s[0] = fb ^ {tag}_q; end")
    o += ["            #1 clk = 1; #5 clk = 0;", "        end"]
    for tag, w in duts:
        o.append(f"        for (i = 0; i < 32; i = i + 1) $display(\"{tag} %0d %b\", i, {tag}_s[i]);")
    o += ["        $finish;", "    end", "endmodule"]
    open(out_path, "w").write("\n".join(o) + "\n")


if __name__ == "__main__":
    cmds = {"memcheck": cmd_memcheck, "ports": cmd_ports, "expose": cmd_expose, "couple": cmd_couple, "match": cmd_match, "miter": cmd_miter,
            "sigtb": cmd_sigtb, "envsel": lambda: print(" ".join("w:" + w for _, w in ENV_SIGNALS))}
    if len(sys.argv) < 2 or sys.argv[1] not in cmds:
        sys.exit(__doc__)
    cmds[sys.argv[1]](*sys.argv[2:])
