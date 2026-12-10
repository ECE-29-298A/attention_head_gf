#!/bin/bash
# Structural CDC and output-glitch checks on the netlist (no tools beyond Python 3).
set -uo pipefail
source "$(dirname "$0")/../common.sh"
mkdir -p "$OUT/cdc"
python3 -I "$HERE/cdc/cdc_glitch.py" "$RUN/final/nl/$TOP.nl.v" "$SCL/lib/gf180mcu_fd_sc_mcu7t5v0__tt_025C_3v30.lib" | tee "$OUT/cdc/cdc_glitch.txt"
exit "${PIPESTATUS[0]}"
