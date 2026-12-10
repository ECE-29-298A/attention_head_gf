#!/usr/bin/env python3
"""Classify Verilator -Wall output for exp_lut (SPEC.md R15).

Usage: check_lint.py <verilator stderr log> <dut file> [--gate]
                     [--registered N]
RTL mode: passes only with no %Warning and no %Error (no waivers).
Gate mode (--gate): the DUT file is the netlist followed by the PDK cell
models, separated by the marker line written by gate/extract_cells.py.
Warnings located after the marker are in the unmodified PDK models
(BLKSEQ, IMPLICIT, UNDRIVEN in the flop UDP wrappers); they are listed but
not counted, because the netlist under test does not contain them.
DECLFILENAME on the netlist module is a packaging artefact (the models are
in the same file) and is also not counted. One port waiver, gate mode with
--registered 0 only: UNUSEDSIGNAL on exactly the input ports `clk` and
`rst_n`. A REGISTERED = 0 netlist has no state, so these required ports
(R13) are unconnected inside it; the RTL suppresses the same warning with
its `_unused` wire, which synthesis removes. Any other warning located in
the netlist, and any %Error, fails.
"""
import re
import sys

# Marker line between the netlist and the PDK cell models in a gate-level
# DUT file (written by gate/extract_cells.py).
END_OF_NETLIST_MARKER = "// ==== end of netlist; PDK cell models follow ===="
# "%Warning-CODE: file:line:" or "%Error-CODE: file:line:".
LOCATION_PATTERN = re.compile(r"^%(Warning|Error)(-[A-Z_0-9]+)?: [^:]*:(\d+):")
# The one port waiver: clk or rst_n unused in a REGISTERED = 0 netlist.
PORT_WAIVER_PATTERN = re.compile(
    r"^%Warning-UNUSEDSIGNAL: [^:]*:\d+:\d+: "
    r"Signal is not used: '(clk|rst_n)'$")

log_path, dut_path = sys.argv[1], sys.argv[2]
gate_mode = "--gate" in sys.argv[3:]
registered = None
if "--registered" in sys.argv:
    registered = int(sys.argv[sys.argv.index("--registered") + 1])
log_text = open(log_path).read()

# In gate mode, find the line number of the end-of-netlist marker.
marker_line_number = None
if gate_mode:
    for line_number, dut_line in enumerate(open(dut_path), 1):
        if dut_line.rstrip() == END_OF_NETLIST_MARKER:
            marker_line_number = line_number
            break
    if marker_line_number is None:
        print("LINT gate mode but no end-of-netlist marker in the DUT file")
        print("RESULT lint warnings=0 netlist=0 library=0 port_waived=0 "
              "errors=1")
        sys.exit(1)

# Sort every Verilator message into one of four lists.
netlist_warnings, library_warnings, waived_warnings, errors = [], [], [], []
for message in log_text.splitlines():
    if not message.startswith("%"):
        continue
    if message.startswith("%Error"):
        if "Exiting due to" not in message:
            errors.append(message)
        continue
    if not message.startswith("%Warning"):
        continue
    location = LOCATION_PATTERN.match(message)
    source_line = int(location.group(3)) if location else 0
    if gate_mode and source_line > marker_line_number:
        library_warnings.append(message)
    elif gate_mode and message.startswith("%Warning-DECLFILENAME"):
        library_warnings.append(message)
    elif (gate_mode and registered == 0
          and PORT_WAIVER_PATTERN.match(message.strip())):
        waived_warnings.append(message)
    else:
        netlist_warnings.append(message)

for message in netlist_warnings + errors:
    print("LINT", message)
for message in library_warnings:
    print("LIBRARY (not counted)", message)
for message in waived_warnings:
    print("PORT WAIVER (REGISTERED=0 netlist, unused clk/rst_n)", message)
warning_count = (len(netlist_warnings) + len(library_warnings)
                 + len(waived_warnings))
print(f"RESULT lint mode={'gate' if gate_mode else 'rtl'} "
      f"warnings={warning_count} "
      f"netlist={len(netlist_warnings)} library={len(library_warnings)} "
      f"port_waived={len(waived_warnings)} errors={len(errors)}")
sys.exit(1 if netlist_warnings or errors else 0)
