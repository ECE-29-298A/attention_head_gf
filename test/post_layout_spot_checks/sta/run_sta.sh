#!/bin/bash
# Extra STA checks the flow does not gate: min pulse width, min period, recovery/removal, check_setup, at all 9
# corners; a coupling-capacitance sweep (0x, 1x, 2x) as a rough crosstalk bound; and the arrival spread at the
# three decoded output pins (glitch width bound). Needs docker and the LibreLane image.
set -uo pipefail
source "$(dirname "$0")/../common.sh"
O="$OUT/sta"; rm -rf "$O"; mkdir -p "$O"
cat > "$O/inner.sh" <<IN
cd "$O"
for rc in min nom max; do for p in tt_025C_3v30 ss_125C_3v00 ff_n40C_3v60; do for crf in 0 1 2; do
  CORNER=\${rc}_\$p LIB=$SCL/lib/gf180mcu_fd_sc_mcu7t5v0__\$p.lib SPEF=$RUN/final/spef/\$rc/$TOP.\$rc.spef \
  NL=$RUN/final/nl/$TOP.nl.v SDC=$RUN/final/sdc/$TOP.sdc CRF=\$crf \
    sta -no_splash -exit $HERE/sta/sta_corner.tcl > \${rc}_\$p.crf\$crf.log 2>&1 &
done; done; done
for c in "ff_n40C_3v60 min" "tt_025C_3v30 nom" "ss_125C_3v00 max"; do set -- \$c
  LIB=$SCL/lib/gf180mcu_fd_sc_mcu7t5v0__\$1.lib SPEF=$RUN/final/spef/\$2/$TOP.\$2.spef NL=$RUN/final/nl/$TOP.nl.v \
  SDC=$RUN/final/sdc/$TOP.sdc FLOPS="$(python3 -I "$HERE/cdc/cdc_glitch.py" --state-flops "$RUN/final/nl/$TOP.nl.v")" \
    sta -no_splash -exit $HERE/sta/glitch_arrivals.tcl > glitch_\$1.log 2>&1 &
done
wait
IN
in_image "bash $O/inner.sh" || exit 2
python3 -I "$HERE/sta/summarize_sta.py" "$O" | tee "$O/summary.txt"
exit "${PIPESTATUS[0]}"
