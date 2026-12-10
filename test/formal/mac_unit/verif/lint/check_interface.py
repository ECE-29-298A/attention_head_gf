#!/usr/bin/env python3
"""Check a Yosys write_json netlist of mac_unit.

Checks it against the interface and structure contract (SPEC.md R13,
R14). Adapted from the frozen divider contract's check_interface.py.

Usage: check_interface.py <design.json> --outputs P [--params P]
--outputs P: the configuration (2, 4 or 8); sel is $clog2(P) bits wide.
--params P (RTL mode): the top module must have exactly one parameter,
     OUTPUTS = P (Yosys parameter_default_values; run_all.sh uses it on
     the chparam'd design and, without chparam, with 8 to enforce the
     DEFAULT of R13: the chip instantiates OUTPUTS explicitly, the cocotb
     block test relies on the default).
The JSON is written after
`proc -noopt; flatten; check -assert; scc; opt_clean`.
R13 (interface): ports exactly clk, accum_mode, load, subtract (in, 1),
     M (in, 22), score_en (in, 1), qi, ki (in, 8), first, accum_en (in, 1),
     W (in, 8), sel (in, log2 P), v (in, 8), bit_sel (in, 3), S (out, 22),
     L (out, 12), O0 (out, 20). No other port; in particular NO reset
     input.
R14 (structure, power-up): every state element is a positive-edge D flop
     WITHOUT any asynchronous or synchronous reset/set ($dff, $dffe,
     $_DFF_P_, $_DFFE_PP_/PN_), clocked by the clk port; no latches,
     memories or $anyinit; no `init` attribute on any wire (the power-up
     state of the ring, S and L stays arbitrary, as in the golden); no
     black-box (non-primitive) cells after flatten. The NUMBER of flop
     bits is reported, not constrained.
"""
import json
import sys

# Flop cell types allowed by R14: positive edge, no reset or set.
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
    outputs = int(sys.argv[sys.argv.index("--outputs") + 1])
    select_width = {2: 1, 4: 2, 8: 3}[outputs]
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
        "clk": ("input", 1), "accum_mode": ("input", 1),
        "load": ("input", 1), "subtract": ("input", 1), "M": ("input", 22),
        "score_en": ("input", 1), "qi": ("input", 8), "ki": ("input", 8),
        "first": ("input", 1), "accum_en": ("input", 1), "W": ("input", 8),
        "sel": ("input", select_width), "v": ("input", 8),
        "bit_sel": ("input", 3),
        "S": ("output", 22), "L": ("output", 12), "O0": ("output", 20),
    }
    if ports != expected_ports:
        errors.append(f"ports {ports} != expected {expected_ports}")

    # R14: every state cell is an allowed flop on the clk port; no black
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
                                  f"{cell_type} (reset/set, latch, memory, "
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

    if flop_bit_count == 0:
        errors.append("no flop at all (mac_unit is sequential)")
    # Review fix F1 (agent 2): no state beyond the golden's 20*P + 34 bits
    # (ring, S, L). fv_spec_P pins every trace from t >= P and forces
    # >= 20*P + 34 behaviourally distinct reachable states; with at most
    # that many bits every power-up state is then equivalent to a golden
    # state, so O0 in the first P cycles cannot depend on the inputs
    # (SPEC 7 gap).
    golden_flop_bits = 20 * outputs + 34
    if flop_bit_count > golden_flop_bits:
        errors.append(f"{flop_bit_count} flop bits > {golden_flop_bits} "
                      f"(golden ring + S + L): extra (hidden power-up) "
                      f"state")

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
    print(f"RESULT interface top={top_name} outputs={outputs} "
          f"ports={len(ports)} params={reported_parameters} "
          f"flop_bits={flop_bit_count} errors={len(errors)}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
