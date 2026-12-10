#!/bin/bash
# Static IR drop and power-grid EM (OpenROAD PSM) at the ss, tt and ff libraries, with OpenSTA's default
# activity and with every net toggling every cycle (activity 1.0). Max RC parasitics. Needs docker.
set -uo pipefail
source "$(dirname "$0")/../common.sh"
O="$OUT/ir"; rm -rf "$O"; mkdir -p "$O"
cat > "$O/inner.sh" <<IN
cd "$O"
for c in "ss_125C_3v00 3.0" "tt_025C_3v30 3.3" "ff_n40C_3v60 3.6"; do set -- \$c; for act in default 1.0; do
  ODB=$RUN/final/odb/$TOP.odb LIB=$SCL/lib/gf180mcu_fd_sc_mcu7t5v0__\$1.lib SDC=$RUN/final/sdc/$TOP.sdc \
  SPEF=$RUN/final/spef/max/$TOP.max.spef VDD=\$2 ACT=\$act OUT=$O/\${1}_act\$act \
    openroad -no_splash -exit $HERE/ir/ir_em.tcl > \${1}_act\$act.log 2>&1 &
done; done; wait
IN
in_image "bash $O/inner.sh" || exit 2
python3 -I "$HERE/ir/summarize_ir_em.py" "$O" "$SCL/techlef/gf180mcu_fd_sc_mcu7t5v0__nom.tlef" | tee "$O/summary.txt"
exit "${PIPESTATUS[0]}"
