#!/bin/bash
# Harden a space-free mirror the way TT CI does (tt_tool.py --create-user-config, then --harden), after waiting
# for a LibreLane container slot. Samples the harden container's memory with docker stats every ~3 s.
# usage: harden.sh <mirror_dir> <log_prefix>
set -uo pipefail
M="$1"; L="$2"
source /Users/samuelzhang/ttsetup/env.sh
/Users/samuelzhang/ttharden/kdrc_work/bin/wait_slot.sh
cd "$M" || exit 2
date '+%s %F %T start' > "$L.times"
python tt/tt_tool.py --create-user-config --pdk gf180mcuD > "$L.create_user_config.log" 2>&1 || { echo "create-user-config failed"; exit 2; }
( while :; do
    for id in $(docker ps -q); do
      if [ "$(docker inspect -f '{{.Config.WorkingDir}}' "$id" 2>/dev/null)" = "$M" ]; then
        echo "$(date +%s) $(docker stats --no-stream --format '{{.MemUsage}}' "$id")"
      fi
    done
    sleep 2
  done ) > "$L.mem" 2>/dev/null &
SAMPLER=$!
python tt/tt_tool.py --pdk gf180mcuD --harden > "$L.harden.log" 2>&1
rc=$?
kill $SAMPLER 2>/dev/null
date '+%s %F %T end rc='$rc >> "$L.times"
echo "harden rc=$rc"
exit $rc
