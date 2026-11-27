#!/bin/bash
# usage: net_report.sh <run_dir> <out_dir> [corners...] [-- all|vio] [-- spef|estimate|grt] [-- odb_path]
#   Runs net_report.tcl in the LibreLane image for each corner (default: the three ss corners), with the run's
#   own STAPostPNR env files (signoff SDC, libs) and the run's RCX SPEF of that corner.
#   Uses one of this agent's two container slots (same lock dir as run_trial.sh).
# env: NR_ALL=1 (all nets), NR_MODE=spef|estimate|grt, NR_ODB=<odb inside a space-free path>
set -uo pipefail
RUN="$(cd "$1" && pwd)"; OUT="$2"; shift 2
CORNERS="${*:-nom_ss_125C_3v00 min_ss_125C_3v00 max_ss_125C_3v00}"
WV="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/postsignoff/waived"
SCR=/Users/samuelzhang/ttharden/wv_tools/scripts
mkdir -p "$SCR" "$OUT"; OUT="$(cd "$OUT" && pwd)"
cp "$WV/scripts/net_report.tcl" "$SCR/net_report.tcl"
source /Users/samuelzhang/ttsetup/env.sh >/dev/null 2>&1
IMG=ghcr.io/librelane/librelane:3.0.14
PDKV=/Users/samuelzhang/ttsetup/pdk/ciel/gf180mcu/versions/54435919abffb937387ec956209f9cf5fd2dfbee
LIBD=$PDKV/gf180mcuD/libs.ref/gf180mcu_fd_sc_mcu7t5v0/lib
MODE="${NR_MODE:-spef}"; ALL="${NR_ALL:-0}"
LOCKS="$WV/logs/locks"; mkdir -p "$LOCKS"; SLOT=""
while [ -z "$SLOT" ]; do
  for s in 1 2; do if mkdir "$LOCKS/slot$s" 2>/dev/null; then SLOT=$s; echo "net_report $$" > "$LOCKS/slot$s/owner"; break; fi; done
  [ -n "$SLOT" ] || sleep 5
done
trap 'rm -rf "$LOCKS/slot$SLOT"' EXIT
# OUT may contain a space (repo path): write into a space-free scratch dir, then copy
TMPO=/Users/samuelzhang/ttharden/wv_tools/nr_out_$$; mkdir -p "$TMPO"
CMDS=""
for C in $CORNERS; do
  ENVF=$(ls "$RUN"/*-openroad-stapostpnr/$C/_env_*.tcl | head -1)
  case "$C" in *ss_125C_3v00) L=$LIBD/gf180mcu_fd_sc_mcu7t5v0__ss_125C_3v00.lib;; *tt_025C_3v30) L=$LIBD/gf180mcu_fd_sc_mcu7t5v0__tt_025C_3v30.lib;; *ff_n40C_3v60) L=$LIBD/gf180mcu_fd_sc_mcu7t5v0__ff_n40C_3v60.lib;; esac
  RC=${C%%_*}
  if [ "$MODE" = spef ]; then SP=$(ls "$RUN"/*-openroad-rcx/$RC/*.$RC.spef | head -1); else SP=$MODE; fi
  ODBX=""; [ -n "${NR_ODB:-}" ] && ODBX="NR_ODB=$NR_ODB"
  CMDS="$CMDS NR_ENV=$ENVF NR_CORNER=$C NR_LIB=$L NR_SPEF=$SP NR_ALL=$ALL $ODBX NR_OUT=$TMPO/nets_${MODE}_$C.tsv openroad -exit -no_splash $SCR/net_report.tcl > $TMPO/log_${MODE}_$C.txt 2>&1;"
done
docker run --rm -v "$PDKV:$PDKV" -v /Users/samuelzhang/ttharden:/Users/samuelzhang/ttharden -w "$TMPO" $IMG \
  bash -lc "export SCRIPTS_DIR=\$(python3 -c 'import librelane,os;print(os.path.dirname(librelane.__file__))')/scripts; $CMDS"
cp "$TMPO"/* "$OUT"/ && rm -rf "$TMPO"
grep -h "net_report:" "$OUT"/log_${MODE}_*.txt
