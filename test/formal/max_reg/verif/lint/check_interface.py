#!/usr/bin/env python3
"""Check a Yosys write_json netlist of max_reg.

Checks it against the interface and structure contract.

Usage: check_interface.py <design.json>
The JSON is written after
`proc -noopt; flatten; check -assert; scc; opt_clean`.
R9  (interface): ports exactly clk (in, 1), first (in, 1), en (in, 1),
     S_in (in, 22), M (out, 22). No other port (in particular no reset).
R8  (no reset, no power-up value): every state element is a positive-edge
     D flop with no synchronous or asynchronous reset/set ($dff, $dffe,
     $_DFF_P_, $_DFFE_PP_/PN_), clocked by the clk port; no latches,
     memories or $anyinit; no `init` attribute on any wire.
R12 (state): exactly 22 flop bits. No black-box (non-primitive) cells
     after flatten.
"""
import json
import sys

# Flop cell types allowed by R8: positive edge, no reset or set.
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

    # R9: the port list, with each direction and width.
    ports = {}
    for port_name, port in top_module["ports"].items():
        ports[port_name] = (port["direction"], len(port["bits"]))
    expected_ports = {
        "clk": ("input", 1), "first": ("input", 1), "en": ("input", 1),
        "S_in": ("input", 22), "M": ("output", 22),
    }
    if ports != expected_ports:
        errors.append(f"ports {ports} != expected {expected_ports}")

    # R8: every state cell is an allowed flop on the clk port; no black
    # boxes and no power-up values. Count the flop bits for R12.
    clock_bits = top_module["ports"].get("clk", {}).get("bits", [])
    flop_bit_count = 0
    for module_name, module in modules.items():
        for cell_name, cell in module["cells"].items():
            cell_type = cell["type"]
            if not cell_type.startswith("$"):
                errors.append(f"unflattened / black-box cell "
                              f"{module_name}.{cell_name} ({cell_type})")
            elif cell_type.startswith(STATE_CELL_PREFIXES):
                if cell_type not in ALLOWED_FLOP_TYPES:
                    errors.append(f"state cell {cell_name} of type "
                                  f"{cell_type} (reset, latch, memory, "
                                  f"negedge or init)")
                    continue
                parameters = cell.get("parameters", {})
                # Coarse cells carry their polarity and width as
                # parameters; fine cells are one bit, polarity in the name.
                is_coarse_cell = cell_type in ("$dff", "$dffe")
                clock_polarity = int(parameters.get("CLK_POLARITY", "1"), 2)
                if is_coarse_cell and clock_polarity != 1:
                    errors.append(f"flop {cell_name} is negative-edge")
                enable_polarity = int(parameters.get("EN_POLARITY", "1"), 2)
                if cell_type == "$dffe" and enable_polarity not in (0, 1):
                    errors.append(f"flop {cell_name} bad enable polarity")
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

    # R12: exactly the 22 bits of M.
    if flop_bit_count != 22:
        errors.append(f"flop bits {flop_bit_count} != 22")

    for error in errors[:20]:
        print("ERROR", error)
    print(f"RESULT interface top={top_name} ports={sorted(ports)} "
          f"flop_bits={flop_bit_count} errors={len(errors)}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
