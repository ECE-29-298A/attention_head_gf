#!/bin/bash
# Stage 3 negative controls of the MANUAL_GLOBAL_PLACEMENTS handoff: re-runs ONE finished Odb.ManualGlobalPlacement
# step with LibreLane's own single-step runner (python3 -m librelane.steps run) on that step's own inputs (its
# config.json + state_in.json), with MANUAL_GLOBAL_PLACEMENTS replaced by the dict in <dict.json>. Inputs read-only.
# usage: mgp_probe.sh <step33_dir> <out_dir_must_not_exist> <dict.json>
# One LibreLane container (ghcr.io/librelane/librelane:3.0.14, arm64); waits while another wvv_ container runs.
set -uo pipefail
STEP="$(cd "${1:?step_dir}" && pwd)"; OUT="${2:?out_dir}"; DICT="${3:?dict.json}"
[ -e "$OUT" ] && { echo "out dir exists: $OUT" >&2; exit 2; }
case "$OUT" in /Users/samuelzhang/ttharden/wvv_*) ;; *) echo "out dir must be ~/ttharden/wvv_*" >&2; exit 2;; esac
mkdir -p "$OUT"
IMG=ghcr.io/librelane/librelane:3.0.14
PDKV=/Users/samuelzhang/ttsetup/pdk/ciel/gf180mcu/versions/54435919abffb937387ec956209f9cf5fd2dfbee
python3 - "$STEP" "$OUT" "$DICT" <<'PY' || exit 2
import json, sys, os
step, out, dj = sys.argv[1:4]
c = json.load(open(os.path.join(step, 'config.json')))
assert c['meta']['step'] == 'Odb.ManualGlobalPlacement', c['meta']['step']
c['MANUAL_GLOBAL_PLACEMENTS'] = json.load(open(dj))
json.dump(c, open(os.path.join(out, 'probe_config.json'), 'w'), indent=1)
print('entries', len(c['MANUAL_GLOBAL_PLACEMENTS']))
PY
export PATH="/Applications/Docker.app/Contents/Resources/bin:$PATH"
while [ "$(docker ps --format '{{.Names}}' | grep -c '^wvv_')" -ge 1 ]; do sleep 5; done
docker run --rm --name "wvv_mgp_$$" -v "$PDKV:$PDKV:ro" -v /Users/samuelzhang/ttharden:/Users/samuelzhang/ttharden:ro \
  -v "$OUT:$OUT" -e PDK_ROOT="$PDKV" "$IMG" bash -lc \
  "cd $OUT && python3 -m librelane.steps run -c $OUT/probe_config.json -i $STEP/state_in.json -o $OUT/step --id Odb.ManualGlobalPlacement --pdk-root $PDKV" \
  > "$OUT/probe.console.log" 2>&1
rc=$?
echo "rc=$rc" > "$OUT/RC"
echo "mgp probe rc=$rc -> $OUT"
exit $rc
