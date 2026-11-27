#!/bin/bash
# Signoff-path probe (stage 2). Re-runs ONE finished step of a reference harden with LibreLane's own single-step runner
# (python3 -m librelane.steps run), on the reference's own inputs (its step config.json + state_in.json), with an
# optional overlay of config keys copied verbatim from a candidate step's config.json. Comparing the outputs of
#   (a) the plain re-run (reproduction control) and
#   (b) the re-run with the candidate's keys
# on the SAME layout shows whether those keys can reach what that step measures. Inputs are read-only.
#
# usage: step_probe.sh <ref_step_dir> <out_dir_must_not_exist> [cand_step_dir KEY1,KEY2,...]
#   The overlay takes KEYn's value from <cand_step_dir>/config.json (exactly, including file paths).
# One LibreLane container (ghcr.io/librelane/librelane:3.0.14, arm64); waits while another wvv_ container runs.
set -uo pipefail
REFSTEP="$(cd "${1:?ref_step_dir}" && pwd)"; OUT="${2:?out_dir}"; CAND="${3:-}"; KEYS="${4:-}"
[ -e "$OUT" ] && { echo "out dir exists: $OUT" >&2; exit 2; }
case "$OUT" in /Users/samuelzhang/ttharden/wvv_*) ;; *) echo "out dir must be ~/ttharden/wvv_*" >&2; exit 2;; esac
mkdir -p "$OUT"
IMG=ghcr.io/librelane/librelane:3.0.14
PDKV=/Users/samuelzhang/ttsetup/pdk/ciel/gf180mcu/versions/54435919abffb937387ec956209f9cf5fd2dfbee
python3 - "$REFSTEP" "$OUT" "$CAND" "$KEYS" <<'PY'
import json, sys, os
ref, out, cand, keys = sys.argv[1:5]
c = json.load(open(os.path.join(ref, 'config.json')))
ov = {}
if cand:
    cc = json.load(open(os.path.join(cand, 'config.json')))
    for k in [x for x in keys.split(',') if x]:
        if k not in cc:
            sys.exit(f'{k} not in {cand}/config.json')
        ov[k] = cc[k]
        c[k] = cc[k]
json.dump(c, open(os.path.join(out, 'probe_config.json'), 'w'), indent=1)
json.dump({'ref_step': ref, 'cand_step': cand, 'overlay': ov, 'step_id': c['meta']['step']}, open(os.path.join(out, 'PROBE.json'), 'w'), indent=1)
print('step', c['meta']['step'], 'overlay keys', list(ov))
PY
[ $? -eq 0 ] || exit 2
SID=$(python3 -c "import json,sys;print(json.load(open(sys.argv[1]))['step_id'])" "$OUT/PROBE.json")
export PATH="/Applications/Docker.app/Contents/Resources/bin:$PATH"
while [ "$(docker ps --format '{{.Names}}' | grep -c '^wvv_')" -ge 1 ]; do sleep 10; done
docker run --rm --name "wvv_probe_$$" -v "$PDKV:$PDKV:ro" -v /Users/samuelzhang/ttharden:/Users/samuelzhang/ttharden:ro \
  -v "$OUT:$OUT" -e PDK_ROOT="$PDKV" "$IMG" bash -lc \
  "cd $OUT && python3 -m librelane.steps run -c $OUT/probe_config.json -i $REFSTEP/state_in.json -o $OUT/step --id $SID --pdk-root $PDKV" \
  > "$OUT/probe.console.log" 2>&1
rc=$?
echo "rc=$rc" > "$OUT/RC"
echo "probe $SID rc=$rc -> $OUT"
exit $rc
