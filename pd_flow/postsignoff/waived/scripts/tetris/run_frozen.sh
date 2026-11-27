#!/bin/bash
# usage: run_frozen.sh <tag> <base_edits.json> <placement_dir> [extra_file_src:dest_rel ...]
#   One frozen-placement (r32) trial: base_edits.json (the W1 configuration being tested) plus
#   MACRO_PLACEMENT_CFG = dir::macro_placement.cfg and meta.substituting_steps {Odb.ManualMacroPlacement: null,
#   Odb.ManualGlobalPlacement: Odb.ManualMacroPlacement}; the placement's macro_placement.cfg is copied to src/.
#   Runs scripts/run_trial.sh (mirror from HEAD, stock tt_tool harden), then check_frozen.py.
set -uo pipefail
TAG="$1"; BASE="$2"; PD="$3"; shift 3
WV="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/postsignoff/waived"
mkdir -p "$WV/scripts/edits"
E="$WV/scripts/edits/$TAG.json"
python3 - "$BASE" "$E" <<'PY'
import json, sys
e = json.load(open(sys.argv[1]))
e.setdefault('set', {})
e['set']['MACRO_PLACEMENT_CFG'] = 'dir::macro_placement.cfg'
e['set']['meta'] = {'version': 1, 'flow': 'Classic',
                    'substituting_steps': {'Odb.ManualMacroPlacement': None, 'Odb.ManualGlobalPlacement': 'Odb.ManualMacroPlacement'}}
json.dump(e, open(sys.argv[2], 'w'), indent=1)
PY
bash "$WV/scripts/run_trial.sh" "$TAG" "$E" "$PD/macro_placement.cfg:src/macro_placement.cfg" "$@"
python3 "$WV/scripts/tetris/check_frozen.py" "$PD" "/Users/samuelzhang/ttharden/wv_$TAG/runs/wokwi" "$WV/trials/$TAG/check_frozen.json" \
  > "$WV/trials/$TAG/check_frozen.txt" 2>&1
cat "$WV/trials/$TAG/check_frozen.txt"
