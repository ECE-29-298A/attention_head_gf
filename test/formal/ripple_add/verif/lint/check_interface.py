#!/usr/bin/env python3
"""Check a Yosys write_json netlist of ripple_add.

Checks it against the interface and structure contract.

Usage: check_interface.py <design.json> <N>
R5: ports exactly {a: in [N-1:0], b: in [N-1:0], cin: in 1,
    s: out [N-1:0]}.
R3: no state cells (flops, latches, memories, word-level or gate-level)
    and no remaining non-primitive (black-box) cell instances in the
    elaborated, flattened module.
"""
import json
import sys

# Prefixes of every Yosys cell type that holds state.
STATE_CELL_PREFIXES = (
    "$ff", "$dff", "$adff", "$sdff", "$aldff", "$dlatch", "$adlatch", "$sr",
    "$mem", "$anyinit", "$_FF_", "$_DFF", "$_SDFF", "$_DLATCH", "$_SR",
    "$_ALDFF",
)


def main() -> int:
    """Check the netlist; print the errors and a RESULT line."""
    path, width = sys.argv[1], int(sys.argv[2])
    with open(path) as design_file:
        design = json.load(design_file)
    modules = design["modules"]
    top_names = []
    for module_name, module in modules.items():
        if module.get("attributes", {}).get("top"):
            top_names.append(module_name)
    errors = []
    if len(top_names) != 1:
        errors.append(f"expected one top module, got {top_names}")
        top_name = next(iter(modules))
    else:
        top_name = top_names[0]

    # R5: the port list, with each direction and width.
    ports = {}
    for port_name, port in modules[top_name]["ports"].items():
        ports[port_name] = (port["direction"], len(port["bits"]))
    expected_ports = {
        "a": ("input", width), "b": ("input", width), "cin": ("input", 1),
        "s": ("output", width),
    }
    if ports != expected_ports:
        errors.append(f"ports {ports} != expected {expected_ports}")

    # R3: no state cells and no black boxes, as (module, cell, type).
    state_cells, opaque_cells = [], []
    for module_name, module in modules.items():
        for cell_name, cell in module["cells"].items():
            if cell["type"].startswith(STATE_CELL_PREFIXES):
                state_cells.append((module_name, cell_name, cell["type"]))
    for module_name, module in modules.items():
        for cell_name, cell in module["cells"].items():
            if not cell["type"].startswith("$"):
                opaque_cells.append((module_name, cell_name, cell["type"]))
    if state_cells:
        errors.append(f"state elements present: {state_cells[:10]}")
    if opaque_cells:
        errors.append(f"unflattened / black-box cells present: "
                      f"{opaque_cells[:10]}")

    for error in errors:
        print("ERROR", error)
    print(f"RESULT interface N={width} top={top_name} ports={sorted(ports)} "
          f"state_cells={len(state_cells)} errors={len(errors)}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
