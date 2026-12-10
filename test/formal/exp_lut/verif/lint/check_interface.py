#!/usr/bin/env python3
"""Check a Yosys write_json netlist of exp_lut.

Checks it against the interface and structure contract.

Usage: check_interface.py <design.json> --registered N
The JSON is written after
`proc -noopt -norom; flatten; check -assert; scc; opt_clean` (the
configuration already fixed: chparam for RTL, the netlist as is for gate
level).
R13 (interface): ports exactly clk (in, 1), rst_n (in, 1), start (in, 1),
     D (in, 22), shift (in, 4), done (out, 1), W (out, 8). No other port.
R14 (structure):
  REGISTERED = 0: no state element at all (no flop, latch, memory,
     $anyinit).
  REGISTERED = 1: exactly 9 flop bits, every one a positive-edge D flop
     without asynchronous reset/set ($dff, $dffe, $_DFF_P_,
     $_DFFE_PP_/PN_; the synchronous reset is logic in front of the D
     input), clocked by the clk port; no latches or memories.
  Both: no `init` attribute on any wire (no power-up value); no black-box
     (non-primitive) cells after flatten.
"""
import json
import sys

# Flop cell types allowed by R14: positive edge, no asynchronous reset or
# set.
ALLOWED_FLOP_TYPES = ("$dff", "$dffe", "$_DFF_P_", "$_DFFE_PP_", "$_DFFE_PN_")
# Prefixes of every Yosys cell type that holds state.
STATE_CELL_PREFIXES = (
    "$ff", "$dff", "$adff", "$sdff", "$aldff", "$dlatch", "$adlatch", "$sr",
    "$mem", "$anyinit", "$_FF_", "$_DFF", "$_SDFF", "$_DLATCH", "$_SR",
    "$_ALDFF",
)


def main() -> int:
    """Check the netlist; print the errors and a RESULT line."""
    design = json.load(open(sys.argv[1]))
    registered = int(sys.argv[sys.argv.index("--registered") + 1])
    expected_flop_bits = 9 if registered else 0
    modules = design["modules"]
    top_names = []
    for module_name, module in modules.items():
        if module.get("attributes", {}).get("top"):
            top_names.append(module_name)
    errors = []
    if len(top_names) != 1:
        errors.append(f"expected one top module, got {top_names}")
    top_name = top_names[0] if top_names else next(iter(modules))
    top_module = modules[top_name]

    # R13: the port list, with each direction and width.
    ports = {}
    for port_name, port in top_module["ports"].items():
        ports[port_name] = (port["direction"], len(port["bits"]))
    expected_ports = {
        "clk": ("input", 1), "rst_n": ("input", 1), "start": ("input", 1),
        "D": ("input", 22), "shift": ("input", 4), "done": ("output", 1),
        "W": ("output", 8),
    }
    if ports != expected_ports:
        errors.append(f"ports {ports} != expected {expected_ports}")

    # R14: no state at REGISTERED = 0; otherwise every state cell is an
    # allowed flop on the clk port. No black boxes, no power-up values.
    clock_bits = top_module["ports"].get("clk", {}).get("bits", [])
    flop_bit_count = 0
    for module_name, module in modules.items():
        for cell_name, cell in module["cells"].items():
            cell_type = cell["type"]
            if not cell_type.startswith("$"):
                errors.append(f"unflattened / black-box cell "
                              f"{module_name}.{cell_name} ({cell_type})")
            elif cell_type.startswith(STATE_CELL_PREFIXES):
                if registered == 0:
                    errors.append(f"state cell {cell_name} of type "
                                  f"{cell_type} in a REGISTERED=0 design")
                    continue
                if cell_type not in ALLOWED_FLOP_TYPES:
                    errors.append(f"state cell {cell_name} of type "
                                  f"{cell_type} (async reset, latch, "
                                  f"memory, negedge or init)")
                    continue
                parameters = cell.get("parameters", {})
                # Coarse cells carry their polarity and width as
                # parameters; fine cells are one bit, polarity in the name.
                is_coarse_cell = cell_type in ("$dff", "$dffe")
                clock_polarity = int(parameters.get("CLK_POLARITY", "1"), 2)
                if is_coarse_cell and clock_polarity != 1:
                    errors.append(f"flop {cell_name} is negative-edge")
                clock = cell["connections"].get(
                    "CLK", cell["connections"].get("C"))
                if clock != clock_bits:
                    errors.append(f"flop {cell_name} clock {clock} is not "
                                  f"the clk port {clock_bits}")
                if is_coarse_cell:
                    flop_bit_count += int(parameters.get("WIDTH", "1"), 2)
                else:
                    flop_bit_count += 1
        for net_name, net in module["netnames"].items():
            if "init" in net.get("attributes", {}):
                errors.append(f"wire {module_name}.{net_name} has an init "
                              f"(power-up) value")

    if flop_bit_count != expected_flop_bits:
        errors.append(f"flop bits {flop_bit_count} != {expected_flop_bits}")

    for error in errors[:20]:
        print("ERROR", error)
    print(f"RESULT interface top={top_name} registered={registered} "
          f"ports={sorted(ports)} flop_bits={flop_bit_count} "
          f"errors={len(errors)}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
