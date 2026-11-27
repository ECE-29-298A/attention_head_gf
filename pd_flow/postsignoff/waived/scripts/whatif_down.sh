#!/bin/bash
# usage: whatif.sh <run_dir> <nets.txt> <out_dir> [corners]   (derived what-if slews; see whatif_down.tcl)
set -uo pipefail
RUN="$(cd "$1" && pwd)"; NETS="$2"; OUT="$3"; shift 3
CORNERS="${*:-max_ss_125C_3v00}"
WV="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/postsignoff/waived"
SCR=/Users/samuelzhang/ttharden/wv_tools/scripts
mkdir -p "$SCR" "$OUT"; OUT="$(cd "$OUT" && pwd)"
cp "$WV/scripts/whatif_down.tcl" "$SCR/whatif_down.tcl"
TMPO=/Users/samuelzhang/ttharden/wv_tools/wi_out_$$; mkdir -p "$TMPO"; cp "$NETS" "$TMPO/list.txt"
source /Users/samuelzhang/ttsetup/env.sh >/dev/null 2>&1
IMG=ghcr.io/librelane/librelane:3.0.14
PDKV=/Users/samuelzhang/ttsetup/pdk/ciel/gf180mcu/versions/54435919abffb937387ec956209f9cf5fd2dfbee
LIBD=$PDKV/gf180mcuD/libs.ref/gf180mcu_fd_sc_mcu7t5v0/lib
LOCKS="$WV/logs/locks"; mkdir -p "$LOCKS"; SLOT=""
while [ -z "$SLOT" ]; do
  for s in 1 2; do if mkdir "$LOCKS/slot$s" 2>/dev/null; then SLOT=$s; echo "whatif_down $$" > "$LOCKS/slot$s/owner"; break; fi; done
  [ -n "$SLOT" ] || sleep 5
done
trap 'rm -rf "$LOCKS/slot$SLOT"' EXIT
CMDS=""
for C in $CORNERS; do
  ENVF=$(ls "$RUN"/*-openroad-stapostpnr/$C/_env_*.tcl | head -1)
  L=$LIBD/gf180mcu_fd_sc_mcu7t5v0__ss_125C_3v00.lib
  RC=${C%%_*}; SP=$(ls "$RUN"/*-openroad-rcx/$RC/*.$RC.spef | head -1)
  RX=""; [ -n "${WI_REPORT:-}" ] && { cp "$WI_REPORT" "$TMPO/report.txt"; RX="WI_REPORT=$TMPO/report.txt"; }
  CMDS="$CMDS $RX NR_ENV=$ENVF NR_LIB=$L NR_SPEF=$SP WD_LIST=$TMPO/list.txt WD_OUT=$TMPO/down_$C.tsv openroad -exit -no_splash $SCR/whatif_down.tcl > $TMPO/down_log_$C.txt 2>&1;"
done
docker run --rm -v "$PDKV:$PDKV" -v /Users/samuelzhang/ttharden:/Users/samuelzhang/ttharden -w "$TMPO" $IMG bash -lc "$CMDS"
cp "$TMPO"/down_* "$OUT"/ && rm -rf "$TMPO"
grep -h "whatif:\|Error\|ERROR" "$OUT"/down_log_*.txt
