#!/bin/bash
# usage: run_harden.sh <mirror dir>   (space-free scratch mirror; runs tt_tool --harden there)
W="$1"
source /Users/samuelzhang/ttsetup/env.sh
# at most 2 LibreLane containers machine-wide
while [ "$(docker ps --format '{{.Image}}' | grep -c librelane)" -ge 2 ]; do sleep 10; done
cd "$W" || exit 99
date -u +%FT%TZ > "$W/gate_harden.start"
python tt/tt_tool.py --pdk gf180mcuD --harden > "$W/gate_harden.log" 2>&1
rc=$?
echo "$rc" > "$W/gate_harden.rc"
date -u +%FT%TZ > "$W/gate_harden.end"
echo "$(basename $W) tt_tool rc=$rc"
