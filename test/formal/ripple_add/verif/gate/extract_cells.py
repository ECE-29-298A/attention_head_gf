#!/usr/bin/env python3
"""Build a self-contained gate-level DUT file: netlist + its cell models.

Usage: extract_cells.py <netlist.v> <cell_model_dir> <out.v>

The GF180 cell library (gf180mcu_fd_sc_mcu7t5v0.v + primitives.v) is not
parseable as a whole by Yosys (unnamed UDP instances) or Verilator
(strength on the hold cell), so only the modules and UDPs the netlist
instantiates (transitively) are copied. The library is preprocessed with
Verilator -E and these defines:
  FUNCTIONAL       defined: drops specify blocks and timing-check/notifier
                   code
  USE_POWER_PINS   not defined: Yosys netlists have no power pins
The netlist itself is copied unchanged. Prints the cells used.
"""
import os
import re
import subprocess
import sys

# Verilog keywords: a line starting with one of these is not an instance.
VERILOG_KEYWORDS = {
    "module", "endmodule", "input", "output", "inout", "wire", "reg",
    "assign", "and", "or", "not", "nand", "nor", "xor", "xnor", "buf",
    "bufif0", "bufif1", "notif0", "notif1", "pullup", "pulldown",
    "supply0", "supply1", "always", "initial", "begin", "end", "if",
    "else", "specify", "endspecify", "primitive", "endprimitive", "table",
    "endtable", "integer", "parameter", "localparam", "genvar", "generate",
    "endgenerate",
}

# One instantiation at the start of a line: "<type> [#(...)] <inst> (" or
# "<type> (" (an unnamed primitive or UDP instance).
INSTANCE_PATTERN = re.compile(
    r"^\s*([A-Za-z_][\w$]*)\s+(?:#\s*\(.*?\)\s*)?(?:\([^;]*?\)\s*)?"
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


def netlist_cell_types(netlist_modules):
    """Return the cell types the netlist instantiates, minus its modules."""
    cell_types = set()
    for module_body in netlist_modules.values():
        cell_types |= instantiated_types(module_body)
    return cell_types - set(netlist_modules)


def main():
    """Write the DUT file and print a summary of the cells used."""
    netlist_path, cell_model_directory, output_path = sys.argv[1:4]
    library_modules = find_blocks(
        preprocess(os.path.join(cell_model_directory,
                                "gf180mcu_fd_sc_mcu7t5v0.v")),
        "module", "endmodule")
    library_primitives = find_blocks(
        preprocess(os.path.join(cell_model_directory, "primitives.v")),
        "primitive", "endprimitive")
    netlist_text = open(netlist_path).read()
    netlist_modules = find_blocks(netlist_text, "module", "endmodule")

    # Walk the instantiation tree from the netlist's cells down to the
    # UDPs, collecting every model needed.
    to_visit = netlist_cell_types(netlist_modules)
    used_models, missing_cells = [], []
    while to_visit:
        name = to_visit.pop()
        if name in used_models:
            continue
        if name in library_modules:
            used_models.append(name)
            to_visit |= (instantiated_types(library_modules[name])
                         - set(used_models))
        elif name in library_primitives:
            used_models.append(name)
        else:
            missing_cells.append(name)
    if missing_cells:
        sys.exit(f"cells not found in the library: {sorted(missing_cells)}")

    with open(output_path, "w") as output_file:
        output_file.write(f"// gate-level DUT: "
                          f"{os.path.basename(netlist_path)} (unchanged) + "
                          f"{len(used_models)} cell models\n")
        output_file.write(f"// from {cell_model_directory} (preprocessed: "
                          f"FUNCTIONAL defined, USE_POWER_PINS undefined)\n")
        output_file.write(netlist_text.rstrip() + "\n\n")
        for name in sorted(used_models):
            output_file.write((library_modules.get(name)
                               or library_primitives[name]) + "\n\n")

    top_cells = sorted(netlist_cell_types(netlist_modules))
    udp_count = 0
    for name in used_models:
        if name in library_primitives:
            udp_count += 1
    print(f"RESULT cells netlist_modules={sorted(netlist_modules)} "
          f"cell_types={len(top_cells)} "
          f"models_copied={len(used_models)} udps={udp_count}")
    print("cells:", " ".join(top_cells))


if __name__ == "__main__":
    main()
