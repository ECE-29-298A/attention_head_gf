#!/usr/bin/env python3
"""Check a Yosys write_json netlist of attention_controller.

Checks it against the interface and structure contract (SPEC.md R-IF,
R-STRUCT). Adapted from the frozen mac_unit contract's check_interface.py.

Usage: check_interface.py <design.json> --outputs P [--params P]
--params P (RTL mode): the top must have exactly one parameter,
     OUTPUTS = P (run_all.sh also checks the DEFAULT, 8, without chparam:
     the TT top passes OUTPUTS explicitly, the existing tests rely on the
     default).
The JSON is written after
`proc -noopt -norom; flatten; check -assert; scc; opt_clean`.
R-IF: ports exactly clk, rst_n, start (in 1), last, score_shift (in 4),
     cont (in 1), idle, spi_cs_n, spi_sck, spi_mosi, spi_mosi_oe (out 1),
     spi_io (in 4), out_valid (out 1), out_ready, out_shift (in 1),
     out_bit (out 1).
R-STRUCT: every state element is a positive-edge flop clocked by the clk
     port, with at most a SYNCHRONOUS reset/enable (the golden's reset is
     synchronous: rst_n is an ordinary data input); no asynchronous
     reset/set, latch, memory, $anyinit or `init` attribute; no black-box
     cell after flatten.
F1 (mac_unit review fix, carried over): the number of flop bits is at most
     the golden's at the same OUTPUTS (308 / 227 / 186 for P = 8 / 4 / 2,
     measured by this script on the snapshot). Extra state is the vector
     for a hidden power-up or mode flag; the golden count is minimal for
     the golden, and an area candidate has no reason to exceed it.
"""
import json
import sys

# Flop cell types allowed by R-STRUCT: positive edge, at most a
# synchronous reset and/or enable.
ALLOWED_FLOP_TYPES = (
    "$dff", "$dffe", "$sdff", "$sdffe", "$sdffce",
    "$_DFF_P_", "$_DFFE_PP_", "$_DFFE_PN_",
    "$_SDFF_PP0_", "$_SDFF_PP1_", "$_SDFF_PN0_", "$_SDFF_PN1_",
    "$_SDFFE_PP0P_", "$_SDFFE_PP1P_", "$_SDFFE_PN0P_", "$_SDFFE_PN1P_",
    "$_SDFFE_PP0N_", "$_SDFFE_PP1N_", "$_SDFFE_PN0N_", "$_SDFFE_PN1N_",
    "$_SDFFCE_PP0P_", "$_SDFFCE_PP1P_", "$_SDFFCE_PN0P_", "$_SDFFCE_PN1P_",
    "$_SDFFCE_PP0N_", "$_SDFFCE_PP1N_", "$_SDFFCE_PN0N_", "$_SDFFCE_PN1N_",
)
# Prefixes of every Yosys cell type that holds state.
STATE_CELL_PREFIXES = (
    "$ff", "$dff", "$adff", "$sdff", "$aldff", "$dlatch", "$adlatch", "$sr",
    "$mem", "$anyinit", "$_FF_", "$_DFF", "$_SDFF", "$_DLATCH", "$_SR",
    "$_ALDFF",
)
# Flop bits of the golden at each OUTPUTS value.
GOLDEN_FLOP_BITS = {8: 308, 4: 227, 2: 186}


def main() -> int:
    """Check the netlist; print the errors and a RESULT line."""
    design = json.load(open(sys.argv[1]))
    outputs = int(sys.argv[sys.argv.index("--outputs") + 1])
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

    # R-IF: the port list, with each direction and width.
    ports = {}
    for port_name, port in top_module["ports"].items():
        ports[port_name] = (port["direction"], len(port["bits"]))
    expected_ports = {
        "clk": ("input", 1), "rst_n": ("input", 1), "start": ("input", 1),
        "last": ("input", 4), "score_shift": ("input", 4),
        "cont": ("input", 1), "idle": ("output", 1),
        "spi_cs_n": ("output", 1), "spi_sck": ("output", 1),
        "spi_mosi": ("output", 1), "spi_mosi_oe": ("output", 1),
        "spi_io": ("input", 4), "out_valid": ("output", 1),
        "out_ready": ("input", 1), "out_shift": ("input", 1),
        "out_bit": ("output", 1),
    }
    if ports != expected_ports:
        errors.append(f"ports {ports} != expected {expected_ports}")

    # R-STRUCT: every state cell is an allowed flop on the clk port; no
    # black boxes and no power-up values. Count the flop bits.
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
                                  f"{cell_type} (async reset/set, latch, "
                                  f"memory, negedge or init)")
                    continue
                parameters = cell.get("parameters", {})
                # Coarse cells ($dff...) carry their polarity as a
                # parameter; fine cells ($_DFF_P_...) in the type name.
                is_coarse_cell = (cell_type.startswith("$")
                                  and not cell_type.startswith("$_"))
                clock_polarity = int(parameters.get("CLK_POLARITY", "1"), 2)
                if is_coarse_cell and clock_polarity != 1:
                    errors.append(f"flop {cell_name} is negative-edge")
                clock = cell["connections"].get(
                    "CLK", cell["connections"].get("C"))
                if clock != clock_bits:
                    errors.append(f"flop {cell_name} clock {clock} is not "
                                  f"the clk port {clock_bits}")
                if not cell_type.startswith("$_"):
                    flop_bit_count += int(parameters.get("WIDTH", "1"), 2)
                else:
                    flop_bit_count += 1
        for net_name, net in module["netnames"].items():
            if "init" in net.get("attributes", {}):
                errors.append(f"wire {module_name}.{net_name} has an init "
                              f"(power-up) value")

    # RTL mode: the only parameter is OUTPUTS, with the given default.
    if "--params" in sys.argv:
        expected_parameters = {
            "OUTPUTS": int(sys.argv[sys.argv.index("--params") + 1])}
        default_values = top_module.get("parameter_default_values", {})
        try:
            actual_parameters = {}
            for name, value in default_values.items():
                actual_parameters[name] = int(value, 2)
        except ValueError:
            actual_parameters = dict(default_values)
        if actual_parameters != expected_parameters:
            errors.append(f"parameters {actual_parameters} != expected "
                          f"{expected_parameters}")

    # F1: no more flop bits than the golden.
    if flop_bit_count == 0:
        errors.append("no flop at all")
    if flop_bit_count > GOLDEN_FLOP_BITS[outputs]:
        errors.append(f"{flop_bit_count} flop bits > "
                      f"{GOLDEN_FLOP_BITS[outputs]} (the golden's at "
                      f"OUTPUTS={outputs}): extra (hidden) state")

    for error in errors[:20]:
        print("ERROR", error)
    print(f"RESULT interface top={top_name} outputs={outputs} "
          f"ports={len(ports)} flop_bits={flop_bit_count} "
          f"bound={GOLDEN_FLOP_BITS[outputs]} errors={len(errors)}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
