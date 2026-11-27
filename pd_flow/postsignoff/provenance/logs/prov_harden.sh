#!/bin/bash
set -uo pipefail
W=/Users/samuelzhang/ttharden/prov_head
source /Users/samuelzhang/ttsetup/env.sh
while [ "$(docker ps --format '{{.Image}}' | grep -c librelane)" -ge 2 ]; do sleep 15; done
cd "$W"
date > "$W/harden.start"
{ python tt/tt_tool.py --create-user-config --pdk gf180mcuD && python tt/tt_tool.py --pdk gf180mcuD --harden; } > "$W/harden.log" 2>&1; echo "HARDEN EXIT $?" > "$W/harden.rc"
date > "$W/harden.end"
