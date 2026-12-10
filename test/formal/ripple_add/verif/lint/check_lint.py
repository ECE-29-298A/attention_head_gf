#!/usr/bin/env python3
"""Classify Verilator -Wall output for ripple_add (SPEC.md R8).

Usage: check_lint.py <verilator stderr log> <N>
Passes if there are no %Error lines and every %Warning is the single
documented waiver: UNUSEDSIGNAL on bit N of the internal carry vector c
(the dropped carry out). Any other warning, or that warning on any other
signal or bit, fails.
"""
import re
import sys

log_text = open(sys.argv[1]).read()
width = int(sys.argv[2])
# The single allowed warning: carry bit c[N] is not used.
waiver_pattern = re.compile(
    r"^%Warning-UNUSEDSIGNAL: .*Bits of signal are not used: 'c'\["
    + str(width) + r"\]$")

# Sort every Verilator message into warnings (waived or not) and errors.
warnings, errors = [], []
for message in log_text.splitlines():
    if message.startswith("%Warning"):
        warnings.append(message)
    if message.startswith("%Error") and "Exiting due to" not in message:
        errors.append(message)
waived_warnings, other_warnings = [], []
for message in warnings:
    if waiver_pattern.match(message):
        waived_warnings.append(message)
    else:
        other_warnings.append(message)

for message in other_warnings + errors:
    print("LINT", message)
print(f"RESULT lint N={width} warnings={len(warnings)} "
      f"waived={len(waived_warnings)} other={len(other_warnings)} "
      f"errors={len(errors)}")
sys.exit(1 if other_warnings or errors else 0)
