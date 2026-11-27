#!/bin/bash
# usage: s32_probe.sh <tag> <edits.json> [extra_file_src:dest_rel ...]
#   Partial run (steps 1..RepairDesignPostGPL) of a W1 configuration, to learn the step-32 netlist a frozen
#   placement must be generated from. Mirror ~/ttharden/wv_<tag> from HEAD (mirror_sync), edits applied to its own
#   src/config.json, files copied; then LibreLane --to OpenROAD.RepairDesignPostGPL (run tag s32probe).
#   Prints the step-32 DEF path and its sha256. Uses one of this agent's two container slots.
set -uo pipefail
TAG="$1"; EDITS="$2"; shift 2
REPO="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf"
WV="$REPO/pd_flow/postsignoff/waived"
M="/Users/samuelzhang/ttharden/wv_$TAG"; T="$WV/trials/$TAG"; mkdir -p "$T"; cp "$EDITS" "$T/edits.json"
source /Users/samuelzhang/ttsetup/env.sh >/dev/null 2>&1
LOCKS="$WV/logs/locks"; mkdir -p "$LOCKS"; SLOT=""
while [ -z "$SLOT" ]; do
  for s in 1 2; do if mkdir "$LOCKS/slot$s" 2>/dev/null; then SLOT=$s; echo "$TAG $$" > "$LOCKS/slot$s/owner"; break; fi; done
  [ -n "$SLOT" ] || sleep 7
done
trap 'rm -rf "$LOCKS/slot$SLOT"' EXIT
while [ "$(docker ps --format '{{.Image}}' | grep -c librelane)" -ge 3 ]; do sleep 10; done
if [ -e "$M" ]; then chmod -R u+w "$M" 2>/dev/null; rm -rf "$M"; fi
bash "$REPO/pd_flow/scripts/mirror_sync.sh" "$M" > "$T/mirror_sync.log" 2>&1 || { echo "mirror_sync failed"; exit 1; }
python3 "$WV/scripts/edit_config.py" "$M/src/config.json" "$EDITS" > "$T/config.diff" || { echo "edit failed"; exit 1; }
for spec in "$@"; do src="${spec%%:*}"; dst="${spec#*:}"; mkdir -p "$(dirname "$M/$dst")"; cp "$src" "$M/$dst"; echo "copied $src -> $dst" >> "$T/config.diff"; done
cd "$M"
python tt/tt_tool.py --create-user-config --pdk gf180mcuD > "$T/probe.log" 2>&1
# merged config exactly as tt_tool's harden writes it (project.create_merged_config)
python - <<'PY' >> "$T/probe.log" 2>&1
import sys
sys.path.insert(0, 'tt')
from config_utils import read_config, write_config, override_config
write_config(override_config(read_config('src/config'), read_config('src/user_config')), 'src/config_merged')
print('merged config written')
PY
rm -rf runs/s32probe; mkdir -p runs/s32probe
python -m librelane --pdk-root "$PDK_ROOT" --docker-no-tty --dockerized --pdk gf180mcuD \
  --run-tag s32probe --force-run-dir runs/s32probe --to OpenROAD.RepairDesignPostGPL src/config_merged.json >> "$T/probe.log" 2>&1
echo $? > "$T/rc"
D=$(ls "$M"/runs/s32probe/*-openroad-repairdesignpostgpl/*.def 2>/dev/null | head -1)
echo "$D" > "$T/s32_def"; [ -n "$D" ] && shasum -a 256 "$D" | cut -c1-16 > "$T/s32_sha16"
echo "$TAG rc=$(cat "$T/rc") s32=$D $(cat "$T/s32_sha16" 2>/dev/null)"
