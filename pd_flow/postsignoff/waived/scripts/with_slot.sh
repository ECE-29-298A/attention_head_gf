#!/bin/bash
# usage: with_slot.sh <label> <command> [args...]
#   Runs one command that starts a LibreLane-image container (net report, precheck, EQY, what-if) inside one of
#   this agent's two container slots (logs/locks/slot1|slot2, shared with run_trial.sh and s32_probe.sh), so this
#   agent never has more than 2 containers at once.
set -uo pipefail
L="$1"; shift
LOCKS="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/postsignoff/waived/logs/locks"; mkdir -p "$LOCKS"; SLOT=""
while [ -z "$SLOT" ]; do
  for s in 1 2; do if mkdir "$LOCKS/slot$s" 2>/dev/null; then SLOT=$s; echo "$L $$" > "$LOCKS/slot$s/owner"; break; fi; done
  [ -n "$SLOT" ] || sleep 5
done
trap 'rm -rf "$LOCKS/slot$SLOT"' EXIT
"$@"
