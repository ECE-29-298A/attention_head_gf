#!/bin/bash
# A10 of acceptance.txt: rebuild a harden on CI's amd64 LibreLane image (emulated, 4 threads, as tt-gds-action) and
# compare the layout with the arm64 build. Uses the CI-parity tools read-only:
#   pd_flow/postsignoff/ci_parity/scripts/cip_harden.sh (LIBRELANE_IMAGE_OVERRIDE + shim_ci4 docker),
#   pd_flow/postsignoff/ci_parity/scripts/cip_compare.py, pd_flow/postsignoff/flow_gate/scripts/gds_notime_sha.py.
# The new mirror is made with mirror_sync.sh at the commit the candidate's mirror records, then the candidate
# mirror's src/ (its config, minus the generated user_config.json) is copied over it, so the amd64 build gets
# exactly the candidate's inputs.
# PASS iff the timestamp-free GDS sha256 of the two builds are equal and cip_compare reports no design difference.
# usage: amd64_rebuild.sh <arm64_run_dir> <new_mirror (~/ttharden/wvv_*)> <out_dir>
set -uo pipefail
ROOT="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf"
CIP="$ROOT/pd_flow/postsignoff/ci_parity/scripts"
RUN="$(cd "${1:?arm64 run_dir}" && pwd)"; NEW="${2:?new mirror}"; OUT="${3:?out_dir}"
case "$(basename "$NEW")" in wvv_*) ;; *) echo "the new mirror must be a wvv_* scratch dir" >&2; exit 2;; esac
mkdir -p "$OUT"; OUT="$(cd "$OUT" && pwd)"
SRCM="$(cd "$RUN/../.." && pwd)"
REV=$(grep '^commit:' "$SRCM/MIRROR_SYNC.txt" | awk '{print $2}')
[ -n "$REV" ] || { echo "cannot read the commit of $SRCM" >&2; exit 2; }
bash "$ROOT/pd_flow/scripts/mirror_sync.sh" --commit "$REV" "$NEW" > "$OUT/mirror_sync.log" 2>&1 || { cat "$OUT/mirror_sync.log"; exit 2; }
rsync -a --exclude user_config.json "$SRCM/src/" "$NEW/src/"
( cd "$NEW" && git status --short ) > "$OUT/new_mirror_status.txt"
diff -r -x user_config.json -x '__pycache__' "$SRCM/src" "$NEW/src" > "$OUT/src_diff.txt" 2>&1 && echo "src/ identical to the candidate's" || { echo "src/ differs from the candidate's"; cat "$OUT/src_diff.txt"; exit 2; }
CIP_ENGINE="$CIP/shim_ci4/docker" bash "$CIP/cip_harden.sh" "$NEW" cip-librelane-amd64:3.0.14; hrc=$?
cp "$NEW/harden.image" "$NEW/harden.start" "$NEW/harden.end" "$OUT/" 2>/dev/null
[ "$hrc" = 0 ] || { echo "amd64 harden failed rc=$hrc"; exit 1; }
python3 "$CIP/cip_compare.py" "$RUN" "$NEW/runs/wokwi" --json "$OUT/cip_compare.json" --label-a arm64 --label-b amd64 > "$OUT/cip_compare.txt" 2>&1; crc=$?
TOP=tt_um_attention_head_gf
A=$(python3 "$ROOT/pd_flow/postsignoff/flow_gate/scripts/gds_notime_sha.py" "$RUN/final/gds/$TOP.gds" 2>/dev/null | awk '{print $1}')
B=$(python3 "$ROOT/pd_flow/postsignoff/flow_gate/scripts/gds_notime_sha.py" "$NEW/runs/wokwi/final/gds/$TOP.gds" 2>/dev/null | awk '{print $1}')
echo "arm64 GDS (timestamp-free) $A" | tee "$OUT/gds_notime.txt"; echo "amd64 GDS (timestamp-free) $B" | tee -a "$OUT/gds_notime.txt"
tail -15 "$OUT/cip_compare.txt"
if [ -n "$A" ] && [ "$A" = "$B" ] && [ "$crc" = 0 ]; then echo "PASS: identical layout on amd64"; exit 0; fi
echo "FAIL: layouts differ or compare reported differences (cip_compare rc=$crc)"; exit 1
