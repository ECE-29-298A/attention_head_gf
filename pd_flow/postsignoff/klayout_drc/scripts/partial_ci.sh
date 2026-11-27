#!/bin/bash
# Partial LibreLane run (--from/--to) of a finished harden in <mirror>, in the same restricted container as
# ci_viability.sh: only <mirror> and the flow PDK (ciel gf180mcu 54435919, read-only) mounted, no network.
# The source run runs/wokwi is only read: its <state_step> state_out.json is the initial state of runs/<tag>.
# usage: partial_ci.sh <mirror> <image> <platform> <tag> <from> <to> <state_step_dir_glob> <log> [librelane args]
set -uo pipefail
M=$1; IMAGE=$2; PLAT=$3; TAG=$4; FROM=$5; TO=$6; ST=$7; LOG=$8; shift 8
V=54435919abffb937387ec956209f9cf5fd2dfbee
PDKV=/Users/samuelzhang/ttsetup/pdk/ciel/gf180mcu/versions/$V
source /Users/samuelzhang/ttsetup/env.sh
cd "$M" || exit 2
STATE=$(ls -d runs/wokwi/$ST | head -1)/state_out.json
[ -f "$STATE" ] || { echo "no $STATE"; exit 2; }
rm -rf "runs/$TAG"; mkdir -p "runs/$TAG"
/Users/samuelzhang/ttharden/kdrc_work/bin/wait_slot.sh
date '+%s %F %T start' > "$LOG.times"
docker run --rm --platform "$PLAT" --name "kdrc_$TAG" --network none \
  -v "$M:$M" -w "$M" -v "$PDKV:/pdkroot/ciel/gf180mcu/versions/$V:ro" -e PDK_ROOT=/pdkroot \
  "$IMAGE" sh -c 'echo "uname -m: $(uname -m)"; python3 -m librelane "$@"; rc=$?
    echo "cgroup memory.peak $(cat /sys/fs/cgroup/memory.peak)"; exit $rc' sh \
  --pdk-root /pdkroot --pdk gf180mcuD --run-tag "$TAG" --force-run-dir "runs/$TAG" --with-initial-state "$STATE" \
  --from "$FROM" --to "$TO" --hide-progress-bar "$@" src/config_merged.json > "$LOG.log" 2>&1
rc=$?
date '+%s %F %T end rc='$rc >> "$LOG.times"
echo "rc=$rc"
exit $rc
