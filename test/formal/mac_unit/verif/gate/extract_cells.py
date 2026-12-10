#!/usr/bin/env python3
"""Build self-contained gate-level DUT files: netlist + its cell models.

Usage: extract_cells.py <netlist.v> <cell_model_dir> <liberty.lib>
                        <out_sim.v> <out_yosys.v>

Gate-level DUT files for mac_unit. Copied unchanged (apart from this
line) from pd_flow/modules/max_reg/verif/gate/extract_cells.py
(AGENT_CONTEXT: use the max_reg copy for flop netlists).

Derived from pd_flow/modules/ripple_add/verif/gate/extract_cells.py, with
two changes:
  1. Unnamed UDP instances written without a space before "(" (as in the
     GF180 flop models, "gf180mcu_fd_sc_mcu7t5v0__udp_n_iq_ff( IQ1, ...")
     are now found, so a flop cell pulls in its UDP. (The ripple_add
     version missed them; it never needed them.)
  2. Two views are written, because Yosys cannot read UDPs
     (`primitive ... table`):
     - out_sim.v   netlist + every needed Verilog model + UDPs. Used by
                   Verilator (which supports UDP tables) and Icarus
                   (4-state, full UDP semantics).
     - out_yosys.v netlist + the Verilog models of the cells that need no
                   UDP (the combinational cells) + Yosys
                   `read_liberty -ignore_miss_func` models of the cells
                   that do (the flops), taken from the cell's `ff` group
                   in the PDK liberty and written back with
                   `write_verilog -noattr`. Used by the Yosys structure
                   check and SymbiYosys.
   So the flop behaviour in simulation comes from the PDK Verilog UDP and
   in formal from the PDK liberty: two independent PDK views,
   cross-checked by running both.
The Verilog library is preprocessed with Verilator -E and these defines:
  FUNCTIONAL       defined: drops specify blocks and timing-check/notifier
                   code
  USE_POWER_PINS   not defined: Yosys netlists have no power pins
The netlist itself is copied unchanged into both views, followed by the
marker line END (lint/check_lint.py treats warnings after it as PDK-model
warnings). Prints the cells used.
"""
import os
import re
import subprocess
import sys
import tempfile

# Verilog keywords: a line starting with one of these is not an instance.
VERILOG_KEYWORDS = {
    "module", "endmodule", "input", "output", "inout", "wire", "reg",
    "assign", "and", "or", "not", "nand", "nor", "xor", "xnor", "buf",
    "bufif0", "bufif1", "notif0", "notif1", "pullup", "pulldown",
    "supply0", "supply1", "always", "initial", "begin", "end", "if",
    "else", "specify", "endspecify", "primitive", "endprimitive", "table",
    "endtable", "integer", "parameter", "localparam", "genvar", "generate",
    "endgenerate", "case", "endcase", "default", "posedge", "negedge",
    "or", "tri", "time", "real",
}

# Marker between the netlist and the cell models; lint/check_lint.py
# looks for this exact line.
END_OF_NETLIST_MARKER = (
    "// ==== end of netlist; PDK cell models follow ====")

# One instantiation at the start of a line: "<type> [#(...)] <inst> (",
# or "<type>(" / "<type> (" for an unnamed primitive or UDP.
INSTANCE_PATTERN = re.compile(
    r"^\s*([A-Za-z_][\w$]*)\s*(?:#\s*\(.*?\)\s*)?(?:\([^;]*?\)\s*)?"
    r"([A-Za-z_][\w$]*\s*)?\(",
    re.M)


def preprocess(path):
    """Return the Verilog file at `path` run through `verilator -E`."""
    process = subprocess.run(
        ["verilator", "-E", "-P", "-DFUNCTIONAL", path],
        capture_output=True, text=True)
    if process.returncode:
        sys.exit(f"verilator -E failed on {path}:\n{process.stderr[-2000:]}")
    return process.stdout


def find_blocks(text, start_keyword, end_keyword):
    """Map each named `start_keyword ... end_keyword` block to its text."""
    blocks_by_name = {}
    pattern = rf"\b{start_keyword}\s+([A-Za-z_][\w$]*)\b.*?\b{end_keyword}\b"
    for match in re.finditer(pattern, text, re.S):
        blocks_by_name[match.group(1)] = match.group(0)
    return blocks_by_name


def instantiated_types(body):
    """Return the set of module/primitive types instantiated in `body`."""
    type_names = set()
    for match in INSTANCE_PATTERN.finditer(body):
        if match.group(1) not in VERILOG_KEYWORDS:
            type_names.add(match.group(1))
    return type_names


def liberty_models(liberty_path, cell_names):
    """Yosys functional models of `cell_names` from the liberty file.

    Returns a dict mapping each cell name to its Verilog text.
    """
    with tempfile.TemporaryDirectory() as temporary_directory:
        output_path = os.path.join(temporary_directory, "lib_cells.v")
        selection = " ".join(cell_names)
        process = subprocess.run(
            ["yosys", "-q", "-p",
             f"read_liberty -ignore_miss_func {liberty_path}; "
             f"select -none; select {selection}; "
             f"write_verilog -noattr -selected {output_path}"],
            capture_output=True, text=True)
        if process.returncode or not os.path.exists(output_path):
            sys.exit(f"yosys read_liberty failed:\n"
                     f"{process.stdout[-2000:]}{process.stderr[-2000:]}")
        text = open(output_path).read()
    models_by_name = find_blocks(text, "module", "endmodule")
    missing_cells = []
    for cell_name in cell_names:
        if cell_name not in models_by_name:
            missing_cells.append(cell_name)
    if missing_cells:
        sys.exit(f"liberty has no functional model for {missing_cells}")
    return models_by_name


def main():
    """Write both DUT views and print a summary of the cells used."""
    (netlist_path, cell_model_directory, liberty_path,
     simulation_output_path, yosys_output_path) = sys.argv[1:6]
    library_modules = find_blocks(
        preprocess(os.path.join(cell_model_directory,
                                "gf180mcu_fd_sc_mcu7t5v0.v")),
        "module", "endmodule")
    library_primitives = find_blocks(
        preprocess(os.path.join(cell_model_directory, "primitives.v")),
        "primitive", "endprimitive")
    netlist_text = open(netlist_path).read()
    netlist_modules = find_blocks(netlist_text, "module", "endmodule")
    if not netlist_modules:
        sys.exit(f"no module found in {netlist_path}")

    # Cell types the netlist instantiates, minus its own modules.
    instantiated_in_netlist = set()
    for module_body in netlist_modules.values():
        instantiated_in_netlist |= instantiated_types(module_body)
    top_cells = sorted(instantiated_in_netlist - set(netlist_modules))

    def dependency_closure(cell_name):
        """Return `cell_name` and every model and UDP it needs."""
        seen, to_visit = [], {cell_name}
        while to_visit:
            name = to_visit.pop()
            if name in seen:
                continue
            if name in library_modules:
                seen.append(name)
                to_visit |= (instantiated_types(library_modules[name])
                             - set(seen))
            elif name in library_primitives:
                seen.append(name)
            else:
                sys.exit(f"cell or primitive not found in the library: "
                         f"{name} (needed by {cell_name})")
        return seen

    # Every model the simulation view needs, and the sequential cells
    # (those that pull in a UDP), which the Yosys view takes from the
    # liberty instead.
    used_models, sequential_cells = [], []
    for cell_name in top_cells:
        closure = dependency_closure(cell_name)
        for name in closure:
            if name not in used_models:
                used_models.append(name)
        for name in closure:
            if name in library_primitives:
                sequential_cells.append(cell_name)
                break

    header = (f"// gate-level DUT: {os.path.basename(netlist_path)} "
              f"(unchanged) + cell models from {cell_model_directory}\n"
              f"// (Verilog preprocessed: FUNCTIONAL defined, "
              f"USE_POWER_PINS undefined)\n")
    with open(simulation_output_path, "w") as output_file:
        output_file.write(header + f"// simulation view: {len(used_models)}"
                                   f" Verilog models / UDPs\n")
        output_file.write(netlist_text.rstrip() + "\n"
                          + END_OF_NETLIST_MARKER + "\n\n")
        for name in sorted(used_models):
            output_file.write((library_modules.get(name)
                               or library_primitives[name]) + "\n\n")

    if sequential_cells:
        liberty_models_by_name = liberty_models(liberty_path,
                                                sequential_cells)
    else:
        liberty_models_by_name = {}
    combinational_models = []
    for cell_name in top_cells:
        if cell_name not in sequential_cells:
            for name in dependency_closure(cell_name):
                if name not in combinational_models:
                    combinational_models.append(name)
    with open(yosys_output_path, "w") as output_file:
        output_file.write(header
                          + f"// Yosys view: {len(combinational_models)} "
                            f"Verilog models; flop cells {sequential_cells}"
                            f" from the liberty\n"
                            f"// {liberty_path} "
                            f"(read_liberty -ignore_miss_func)\n")
        output_file.write(netlist_text.rstrip() + "\n"
                          + END_OF_NETLIST_MARKER + "\n\n")
        for name in sorted(combinational_models):
            output_file.write(library_modules[name] + "\n\n")
        for cell_name in sequential_cells:
            output_file.write(liberty_models_by_name[cell_name] + "\n\n")

    netlist_line_count = netlist_text.rstrip().count("\n") + 1
    udp_count = 0
    for name in used_models:
        if name in library_primitives:
            udp_count += 1
    print(f"RESULT cells netlist_modules={sorted(netlist_modules)} "
          f"cell_types={len(top_cells)} "
          f"models_copied={len(used_models)} udps={udp_count} "
          f"liberty_flop_cells={len(sequential_cells)} "
          f"netlist_lines={netlist_line_count}")
    print("cells:", " ".join(top_cells))
    print("liberty-modelled (sequential):",
          " ".join(sequential_cells) or "none")


if __name__ == "__main__":
    main()
