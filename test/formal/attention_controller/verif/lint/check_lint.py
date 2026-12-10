#!/usr/bin/env python3
"""Classify Verilator -Wall output for attention_controller.

SPEC.md R-LINT. Copied from the frozen mac_unit contract
(lint/check_lint.py, itself the divider copy); only the port list and this
text differ.

Usage: check_lint.py <verilator stderr log> <dut file> [--gate]
RTL mode: every %Warning fails, with one waiver class: UNUSEDSIGNAL ("not
used" or "not driven, nor used", i.e. a dangling net) on a signal that is
NOT a port (unused internal bits are removed by synthesis and cannot change
behaviour; the golden has two: ripple_add's dropped carry out
'c'[N] and the divider's subtractor borrow 'difference'[12], both in the
frozen submodules). An unused PORT bit is never waived. Waived lines are
listed (status pass-with-waiver).
Gate mode (--gate): the DUT file is the netlist followed by the PDK cell
models, separated by the marker line written by gate/extract_cells.py.
Warnings located after the marker are in the unmodified PDK models and are
listed but not counted; DECLFILENAME is a packaging artefact. The same
internal-UNUSEDSIGNAL waiver applies. Any other warning in the netlist, and
any %Error, fails.
"""
import re
import sys

# Marker line between the netlist and the PDK cell models in a gate-level
# DUT file (written by gate/extract_cells.py).
END_OF_NETLIST_MARKER = "// ==== end of netlist; PDK cell models follow ===="
# Ports of the DUT: an unused port bit is never waived.
PORTS = {
    "clk", "rst_n", "start", "last", "score_shift", "cont", "idle",
    "spi_cs_n", "spi_sck", "spi_mosi", "spi_mosi_oe", "spi_io", "out_valid",
    "out_ready", "out_shift", "out_bit",
}

# "%Warning-CODE: file:line:" or "%Error-CODE: file:line:".
LOCATION_PATTERN = re.compile(r"^%(Warning|Error)(-[A-Z_0-9]+)?: [^:]*:(\d+):")
# An UNUSEDSIGNAL warning; group 1 is the signal name.
UNUSED_SIGNAL_PATTERN = re.compile(
    r"^%Warning-UNUSEDSIGNAL: [^:]*:\d+:\d+: "
    r"(?:Bits of signal are|Signal is) not (?:driven, nor )?used: '([^']+)'")

log_path, dut_path = sys.argv[1], sys.argv[2]
gate_mode = "--gate" in sys.argv[3:]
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
        print("RESULT lint warnings=0 netlist=0 library=0 waived=0 errors=1")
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
    unused_signal = UNUSED_SIGNAL_PATTERN.match(message.strip())
    if gate_mode and source_line > marker_line_number:
        library_warnings.append(message)
    elif gate_mode and message.startswith("%Warning-DECLFILENAME"):
        library_warnings.append(message)
    elif unused_signal and unused_signal.group(1) not in PORTS:
        waived_warnings.append(message)
    else:
        netlist_warnings.append(message)

for message in netlist_warnings + errors:
    print("LINT", message)
for message in library_warnings:
    print("LIBRARY (not counted)", message)
for message in waived_warnings:
    print("WAIVED (unused internal signal)", message)
warning_count = (len(netlist_warnings) + len(library_warnings)
                 + len(waived_warnings))
print(f"RESULT lint mode={'gate' if gate_mode else 'rtl'} "
      f"warnings={warning_count} "
      f"netlist={len(netlist_warnings)} library={len(library_warnings)} "
      f"waived={len(waived_warnings)} errors={len(errors)}")
sys.exit(1 if netlist_warnings or errors else 0)
