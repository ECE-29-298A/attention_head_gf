#!/bin/bash
# final_signoff.sh <repo> <tag> <evidence_dir> [slew_band]
# Environment: REV=<commit>; SKIP_DONE=1 (resume); FANOUT_BAND=<n> (gate's --fanout-band);
#   EXPECT=<run dir> (a rehearsal run: the arm64 and amd64 layouts must equal it, view by view).
# Orchestrator's full acceptance of the repo's HEAD commit (or REV=<commit>), from a clean checkout:
#   1 mirror_sync + harden on arm64 (the image local builds use)     -> ~/ttharden/orch_<tag>_arm64
#   2 TT precheck on that run, 3 signoff gate (bound to the precheck; optional slew band, default the gate's)
#   4 chip equivalence against the mirror's src/ and its negative control
#   5 TT gate-level test on the run's powered netlist (CI's steps, cocotb 2.1.0)
#   6 mirror_sync + harden on CI's amd64 image (emulated, 4 threads) -> ~/ttharden/orch_<tag>_amd64, gate, layout compare
# Every step's exit status goes to <evidence_dir>/SUMMARY. Nothing is written to the repo except <evidence_dir>.
set -uo pipefail
REPO="$1"; TAG="$2"; EV="$3"; BAND="${4:-}"
T=$HOME/ttharden; A=$T/orch_${TAG}_arm64; X=$T/orch_${TAG}_amd64
# SKIP_DONE=1: resume, keeping an arm64 harden that ended with rc=0, an amd64 harden already started and a finished precheck.
mkdir -p "$EV"; EV="$(cd "$EV" && pwd)"; S="$EV/SUMMARY"; [ -n "${SKIP_DONE:-}" ] || : > "$S"
done_arm() { [ -n "${SKIP_DONE:-}" ] && grep -q "^rc=0" "$A/harden.end" 2>/dev/null; }
done_x()   { [ -n "${SKIP_DONE:-}" ] && [ -f "$X/harden.start" ]; }
done_pre() { [ -n "${SKIP_DONE:-}" ] && [ -f "$EV/tt_precheck/results.xml" ]; }
note() { echo "$*" | tee -a "$S"; }
SYNC=(bash "$REPO/pd_flow/scripts/mirror_sync.sh"); [ -n "${REV:-}" ] && SYNC+=(--commit "$REV")
GATE=(python3 -I "$REPO/pd_flow/scripts/signoff_gate.py"); BANDARG=(); [ -n "$BAND" ] && BANDARG=(--slew-band "$BAND")
[ -n "${FANOUT_BAND:-}" ] && BANDARG+=(--fanout-band "$FANOUT_BAND")
TOP=tt_um_attention_head_gf

done_arm || "${SYNC[@]}" "$A" > "$EV/mirror_sync_arm64.log" 2>&1 || { note "mirror_sync arm64 FAILED"; exit 2; }
# amd64 build in parallel with the arm64 one (cip_harden waits while 2 LibreLane containers are running)
done_x || ( "${SYNC[@]}" "$X" > "$EV/mirror_sync_amd64.log" 2>&1 \
  && CIP_ENGINE=$T/orch_tools/shim_ci4/docker bash $T/orch_tools/cip_harden.sh "$X" cip-librelane-amd64:3.0.14; echo "$?" > "$EV/amd64.rc" ) &
done_arm || { bash $T/orch_tools/cip_harden.sh "$A" ghcr.io/librelane/librelane:3.0.14; note "harden arm64 rc=$?"; }
R=$A/runs/wokwi
done_arm || note "commit_id arm64: $(tr -d '\n ' < "$R/final/commit_id.json" 2>/dev/null)"

done_pre || { bash "$REPO/pd_flow/scripts/tt_precheck.sh" "$R" "$EV/tt_precheck" > "$EV/tt_precheck.console.log" 2>&1; note "tt_precheck rc=$?"; }
"${GATE[@]}" "$R" --precheck "$EV/tt_precheck" ${BANDARG[@]+"${BANDARG[@]}"} > "$EV/gate_arm64.txt" 2>&1; note "gate arm64 rc=$? ($(tail -1 "$EV/gate_arm64.txt"))"

bash "$REPO/pd_flow/final_assembly/eqy_chip/run_chip_equiv.sh" "$R" "$EV/eqy_chip" "$A/src" > "$EV/eqy_chip.console.log" 2>&1; note "chip EQY rc=$? ($(grep -h -E 'RESULT|PASS|FAIL' "$EV/eqy_chip.console.log" | tail -1))"
NEGCTL=1 bash "$REPO/pd_flow/final_assembly/eqy_chip/run_chip_equiv.sh" "$R" "$EV/eqy_chip_negctl" "$A/src" > "$EV/eqy_chip_negctl.console.log" 2>&1; note "chip EQY negative control rc=$? (must be non-zero; $(grep -h -E 'RESULT|PASS|FAIL' "$EV/eqy_chip_negctl.console.log" | tail -1))"

G=$T/orch_${TAG}_glt; rm -rf "$G"; mkdir -p "$G"; cp -R "$A/test" "$A/src" "$A/python" "$G/"
VENV=$T/orch_tools/venv_ci bash "$REPO/pd_flow/postsignoff/gl_test/sim/tools/glt_ci_gl.sh" "$G" "$R/final/pnl/$TOP.pnl.v" > "$EV/gl_test.log" 2>&1; note "gate-level test rc=$? ($(grep -h 'TESTS=' "$EV/gl_test.log" | tail -1 | tr -s ' ' | cut -c1-60))"

while [ ! -f "$EV/amd64.rc" ]; do sleep 15; done; note "harden amd64 rc=$(cat "$EV/amd64.rc" 2>/dev/null)"
RX=$X/runs/wokwi
"${GATE[@]}" "$RX" ${BANDARG[@]+"${BANDARG[@]}"} > "$EV/gate_amd64.txt" 2>&1; note "gate amd64 (no precheck) rc=$? ($(tail -1 "$EV/gate_amd64.txt"))"
{
  for f in final/nl/$TOP.nl.v final/pnl/$TOP.pnl.v final/def/$TOP.def final/odb/$TOP.odb; do
    a=$(shasum -a 256 "$R/$f" | cut -c1-16); x=$(shasum -a 256 "$RX/$f" 2>/dev/null | cut -c1-16)
    echo "$f arm64=$a amd64=$x $([ "$a" = "$x" ] && echo SAME || echo DIFFERENT)"
  done
  python3 -I "$REPO/pd_flow/postsignoff/flow_gate/scripts/gds_notime_sha.py" "$R/final/gds/$TOP.gds" "$RX/final/gds/$TOP.gds"
  shasum -a 256 "$R/final/gds/$TOP.gds"
  python3 -I - "$R/final/metrics.json" "$RX/final/metrics.json" <<'PY'
import json, sys
a, b = (json.load(open(p)) for p in sys.argv[1:3])
diff = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
print(f'metrics: {len(a)} keys arm64, {len(b)} keys amd64, {len(diff)} differ: {diff[:6]}')
keys = ['design__instance__area__stdcell', 'design__max_slew_violation__count', 'design__max_cap_violation__count',
        'design__max_fanout_violation__count', 'timing__setup__ws', 'timing__hold__ws', 'klayout__drc_error__count']
for k in keys: print(f'  {k} = {a.get(k)}')
PY
} > "$EV/layout_compare.txt" 2>&1
cat "$EV/layout_compare.txt" >> "$S"
if [ -n "${EXPECT:-}" ]; then
  # the commit must be the rehearsed text: every layout view equal to the rehearsal run's, on both architectures
  bash "$T/orch_tools/expect_compare.sh" "$REPO" "$EXPECT" "$R" "$RX" > "$EV/expect_compare.txt" 2>&1
  note "identity with the rehearsal rc=$? ($(grep -c ' SAME$' "$EV/expect_compare.txt") views SAME, $(grep -c ' DIFFERENT$' "$EV/expect_compare.txt") DIFFERENT; expected run $EXPECT)"
fi
echo "FINAL_SIGNOFF done"; cat "$S"
