#!/usr/bin/env python3
"""Netlist helpers for the Tier A freeze proof.

They operate on Yosys JSON netlists.

Subcommands
  memcheck NETLIST.json
      Fail if a memory with write ports has initial contents.
  ports   GOLD.json CAND.json
      Fail unless the candidate top has the golden's name and exactly its
      ports.
  expose  IN.json OUT.json META.json
      Add output port `freeze_ffq` carrying the Q bits of every flip-flop
      of the (flattened, single) module, and write META (one entry per Q
      bit).
  couple  IN.json OUT.json META.json
      Same FF bit order as `expose`, but instead of exporting the bits,
      insert a mux on every FF output:
      Q_seen = freeze_first ? freeze_init[i] : Q_reg.
      Used for the golden copy, so its frame-0 state can be chosen as a
      function of the candidate's (arbitrary) initial state. See README
      (proof chain).
  match   GMETA.json CMETA.json MISR.txt PAIRS.json
      Pair golden FF bits with candidate FF bits that had identical value
      sequences in lockstep simulation (from two different shared initial
      states). Pure heuristic: it only affects how fast the proof
      converges, never its soundness.
  miter   PAIRS.json OUT.sv
      Emit the Tier A miter wrapper.

Only plain `$dff` cells on the single clock `clk` are supported (the prep
script runs proc/flatten/memory/async2sync/dffunmap first). Anything else
is an error, which makes Tier A report FAIL (unsupported), never PASS.
"""
import json
import sys


# Whitelist of cell types allowed in a flattened, prepared netlist: plain
# combinational word-level and gate-level cells, the `$dff` cells checked
# below, and flatten's `$scopeinfo` annotations. Anything else (latches,
# other FF types, memories, tri-state buffers, formal cells such as
# $assume/$anyseq/$initstate, $print, blackbox or unknown module
# instances) is rejected, so Tier A reports FAIL (unsupported) instead of
# proving something about a different model.
COMBINATIONAL_TYPES = {
    "$not", "$pos", "$neg", "$buf", "$and", "$or", "$xor", "$xnor",
    "$reduce_and", "$reduce_or", "$reduce_xor", "$reduce_xnor",
    "$reduce_bool", "$shl", "$shr", "$sshl", "$sshr", "$shift", "$shiftx",
    "$lt", "$le", "$eq", "$ne", "$eqx", "$nex", "$ge", "$gt", "$add",
    "$sub", "$mul", "$div", "$mod", "$divfloor", "$modfloor", "$pow",
    "$logic_not", "$logic_and", "$logic_or", "$mux", "$pmux", "$bmux",
    "$demux", "$bwmux", "$bweqx", "$lut", "$sop", "$alu", "$lcu", "$macc",
    "$macc_v2", "$fa", "$concat", "$slice",
    "$_BUF_", "$_NOT_", "$_AND_", "$_NAND_", "$_OR_", "$_NOR_", "$_XOR_",
    "$_XNOR_", "$_ANDNOT_", "$_ORNOT_", "$_MUX_", "$_NMUX_", "$_AOI3_",
    "$_OAI3_", "$_AOI4_", "$_OAI4_",
    "$scopeinfo",
}


def load(path):
    """Read a JSON file."""
    with open(path) as json_file:
        return json.load(json_file)


def single_module(netlist):
    """Return (name, module) of the one non-blackbox module."""
    modules = {}
    for name, module in netlist["modules"].items():
        if not module.get("attributes", {}).get("blackbox"):
            modules[name] = module
    if len(modules) != 1:
        sys.exit(f"freeze_model: expected exactly one flattened module, "
                 f"got {sorted(modules)}")
    return next(iter(modules.items()))


def flip_flop_cells(module):
    """Return the names of the module's $dff cells, sorted.

    Exits on any other state element or an unsupported clock.
    """
    clock_bits = module["ports"].get("clk", {}).get("bits")
    if not clock_bits or len(clock_bits) != 1:
        sys.exit("freeze_model: top has no 1-bit `clk` port")
    flip_flops = []
    for name in sorted(module["cells"]):
        cell = module["cells"][name]
        cell_type = cell["type"]
        if cell_type == "$dff":
            polarity = int(str(cell["parameters"].get("CLK_POLARITY", "1")),
                           2)
            if polarity != 1 or cell["connections"]["CLK"] != clock_bits:
                sys.exit(f"freeze_model: unsupported clocking on FF {name} "
                         "(only posedge of the top-level clk is supported)")
            flip_flops.append(name)
        elif cell_type not in COMBINATIONAL_TYPES:
            sys.exit(f"freeze_model: unsupported cell {name} ({cell_type}); "
                     "only posedge-clk $dff "
                     "and combinational cells are supported (no latches, "
                     "other clocks, "
                     "tri-states, formal cells, $print or blackbox "
                     "instances)")
    return flip_flops


def bit_names(module):
    """Best human-readable name for every net bit.

    Public names are preferred, then shallow, then short ones.
    """
    best = {}
    for net_name, net in module["netnames"].items():
        hidden = net.get("hide_name", 0)
        for index, bit in enumerate(net["bits"]):
            if not isinstance(bit, int):
                continue
            if len(net["bits"]) == 1:
                label = net_name
            else:
                label = f"{net_name}[{index}]"
            rank = (hidden, net_name.count("."), len(net_name), label)
            if bit not in best or rank < best[bit][0]:
                best[bit] = (rank, label, net_name, index, hidden)
    return best


def flip_flop_metadata(module, flip_flops):
    """One metadata entry per FF Q bit, in FF order."""
    names = bit_names(module)
    metadata = []
    for name in flip_flops:
        q_bits = module["cells"][name]["connections"]["Q"]
        for index, bit in enumerate(q_bits):
            entry = {"cell": name, "bit": index}
            if bit in names:
                _, label, net_name, net_index, hidden = names[bit]
                entry.update(label=label, net=net_name, idx=net_index,
                             public=not hidden)
            else:
                entry.update(label=f"{name}.Q[{index}]", net=name, idx=index,
                             public=False)
            metadata.append(entry)
    return metadata


def largest_bit(bits, current_maximum):
    """Return the largest integer bit id in `bits` and current_maximum."""
    maximum = current_maximum
    for bit in bits:
        if isinstance(bit, int) and bit > maximum:
            maximum = bit
    return maximum


def max_bit(module):
    """Return the largest net bit id used anywhere in the module."""
    maximum = 1
    for port in module["ports"].values():
        maximum = largest_bit(port["bits"], maximum)
    for cell in module["cells"].values():
        for bits in cell["connections"].values():
            maximum = largest_bit(bits, maximum)
    for net in module["netnames"].values():
        maximum = largest_bit(net["bits"], maximum)
    return maximum


def cmd_memcheck(path):
    """Reject memories with write ports and initial contents.

    Run after memory -nomap.
    """
    bad_memories = []
    for module_name, module in load(path)["modules"].items():
        for cell_name, cell in module.get("cells", {}).items():
            if cell["type"] in ("$mem", "$mem_v2"):
                write_ports = int(
                    str(cell["parameters"].get("WR_PORTS", "0")), 2)
                initial_value = str(cell["parameters"].get("INIT", ""))
                has_initial_value = ("0" in initial_value
                                     or "1" in initial_value)
                if write_ports > 0 and has_initial_value:
                    memory_id = cell["parameters"].get("MEMID", cell_name)
                    bad_memories.append(f"{module_name}.{memory_id}")
    if bad_memories:
        sys.exit("freeze_model: RAM with initial contents (silicon has "
                 "none): " + ", ".join(bad_memories))


def port_signature(module):
    """Map each port name to (direction, width)."""
    signature = {}
    for name, port in module["ports"].items():
        signature[name] = (port["direction"], len(port["bits"]))
    return signature


def cmd_ports(golden_path, candidate_path):
    """The candidate top must have exactly the golden's ports.

    Name, direction and width of every port.
    """
    golden_name, golden = single_module(load(golden_path))
    candidate_name, candidate = single_module(load(candidate_path))
    golden_ports = port_signature(golden)
    candidate_ports = port_signature(candidate)
    differences = []
    if candidate_name != golden_name:
        differences.append(f"top module is '{candidate_name}', "
                           f"golden '{golden_name}'")
    for name in sorted(set(golden_ports) | set(candidate_ports)):
        if golden_ports.get(name) != candidate_ports.get(name):
            differences.append(f"port {name}: golden "
                               f"{golden_ports.get(name)}, candidate "
                               f"{candidate_ports.get(name)}")
    if differences:
        sys.exit("freeze_model: interface differs from the golden: "
                 + "; ".join(differences))
    print(f"ports: {len(golden_ports)} ports match the golden interface of "
          f"{golden_name}")


def cmd_expose(source_path, destination_path, metadata_path):
    """Export every FF Q bit on a new output port freeze_ffq."""
    netlist = load(source_path)
    _, module = single_module(netlist)
    flip_flops = flip_flop_cells(module)
    q_bits = []
    for name in flip_flops:
        q_bits += module["cells"][name]["connections"]["Q"]
    metadata = flip_flop_metadata(module, flip_flops)
    next_bit = max_bit(module) + 1
    output_bits = list(range(next_bit, next_bit + len(q_bits)))
    # A $pos buffer from the Q bits to the new port.
    module["cells"]["$freeze_ffq_buf"] = {
        "hide_name": 1, "type": "$pos",
        "parameters": {"A_SIGNED": format(0, "032b"),
                       "A_WIDTH": format(len(q_bits), "032b"),
                       "Y_WIDTH": format(len(q_bits), "032b")},
        "attributes": {},
        "port_directions": {"A": "input", "Y": "output"},
        "connections": {"A": q_bits, "Y": output_bits},
    }
    module["ports"]["freeze_ffq"] = {"direction": "output",
                                     "bits": output_bits}
    module["netnames"]["freeze_ffq"] = {"hide_name": 0, "bits": output_bits,
                                        "attributes": {}}
    json.dump(netlist, open(destination_path, "w"))
    json.dump(metadata, open(metadata_path, "w"), indent=0)
    print(f"expose: {len(flip_flops)} FF cells, {len(q_bits)} FF bits")


def cmd_couple(source_path, destination_path, metadata_path):
    """Insert Q_seen = freeze_first ? freeze_init[i] : Q_reg on every FF."""
    netlist = load(source_path)
    _, module = single_module(netlist)
    flip_flops = flip_flop_cells(module)
    metadata = flip_flop_metadata(module, flip_flops)
    next_bit = max_bit(module) + 1
    first_bits = [next_bit]
    next_bit += 1
    width = 0
    for name in flip_flops:
        width += len(module["cells"][name]["connections"]["Q"])
    init_bits = list(range(next_bit, next_bit + width))
    next_bit += width
    position = 0
    for name in flip_flops:
        cell = module["cells"][name]
        q_bits = cell["connections"]["Q"]
        # The FF now drives fresh raw bits; the mux drives the old Q net.
        raw_bits = list(range(next_bit, next_bit + len(q_bits)))
        next_bit += len(q_bits)
        cell["connections"]["Q"] = raw_bits
        module["netnames"][f"freeze_raw_{len(module['netnames'])}"] = {
            "hide_name": 1, "bits": raw_bits, "attributes": {}}
        module["cells"][f"$freeze_couple_{name}"] = {
            "hide_name": 1, "type": "$mux",
            "parameters": {"WIDTH": format(len(q_bits), "032b")},
            "attributes": {},
            "port_directions": {"A": "input", "B": "input", "S": "input",
                                "Y": "output"},
            "connections": {
                "A": raw_bits,
                "B": init_bits[position:position + len(q_bits)],
                "S": first_bits, "Y": q_bits},
        }
        position += len(q_bits)
    module["ports"]["freeze_first"] = {"direction": "input",
                                       "bits": first_bits}
    module["ports"]["freeze_init"] = {"direction": "input",
                                      "bits": init_bits}
    module["netnames"]["freeze_first"] = {"hide_name": 0, "bits": first_bits,
                                          "attributes": {}}
    module["netnames"]["freeze_init"] = {"hide_name": 0, "bits": init_bits,
                                         "attributes": {}}
    json.dump(netlist, open(destination_path, "w"))
    json.dump(metadata, open(metadata_path, "w"), indent=0)
    print(f"couple: {len(flip_flops)} FF cells, {width} FF bits")


def read_misr(path):
    """Read a MISR dump: lines `<tag> <slice> <binary>`.

    Returns tag -> per-bit signature.
    """
    slices_by_tag = {}
    for line in open(path):
        parts = line.split()
        if len(parts) != 3:
            continue
        tag, slice_index, bits = parts[0], int(parts[1]), parts[2]
        # Reversed so that index 0 = bit 0.
        slices_by_tag.setdefault(tag, {})[slice_index] = bits[::-1]
    signatures = {}
    for tag, slices in slices_by_tag.items():
        width = len(slices[0])
        signature = []
        for bit in range(width):
            word = ""
            for slice_index in sorted(slices):
                word += slices[slice_index][bit]
            signature.append(word)
        signatures[tag] = signature
    return signatures


def cmd_match(golden_metadata_path, candidate_metadata_path, misr_path,
              output_path):
    """Pair golden and candidate FF bits with identical MISR signatures."""
    golden_metadata = load(golden_metadata_path)
    candidate_metadata = load(candidate_metadata_path)
    signatures = read_misr(misr_path)
    # Tags come in pairs g0/c0, g1/c1 ...: one per simulation run.
    run_ids = set()
    for tag in signatures:
        run_ids.add(tag[1:])
    run_ids = sorted(run_ids)
    for run_id in run_ids:
        if (len(signatures["g" + run_id]) != len(golden_metadata)
                or len(signatures["c" + run_id]) != len(candidate_metadata)):
            sys.exit("freeze_model: MISR width does not match FF metadata")

    def signature_key(side, index):
        """Return the bit's signatures over every run."""
        key = []
        for run_id in run_ids:
            key.append(signatures[side + run_id][index])
        return tuple(key)

    # signature -> (golden bits, candidate bits) with that signature.
    classes = {}
    for index in range(len(golden_metadata)):
        classes.setdefault(signature_key("g", index), ([], []))[0].append(
            index)
    for index in range(len(candidate_metadata)):
        classes.setdefault(signature_key("c", index), ([], []))[1].append(
            index)

    def position_order(entry):
        """Sort key: bit index, then net name."""
        return (entry["idx"], entry["net"])

    def golden_order(index):
        """Sort key of a golden bit."""
        return position_order(golden_metadata[index])

    def candidate_order(index):
        """Sort key of a candidate bit."""
        return position_order(candidate_metadata[index])

    pairs = {}
    for golden_bits, candidate_bits in classes.values():
        if not golden_bits or not candidate_bits:
            continue
        free_golden, free_candidate = list(golden_bits), list(candidate_bits)
        # 1) Identical label, 2) identical bit index then name order.
        golden_by_label = {}
        for golden_bit in free_golden:
            golden_by_label.setdefault(golden_metadata[golden_bit]["label"],
                                       golden_bit)
        for candidate_bit in list(free_candidate):
            golden_bit = golden_by_label.get(
                candidate_metadata[candidate_bit]["label"])
            if golden_bit is not None and golden_bit in free_golden:
                pairs[golden_bit] = candidate_bit
                free_golden.remove(golden_bit)
                free_candidate.remove(candidate_bit)
        free_golden.sort(key=golden_order)
        free_candidate.sort(key=candidate_order)
        for golden_bit, candidate_bit in zip(free_golden, free_candidate):
            pairs[golden_bit] = candidate_bit
    result = {"gold_width": len(golden_metadata),
              "cand_width": len(candidate_metadata),
              "pairs": sorted(pairs.items())}
    json.dump(result, open(output_path, "w"))
    unpaired_candidate_count = len(candidate_metadata) - len(pairs)
    print(f"match: {len(pairs)} paired FF bits; gold unpaired "
          f"{len(golden_metadata) - len(pairs)} "
          f"(init 0), candidate unpaired {unpaired_candidate_count} "
          f"(free init)")
    if unpaired_candidate_count:
        paired_candidate_bits = set(pairs.values())
        names = []
        for index in range(len(candidate_metadata)):
            if index not in paired_candidate_bits:
                names.append(candidate_metadata[index]["label"])
        print("match: candidate FF bits without a golden partner: "
              + ", ".join(names[:24]) + (" ..." if len(names) > 24 else ""))


# Golden internals the contract monitor (contract.v) reads; tier_a.sh
# exposes them as ports of the golden model (alias, flattened golden wire).
ENVIRONMENT_SIGNALS = [
    ("csr", "cs_rise"), ("sckr", "sck_rise"), ("csl", "cs_low"),
    ("idle", "core_idle"), ("cfg", "config_chain"),
    ("sd", "core.score_done"), ("sp", "core.second_pass"),
    ("tok", "core.token"),
]


def cmd_miter(pairs_path, output_path, mode="masked"):
    """Emit the Tier A miter wrapper.

    mode `masked`: the contract (README): constant pins always; the other
    pins from cycle 1 while the host behaviour is supported (monitor `ok`),
    and uio_out[1] (IO0 value, from the unreset core.pos) only once a run
    has started. With lemma A3 this gives equality to the golden from ANY
    initial state. mode `window`: the init-dependent windows (cycle 0, and
    uio_out[1] before the first run), compared with the golden started
    from psi(b).
    """
    assert mode in ("masked", "window")
    pairs = load(pairs_path)
    golden_width, candidate_width = pairs["gold_width"], pairs["cand_width"]
    environment_ports = []
    for alias, wire in ENVIRONMENT_SIGNALS:
        environment_ports.append(f".\\{wire} (g_{alias})")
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
        "    // contract: the core is held in reset (rst_n or ena low) in "
        "cycles 0..2",
        "    wire rst_eff = (!after_reset && ena) ? 1'b0 : rst_n;",
        "    wire [7:0] g_uo, g_uio, g_oe, c_uo, c_uio, c_oe;",
        "    wire g_csr, g_sckr, g_csl, g_idle, g_sd, g_sp; wire [8:0] g_cfg; "
        "wire [3:0] g_tok;",
        f"    wire [{candidate_width - 1}:0] c_ffq;",
        f"    wire [{golden_width - 1}:0] g_init;",
        "    freeze_cand cand (.clk(clk), .ui_in(ui_in), .uio_in(uio_in), "
        ".ena(ena),",
        "        .rst_n(rst_eff), .uo_out(c_uo), .uio_out(c_uio), "
        ".uio_oe(c_oe),",
        "        .freeze_ffq(c_ffq));",
        "    freeze_gold gold (.clk(clk), .ui_in(ui_in), .uio_in(uio_in), "
        ".ena(ena),",
        "        .rst_n(rst_eff), .uo_out(g_uo), .uio_out(g_uio), "
        ".uio_oe(g_oe),",
        "        .freeze_first(cyc0), .freeze_init(g_init),",
        "        " + ", ".join(environment_ports) + ");",
        "    freeze_contract mon (.clk(clk), .ena(ena), .rst_n(rst_eff), "
        ".cs_rise(g_csr),",
        "        .sck_rise(g_sckr), .cs_low(g_csl), .core_idle(g_idle), "
        ".cont(g_cfg[8]),",
        "        .score_done(g_sd), .second_pass(g_sp), .token(g_tok), "
        ".cyc0(cyc0),",
        "        .after_reset(after_reset), .ok(ok), .started(started), "
        ".cfgn(cfgn), .mok(mok));",
    ]
    # Golden FF bit -> its paired candidate FF bit.
    paired = {}
    for golden_bit, candidate_bit in pairs["pairs"]:
        paired[int(golden_bit)] = int(candidate_bit)
    # Paired golden bits start from the candidate's state, the rest at 0.
    for golden_bit in range(golden_width):
        if golden_bit in paired:
            source = f"c_ffq[{paired[golden_bit]}]"
        else:
            source = "1'b0"
        lines.append(f"    assign g_init[{golden_bit}] = {source};")
    lines.append("    always @* begin")
    if mode == "masked":
        lines += [
            "        // pins that are constant in the golden: every cycle",
            "        assert (c_uo[7:2] == g_uo[7:2]);",
            "        assert ({c_uio[7:4], c_uio[2]} == {g_uio[7:4], "
            "g_uio[2]});",
            "        assert ({c_oe[7:2], c_oe[0]} == {g_oe[7:2], g_oe[0]});",
            "        if (!cyc0 && ok) begin",
            "            assert (c_uo[1:0] == g_uo[1:0]);        "
            "// DRDY, MISO",
            "            assert (c_uio[3] == g_uio[3]);          // flash SCK",
            "            assert (c_uio[0] == g_uio[0]);          // flash CS#",
            "            assert (c_oe[1] == g_oe[1]);            "
            "// IO0 output enable",
            "            if (started) assert (c_uio[1] == g_uio[1]); "
            "// IO0 output value",
            "        end",
        ]
    else:
        lines += [
            "        // init-dependent windows: the candidate must show the "
            "golden's",
            "        // values for the matched power-up state psi(b), i.e. "
            "SOME golden behaviour",
            "        if (cyc0) begin",
            "            assert (c_uo[1:0] == g_uo[1:0]);",
            "            assert ({c_uio[3], c_uio[1:0]} == {g_uio[3], "
            "g_uio[1:0]});",
            "            assert (c_oe[1] == g_oe[1]);",
            "        end else if (ok && !started) assert (c_uio[1] == "
            "g_uio[1]);",
        ]
    lines += ["    end", "endmodule"]
    open(output_path, "w").write("\n".join(lines) + "\n")


def cmd_sigtb(golden_width, candidate_width, cycles, init, output_path):
    """Write the lockstep signature testbench.

    Golden and candidate start from the same all-0 or all-1 initial state
    (`init`), get identical inputs, and feed a per-FF-bit 32-bit MISR.
    Stimulus: 60 % without resets (random pins: runs start on random CS#
    rises and read random flash data, so the deep datapath registers get
    loaded), then 40 % reset/ena chaos so the shallow unreset registers
    see many different values.
    """
    golden_width = int(golden_width)
    candidate_width = int(candidate_width)
    cycles = int(cycles)
    # CRC-32 polynomial: the MISR feedback taps.
    polynomial = 0x04C11DB7
    calm_cycles = cycles * 6 // 10
    lines = [
        "`timescale 1ns/1ps", "module freeze_sig_tb;",
        "    reg clk = 0; reg [7:0] ui_in = 0, uio_in = 0; "
        "reg ena = 1, rst_n = 0;",
        f"    reg [31:0] x = 32'h2545f491 ^ {int(init)};",
    ]
    # (instance tag, FF bit count) of the two designs.
    designs = [(f"g{init}", golden_width), (f"c{init}", candidate_width)]
    for tag, width in designs:
        lines.append(f"    wire [7:0] {tag}_uo, {tag}_uio, {tag}_oe; "
                     f"wire [{width - 1}:0] {tag}_q;")
        lines.append(f"    reg [{width - 1}:0] {tag}_s [0:31];")
        lines.append(f"    fz_{tag} {tag} (.clk(clk), .ui_in(ui_in), "
                     f".uio_in(uio_in), .ena(ena), "
                     f".rst_n(rst_n), .uo_out({tag}_uo), "
                     f".uio_out({tag}_uio), .uio_oe({tag}_oe), "
                     f".freeze_ffq({tag}_q));")
    lines += [
        "    integer i, n;",
        "    task step; begin x = x ^ (x << 13); x = x ^ (x >> 17); "
        "x = x ^ (x << 5); end endtask",
        "    initial begin",
    ]
    for tag, width in designs:
        lines.append(f"        for (i = 0; i < 32; i = i + 1) "
                     f"{tag}_s[i] = 0;")
    lines += [
        f"        for (n = 0; n < {cycles}; n = n + 1) begin",
        "            #1; step;",
        f"            if (n < {calm_cycles}) begin",
        "                rst_n = n >= 2; ena = 1'b1;",
        "                ui_in = (n[0] && x[9:8] != 0) ? 8'd1 : x[23:16];",
        "            end else begin",
        "                rst_n = x[4:0] != 0; ena = x[10:5] != 0;",
        "                ui_in = x[11] ? {4'd0, x[15:12]} : x[23:16];",
        "            end",
        "            step; uio_in = x[7:0];",
        "            #3;",
    ]
    # One MISR shift per cycle, per design.
    for tag, width in designs:
        lines.append(f"            begin : m_{tag} reg [{width - 1}:0] fb; "
                     f"fb = {tag}_s[31];")
        for stage in range(31, 0, -1):
            tap = " ^ fb" if (polynomial >> stage) & 1 else ""
            lines.append(f"                {tag}_s[{stage}] = "
                         f"{tag}_s[{stage - 1}]{tap};")
        lines.append(f"                {tag}_s[0] = fb ^ {tag}_q; end")
    lines += ["            #1 clk = 1; #5 clk = 0;", "        end"]
    for tag, width in designs:
        lines.append(f"        for (i = 0; i < 32; i = i + 1) "
                     f"$display(\"{tag} %0d %b\", i, {tag}_s[i]);")
    lines += ["        $finish;", "    end", "endmodule"]
    open(output_path, "w").write("\n".join(lines) + "\n")


def cmd_envsel():
    """Print the Yosys selection of the environment signals."""
    selections = []
    for _, wire in ENVIRONMENT_SIGNALS:
        selections.append("w:" + wire)
    print(" ".join(selections))


if __name__ == "__main__":
    commands = {
        "memcheck": cmd_memcheck, "ports": cmd_ports, "expose": cmd_expose,
        "couple": cmd_couple, "match": cmd_match, "miter": cmd_miter,
        "sigtb": cmd_sigtb, "envsel": cmd_envsel,
    }
    if len(sys.argv) < 2 or sys.argv[1] not in commands:
        sys.exit(__doc__)
    commands[sys.argv[1]](*sys.argv[2:])
