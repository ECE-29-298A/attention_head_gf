#!/bin/bash
# usage: run_rehearsal.sh <tag> <patch> [arm64|amd64]
#   Rehearsal of a proposal from its exact patch text: ~/ttharden/wv_<tag> is made from the repo HEAD with
#   pd_flow/scripts/mirror_sync.sh (clean commit, no --allow-dirty), the patch is applied there with git apply
#   (the repo itself is not touched), and the mirror is hardened as TT CI does:
#     arm64  tt_tool.py --create-user-config, then tt_tool.py --harden (the LibreLane 3.0.14 image of this machine)
#     amd64  pd_flow/postsignoff/ci_parity/scripts/cip_harden.sh with CI's amd64 image cip-librelane-amd64:3.0.14
#            and the shim_ci4 docker shim (--platform linux/amd64, 4 threads), as tt-gds-action runs it
#   Takes one of this agent's 2 slots (logs/locks). Writes trials/<tag>/{patch.sha256,apply.txt,harden.log,rc,
#   start,end,summary.json} (amd64 also harden.image).
set -uo pipefail
TAG="$1"; PATCH="$(cd "$(dirname "$2")" && pwd)/$(basename "$2")"; MODE="${3:-arm64}"
REPO="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf"
WV="$REPO/pd_flow/postsignoff/waived"
M="/Users/samuelzhang/ttharden/wv_$TAG"
T="$WV/trials/$TAG"
mkdir -p "$T"
source /Users/samuelzhang/ttsetup/env.sh >/dev/null 2>&1
LOCKS="$WV/logs/locks"; mkdir -p "$LOCKS"; SLOT=""
while [ -z "$SLOT" ]; do
  for s in 1 2; do
    if mkdir "$LOCKS/slot$s" 2>/dev/null; then SLOT=$s; echo "$TAG $$" > "$LOCKS/slot$s/owner"; break; fi
  done
  [ -n "$SLOT" ] || sleep 7
done
trap 'rm -rf "$LOCKS/slot$SLOT"' EXIT
if [ -e "$M" ]; then chmod -R u+w "$M" 2>/dev/null; rm -rf "$M"; fi
bash "$REPO/pd_flow/scripts/mirror_sync.sh" "$M" > "$T/mirror_sync.log" 2>&1 || { echo "mirror_sync failed" > "$T/rc"; exit 1; }
shasum -a 256 "$PATCH" > "$T/patch.sha256"
{ echo "mirror HEAD $(git -C "$M" rev-parse HEAD)"; git -C "$M" status --porcelain | sed 's/^/before: /'
  git -C "$M" apply --check "$PATCH" && git -C "$M" apply "$PATCH" && echo "git apply: OK"
  git -C "$M" status --porcelain | sed 's/^/after: /'
  ( cd "$M" && shasum -a 256 src/config.json src/w1_pnr.sdc src/w1_signoff.sdc ); } > "$T/apply.txt" 2>&1
grep -q "git apply: OK" "$T/apply.txt" || { echo "apply failed" > "$T/rc"; exit 1; }
date -u +%FT%TZ > "$T/start"
if [ "$MODE" = amd64 ]; then
  CIP_ENGINE="$REPO/pd_flow/postsignoff/ci_parity/scripts/shim_ci4/docker" \
    bash "$REPO/pd_flow/postsignoff/ci_parity/scripts/cip_harden.sh" "$M" cip-librelane-amd64:3.0.14 > "$T/cip.out" 2>&1
  echo $? > "$T/rc"; cp "$M/harden.log" "$T/harden.log"; cp "$M/harden.image" "$T/harden.image"
else
  cd "$M"
  while [ "$(docker ps --format '{{.Image}}' | grep -c librelane)" -ge 3 ]; do sleep 10; done
  { python tt/tt_tool.py --create-user-config --pdk gf180mcuD && python tt/tt_tool.py --pdk gf180mcuD --harden; } > "$T/harden.log" 2>&1
  echo $? > "$T/rc"
fi
date -u +%FT%TZ > "$T/end"
python3 "$WV/scripts/collect.py" "$M/runs/wokwi" "$TAG" > "$T/summary.json" 2> "$T/collect.err"
echo "$TAG rc=$(cat "$T/rc")"
