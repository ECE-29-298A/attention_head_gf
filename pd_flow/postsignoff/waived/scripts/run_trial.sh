#!/bin/bash
# usage: run_trial.sh <tag> <edits.json> [extra_file_src:dest_rel ...]
#   Builds ~/ttharden/wv_<tag> from the repo HEAD with pd_flow/scripts/mirror_sync.sh, applies edits.json to the
#   mirror's own src/config.json (scripts/edit_config.py), copies any extra files into the mirror (dest relative
#   to the mirror root), then hardens as TT CI does. Waits for a free slot: at most 2 of this agent's
#   LibreLane containers (lock dir), and at most 3 LibreLane containers machine-wide.
#   Writes <waived>/trials/<tag>/{edits.json,config.diff,harden.log,rc,start,end} and summary.json.
set -uo pipefail
TAG="$1"; EDITS="$2"; shift 2
REPO="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf"
WV="$REPO/pd_flow/postsignoff/waived"
M="/Users/samuelzhang/ttharden/wv_$TAG"
T="$WV/trials/$TAG"
mkdir -p "$T"
cp "$EDITS" "$T/edits.json"
source /Users/samuelzhang/ttsetup/env.sh >/dev/null 2>&1

# ---- slot: at most 2 of mine (mkdir locks), at most 3 librelane containers in total ----
LOCKS="$WV/logs/locks"; mkdir -p "$LOCKS"
SLOT=""
while [ -z "$SLOT" ]; do
  for s in 1 2; do
    if mkdir "$LOCKS/slot$s" 2>/dev/null; then SLOT=$s; echo "$TAG $$" > "$LOCKS/slot$s/owner"; break; fi
  done
  [ -n "$SLOT" ] || sleep 7
done
trap 'rm -rf "$LOCKS/slot$SLOT"' EXIT
while [ "$(docker ps --format '{{.Image}}' | grep -c librelane)" -ge 3 ]; do sleep 10; done

if [ -e "$M" ]; then chmod -R u+w "$M" 2>/dev/null; rm -rf "$M"; fi
bash "$REPO/pd_flow/scripts/mirror_sync.sh" "$M" > "$T/mirror_sync.log" 2>&1 || { echo "mirror_sync failed" > "$T/rc"; exit 1; }
python3 "$WV/scripts/edit_config.py" "$M/src/config.json" "$EDITS" > "$T/config.diff" || { echo "edit failed" > "$T/rc"; exit 1; }
for spec in "$@"; do
  src="${spec%%:*}"; dst="${spec#*:}"
  mkdir -p "$(dirname "$M/$dst")"; cp "$src" "$M/$dst"; echo "copied $src -> $dst" >> "$T/config.diff"
done
cd "$M"
date -u +%FT%TZ > "$T/start"
{ python tt/tt_tool.py --create-user-config --pdk gf180mcuD && python tt/tt_tool.py --pdk gf180mcuD --harden; } > "$T/harden.log" 2>&1
echo $? > "$T/rc"
date -u +%FT%TZ > "$T/end"
python3 "$WV/scripts/collect.py" "$M/runs/wokwi" "$TAG" > "$T/summary.json" 2> "$T/collect.err"
echo "$TAG rc=$(cat "$T/rc")"
