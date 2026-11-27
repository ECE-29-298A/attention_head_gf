#!/bin/bash
# usage: run_mgp.sh <tag> <base_edits.json> <placement_dir> [extra_file_src:dest_rel ...]
#   One frozen-placement trial through the stock step Odb.ManualGlobalPlacement (step 33, right after
#   RepairDesignPostGPL): base_edits.json + MANUAL_GLOBAL_PLACEMENTS = the placement's manual_global_placements.json
#   (every step-32 instance, PLACED). No step is substituted or removed. Then check_mgp.py.
set -uo pipefail
TAG="$1"; BASE="$2"; PD="$3"; shift 3
WV="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/postsignoff/waived"
E="$WV/scripts/edits/$TAG.json"
python3 - "$BASE" "$PD/manual_global_placements.json" "$E" <<'PY'
import json, sys
e = json.load(open(sys.argv[1])); e.setdefault('set', {})
e['set']['MANUAL_GLOBAL_PLACEMENTS'] = json.load(open(sys.argv[2]))
json.dump(e, open(sys.argv[3], 'w'))
PY
bash "$WV/scripts/run_trial.sh" "$TAG" "$E" "$@"
python3 "$WV/scripts/tetris/check_mgp.py" "$PD" "/Users/samuelzhang/ttharden/wv_$TAG/runs/wokwi" "$WV/trials/$TAG/check_mgp.json" \
  > "$WV/trials/$TAG/check_mgp.txt" 2>&1
cat "$WV/trials/$TAG/check_mgp.txt"
