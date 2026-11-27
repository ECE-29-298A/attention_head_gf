#!/bin/bash
# Second opinion: the classic GF180 KLayout DRC deck of the PDK installed for the flow
# (ciel gf180mcu 54435919abffb937387ec956209f9cf5fd2dfbee), run on the host KLayout with the switches its
# run_drc.py sets for `--variant=D --run_mode=deep --antenna --density` (feol, beol, offgrid, conn_drc on;
# metal_top=11K mim_option=B metal_level=5LM, i.e. gf180mcuD). run_drc.py itself needs docopt, which is not
# installed, so the three klayout calls it would make are issued directly.
# usage: [THR=n] run_pdk_deck.sh <outdir> <gds>...
set -uo pipefail
K=/Applications/klayout.app/Contents/MacOS/klayout
P=/Users/samuelzhang/ttsetup/pdk/ciel/gf180mcu/versions/54435919abffb937387ec956209f9cf5fd2dfbee/gf180mcuD/libs.tech/klayout/tech/drc
TOP=tt_um_attention_head_gf
OUT="$1"; shift; mkdir -p "$OUT"
SW="-rd topcell=$TOP -rd metal_top=11K -rd mim_option=B -rd metal_level=5LM -rd feol=true -rd beol=true -rd offgrid=true -rd conn_drc=true -rd density=false -rd split_deep=false -rd slow_via=false -rd verbose=false -rd thr=${THR:-3}"
$K -b -v
for g in "$@"; do
    b=$(basename "$g" .gds)
    for t in main antenna density; do
        case $t in main) d=$P/gf180mcu.drc;; antenna) d=$P/rule_decks/antenna.drc;; density) d=$P/rule_decks/density.drc;; esac
        s=$(date +%s)
        $K -b -r $d -rd input="$g" -rd report="$OUT/$b.$t.lyrdb" -rd run_mode=deep -rd table_name=$t $SW > "$OUT/$b.$t.log" 2>&1
        echo "$b $t rc=$? $(( $(date +%s)-s ))s"
    done
done
