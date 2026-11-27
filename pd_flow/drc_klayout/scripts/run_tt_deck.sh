#!/bin/bash
# The TT precheck's gf180mcuD KLayout DRC (tt/precheck/precheck.py klayout_gf180mcuD_rule_deck), run exactly as
# precheck.py runs it, in the LibreLane 3.0.14 image (KLayout 0.30.7, Ruby 3.3; the TT rule-framework deck needs
# Ruby >= 3 and the host KLayout embeds Ruby 2.6). PDK = the one tt-gds-action@ttgf26c installs:
# open_pdks e8daeda73ca8f5814dbc0b11d1d05802251a3750 (read-only ciel copy in /Users/samuelzhang/ttharden/md_pdk_tt).
#   precheck "KLayout GF180MCU DRC": decks=all,-density,-antenna   variant=gf180mcuD run_mode=deep threads=1
#   precheck "Antenna check":        decks=antenna                 (same options)
#   extra (not in precheck):         decks=density                 (fill is added by TT after precheck)
# usage: run_tt_deck.sh <outdir> <gds>...    (space-free absolute paths under /Users/samuelzhang/ttharden)
set -uo pipefail
T=/Users/samuelzhang/ttharden
P=$T/md_pdk_tt/ciel/gf180mcu/versions/e8daeda73ca8f5814dbc0b11d1d05802251a3750/gf180mcuD
DRC=$P/libs.tech/klayout/tech/drc/gf180mcu.drc
TOP=tt_um_attention_head_gf
OUT="$1"; shift; mkdir -p "$OUT" $T/md_drc/shim
cp "/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/chip_flow_area/min_drive/scripts/drc/shim/pmap" $T/md_drc/shim/pmap
cmds="export PATH=$T/md_drc/shim:\$PATH; klayout -v; "
for g in "$@"; do
    b=$(basename "$g" .gds)
    for deck in "all,-density,-antenna" antenna density; do
        tag=main; [ "$deck" = antenna ] && tag=antenna; [ "$deck" = density ] && tag=density
        cmds+="s=\$(date +%s); klayout -b -r $DRC -rd input=$g -rd topcell=$TOP -rd variant=gf180mcuD -rd run_mode=deep -rd threads=1 -rd decks=$deck -rd report=$OUT/$b.$tag.lyrdb > $OUT/$b.$tag.log 2>&1; echo $b $tag rc=\$? \$(( \$(date +%s)-s ))s; "
    done
done
export PATH="/Applications/Docker.app/Contents/Resources/bin:$PATH"
while [ "$(docker ps --format "{{.Image}}" | grep -c librelane)" -ge 2 ]; do sleep 20; done
docker run --rm -v "$T:$T" -w "$OUT" ghcr.io/librelane/librelane:3.0.14 bash -lc "$cmds"
