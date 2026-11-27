#!/bin/bash
# Run only the flow's KLayout DRC steps (KLayout.DRC .. Checker.KLayoutDRC) of a finished harden on another GDS,
# in a new run directory of the same mirror; the source run is only read (its state after Magic.DRC is the
# initial state, with the GDS view replaced).
# usage: inflow_step.sh <mirror> <source_run_tag> <new_run_tag> <gds> <log_prefix>
set -uo pipefail
M="$1"; SRC="$2"; TAG="$3"; GDS="$4"; L="$5"
source /Users/samuelzhang/ttsetup/env.sh
cd "$M" || exit 2
ST=$(ls -d runs/$SRC/*-magic-drc | head -1)/state_out.json
[ -f "$ST" ] || { echo "no $ST"; exit 2; }
rm -rf "runs/$TAG"; mkdir -p "runs/$TAG"
/Users/samuelzhang/ttharden/kdrc_work/bin/wait_slot.sh
( while :; do
    for id in $(docker ps -q); do
      [ "$(docker inspect -f '{{.Config.WorkingDir}}' "$id" 2>/dev/null)" = "$M" ] && echo "$(date +%s) $(docker stats --no-stream --format '{{.MemUsage}}' "$id")"
    done
    sleep 1
  done ) > "$L.mem" 2>/dev/null &
SAMPLER=$!
date '+%s %F %T start' > "$L.times"
python -m librelane --docker-no-tty --dockerized --pdk-root "$PDK_ROOT" --pdk gf180mcuD \
  --run-tag "$TAG" --force-run-dir "runs/$TAG" --with-initial-state "$ST" \
  --initial-state-element-override "gds=$GDS" --from KLayout.DRC --to Checker.KLayoutDRC \
  src/config_merged.json > "$L.log" 2>&1
rc=$?
kill $SAMPLER 2>/dev/null
date '+%s %F %T end rc='$rc >> "$L.times"
echo "librelane rc=$rc"
exit $rc
