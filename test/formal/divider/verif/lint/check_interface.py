#!/usr/bin/env python3
"""Check a Yosys write_json netlist of divider.

Checks it against the interface and structure contract.

Usage: check_interface.py <design.json> [--params LD CI]
--params (RTL mode): the top module must have exactly the parameters
     LATCH_DENOMINATOR = LD and CHECK_INVALID = CI (Yosys
     parameter_default_values; run_all.sh uses it on the chparam'd design
     and, without chparam, with 1 1 to enforce the DEFAULTS of R14).
The JSON is written after
`proc -noopt; flatten; check -assert; scc; opt_clean` (the configuration
already fixed: chparam for RTL, the netlist as is for gate level).
R14 (interface): ports exactly clk, rst_n, start (in, 1), sum_in (in, 20),
     denominator (in, 12), shift (in, 1), busy, done (out, 1),
     result (out, 12). No other port.
R15 (structure): every state element is a positive-edge D flop without
     asynchronous reset/set ($dff, $dffe, $_DFF_P_, $_DFFE_PP_/PN_; the
     synchronous reset is logic in front of D), clocked by the clk port;
     no latches, memories or $anyinit; no `init` attribute on any wire; no
     black-box (non-primitive) cells after flatten. The NUMBER of flop bits
     is an implementation choice: it is reported (flop_bits=) but not
     constrained.
"""
import json
import sys

# Flop cell types allowed by R15: positive edge, no asynchronous reset
# or set.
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

    # R14: the port list, with each direction and width.
    ports = {}
    for port_name, port in top_module["ports"].items():
        ports[port_name] = (port["direction"], len(port["bits"]))
    expected_ports = {
        "clk": ("input", 1), "rst_n": ("input", 1), "start": ("input", 1),
        "sum_in": ("input", 20), "denominator": ("input", 12),
        "shift": ("input", 1), "busy": ("output", 1),
        "done": ("output", 1), "result": ("output", 12),
    }
    if ports != expected_ports:
        errors.append(f"ports {ports} != expected {expected_ports}")

    # R15: every state cell is an allowed flop on the clk port; no black
    # boxes and no power-up values. Count the flop bits.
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
                                  f"{cell_type} (async reset, latch, memory, "
                                  f"negedge or init)")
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

    # RTL mode: exactly the two parameters, with the given defaults.
    if "--params" in sys.argv:
        params_index = sys.argv.index("--params")
        expected_parameters = {
            "LATCH_DENOMINATOR": int(sys.argv[params_index + 1]),
            "CHECK_INVALID": int(sys.argv[params_index + 2]),
        }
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

    if flop_bit_count == 0:
        errors.append("no flop at all (the divider is sequential)")

    for error in errors[:20]:
        print("ERROR", error)
    # Parameters for the report: binary strings decoded to ints.
    reported_parameters = {}
    for name, value in top_module.get("parameter_default_values",
                                      {}).items():
        if set(value) <= set("01"):
            reported_parameters[name] = int(value, 2)
        else:
            reported_parameters[name] = value
    print(f"RESULT interface top={top_name} ports={sorted(ports)} "
          f"params={reported_parameters} "
          f"flop_bits={flop_bit_count} errors={len(errors)}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
