#!/bin/bash
# SPICE hold check of the tightest hold path (ngspice). usage: run_spice.sh [pvt | mc]
#   pvt  7 corners x rising/falling data (about 30 s on 12 cores)
#   mc   Monte Carlo, 150 seeds x rising/falling: ff -40C 3.6V with local mismatch, then typical 25C 3.3V with
#        global variation and mismatch (about 15 min on 12 cores)
set -uo pipefail
source "$(dirname "$0")/../common.sh"
O="$OUT/spice"; mkdir -p "$O"
awk '/^.SUBCKT gf180mcu_fd_sc_mcu7t5v0__dffq_1 /,/^.ENDS/' "$SCL/spice/gf180mcu_fd_sc_mcu7t5v0.spice" > "$O/dffq_1.spice"
[ -s "$O/dffq_1.spice" ] || { echo "dffq_1 not found in the cell SPICE"; exit 2; }
NG="$PDK/libs.tech/ngspice"
H=(python3 -I "$HERE/spice/hold_path.py" "$O" "$NG" "$O/dffq_1.spice")
case "${1:-pvt}" in
  pvt) "${H[@]}" pvt | tee "$O/pvt.txt"; exit "${PIPESTATUS[0]}" ;;
  mc)  rc=0
       "${H[@]}" mc max_ff_n40C_3v60 150 0 | tee "$O/mc_ff_mismatch.txt"; [ "${PIPESTATUS[0]}" = 0 ] || rc=1
       "${H[@]}" mc nom_tt_025C_3v30 150 1 | tee "$O/mc_tt_global.txt"; [ "${PIPESTATUS[0]}" = 0 ] || rc=1
       exit $rc ;;
  *) echo "usage: $0 [pvt | mc]"; exit 2 ;;
esac
