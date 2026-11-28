#!/bin/bash
# final_signoff.sh <repo> <tag> <evidence_dir> [slew_band]
# Orchestrator's full acceptance of one commit of the repo, from clean checkouts, on both architectures.
#
# Environment:
#   EXPECT=<run dir> | none  required. A reference run: both builds must equal it view by view, metrics included
#                            (expect_compare.sh). "none" leaves that step out on purpose, for a layout that is
#                            meant to be new; the verdict line then says so, and the placement hand-off check and
#                            the verifier's checks have to be run on the new layout separately.
#   EXPECT_GDS_NOTIME=<sha256>, EXPECT_NL_SHA256=<sha256>
#                            required with a reference run: its timestamp-free GDS hash and the sha256 of its
#                            final/nl netlist, taken from the record and not from the run directory. The run
#                            given as EXPECT must have them, or it is not the reference. For the signed-off
#                            layout (pd_flow/REPORT.md section 10):
#                              EXPECT_GDS_NOTIME=2b6f65fe97a2d3d605ad4be2b0fad8c562ce16c7e7589f6fba4c4ea06cb043bf
#                              EXPECT_NL_SHA256=faee98438c14315d803dff2ecba02a2334196062012615b4800b8f57366a7fb5
#   REV=<commit>             the commit to build (default: the repo's HEAD). It may be one without pd_flow/.
#   SKIP_DONE=1              resume: keep an arm64 harden that ended with rc=0, an amd64 harden already started
#                            and a finished arm64 precheck. Kept builds still get every check below. Without it,
#                            <tag> must be new (no ~/ttharden/orch_<tag>_* directory) and <evidence_dir> empty.
#   AMD64_WAIT_MIN=<n>       how long to wait for the amd64 harden to end before the step fails (default 120)
#   FANOUT_BAND=<n>          the gate's --fanout-band;  [slew_band] is its --slew-band (defaults: the gate's, 0)
#   ALLOW_DIRTY_TOOLS=1      only for working on these scripts: the tool checks are recorded but do not fail,
#                            and the verdict line says that the tools were not pinned
#
# Steps (each one's result goes to <evidence_dir>/SUMMARY):
#   0 the tools: every script used is tracked and unmodified in <repo>, this script runs from <repo>, the harden
#     wrapper and CI shim under ~/ttharden/orch_tools equal their tracked copies, tt/ has no local change
#   1 mirror_sync + harden on arm64 (the image local builds use)      -> ~/ttharden/orch_<tag>_arm64
#     the mirror still is the commit; commit_id.json names it; the run finished (run_complete_check.py)
#   2 TT precheck on that run (fresh output directory); signoff gate bound to that precheck
#   3 chip equivalence against the mirror's src/; its negative control must end as an equivalence FAIL (eqy rc 2)
#   4 clock connectivity of the netlist (clk_cone_check.py), with the flop count the equivalence matched
#   5 TT gate-level test on the run's powered netlist (CI's steps, cocotb 2.1.0)
#   6 the same build on CI's amd64 image (emulated, 4 threads)         -> ~/ttharden/orch_<tag>_amd64
#     with the mirror, commit, run-finished, precheck and gate checks of steps 1 and 2
#   7 the two builds' layouts (LEF included) and metrics are equal
#   8 the reference run (EXPECT) has the pinned hashes, and both builds are identical to it
#   9 the 6 regression suites on an export of the commit, with <repo>'s regress.sh
# SUMMARY is written fresh by every run (an earlier one is kept as SUMMARY.prev), so it holds one verdict. It ends
# with "FINAL_SIGNOFF: PASS" or "FINAL_SIGNOFF: FAIL (...)". Exit 0 only on PASS, 2 on a usage or setup error.
# Nothing is written to the repo except <evidence_dir>.
#
# History: the version that produced signoff_7026faf/ is in git at 25c9e22f. The verifier's review of it
# (waived_verify/stage5/followup.txt, required change 2) and audit B (findings G1, G3, G4, G6, G7, B2) asked for
# what this version adds: no step can pass on a missing file, stale result or crashed control; the exit status
# is the verdict; EXPECT is required; both builds get the same checks; the tools are pinned to the repo.
# The verifier's review of that version (waived_verify/stage6/review.txt, required changes 2 to 6) asked for:
# one verdict per SUMMARY (FS1), ALLOW_DIRTY_TOOLS in the verdict (FS2), a bounded amd64 wait (FS3), pinned
# hashes for the reference run and the LEF among the compared views (FS4, FS5), a validated tag (FS6).
set -uo pipefail
[ $# -ge 3 ] || { echo "usage: EXPECT=<run dir>|none [REV=<commit>] $0 <repo> <tag> <evidence_dir> [slew_band]" >&2; exit 2; }
REPO="$(cd "$1" && pwd)" || exit 2
TAG="$2"; EV="$3"; BAND="${4:-}"
HERE="$(cd "$(dirname "$0")" && pwd)"
[ -n "${EXPECT:-}" ] || { echo "EXPECT is required: a reference run directory (.../runs/wokwi), or EXPECT=none for a layout meant to be new" >&2; exit 2; }
[ "$EXPECT" = none ] || [ -f "$EXPECT/final/metrics.json" ] || { echo "EXPECT is not a finished run directory: $EXPECT" >&2; exit 2; }
case "$TAG" in ""|*[!A-Za-z0-9_-]*) echo "the tag may hold only letters, digits, _ and -: '$TAG'" >&2; exit 2;; esac
is_sha() { [ ${#1} -eq 64 ] && [ -z "$(printf %s "$1" | tr -d '0-9a-f')" ]; }
if [ "$EXPECT" != none ]; then
  is_sha "${EXPECT_GDS_NOTIME:-}" && is_sha "${EXPECT_NL_SHA256:-}" || { echo "with a reference run, EXPECT_GDS_NOTIME and EXPECT_NL_SHA256 are required (64 hex digits each): the reference's timestamp-free GDS hash and final/nl sha256, from the record" >&2; exit 2; }
fi
T=$HOME/ttharden; A=$T/orch_${TAG}_arm64; X=$T/orch_${TAG}_amd64; TOP=tt_um_attention_head_gf
ARM_IMAGE=ghcr.io/librelane/librelane:3.0.14; X_IMAGE=cip-librelane-amd64:3.0.14
if [ -z "${SKIP_DONE:-}" ]; then
  for d in "$A" "$X" "$T/orch_${TAG}_glt" "$T/orch_${TAG}_regress"; do
    [ ! -e "$d" ] || { echo "the tag '$TAG' is in use ($d exists): take a new tag, or SKIP_DONE=1 to resume that run" >&2; exit 2; }
  done
  [ ! -e "$EV" ] || [ -z "$(ls -A "$EV" 2>/dev/null)" ] || { echo "the evidence dir is not empty: $EV (take a new one, or SKIP_DONE=1 to resume that run)" >&2; exit 2; }
fi
mkdir -p "$EV"; EV="$(cd "$EV" && pwd)"; S="$EV/SUMMARY"; [ ! -f "$S" ] || mv -f "$S" "$S.prev"; : > "$S"; rm -f "$EV/expect_compare.txt"
WAIT_MIN="${AMD64_WAIT_MIN:-120}"; case "$WAIT_MIN" in ""|*[!0-9]*) echo "AMD64_WAIT_MIN must be a number of minutes" >&2; exit 2;; esac
fresh_end() { [ -f "$1/harden.end" ] && [ -f "$1/harden.start" ] && [ ! "$1/harden.start" -nt "$1/harden.end" ]; }
KEEP_A=""; [ -n "${SKIP_DONE:-}" ] && fresh_end "$A" && grep -q "^rc=0" "$A/harden.end" && KEEP_A=1
KEEP_X=""; [ -n "${SKIP_DONE:-}" ] && [ -f "$X/harden.start" ] && KEEP_X=1
KEEP_P=""; [ -n "${SKIP_DONE:-}" ] && [ -f "$EV/tt_precheck/results.xml" ] && KEEP_P=1
note() { echo "$*" | tee -a "$S"; }
FAILED=()
# step <label> <rc> [detail]: record the step; rc 0 is a pass
step() { local l="$1" rc="$2" d="${3:-}"; note "$l rc=$rc${d:+ ($d)}"; [ "$rc" = 0 ] || FAILED+=("$l"); }
G() { git --no-optional-locks -C "$REPO" "$@"; }
SYNC=(bash "$REPO/pd_flow/scripts/mirror_sync.sh"); [ -n "${REV:-}" ] && SYNC+=(--commit "$REV")
GATE=(python3 -I "$REPO/pd_flow/scripts/signoff_gate.py"); BANDARG=(); [ -n "$BAND" ] && BANDARG=(--slew-band "$BAND")
[ -n "${FANOUT_BAND:-}" ] && BANDARG+=(--fanout-band "$FANOUT_BAND")
SHA="$(G rev-parse --verify --quiet "${REV:-HEAD}^{commit}")" || { note "not a commit: ${REV:-HEAD}"; exit 2; }
note "commit under test: $SHA; tools from $REPO at $(G rev-parse HEAD)"
note "gate bands: slew ${BAND:-gate default}, fanout ${FANOUT_BAND:-gate default}; reference run: $EXPECT"
[ "$EXPECT" = none ] || note "reference pins: gds_notime $EXPECT_GDS_NOTIME, final/nl sha256 $EXPECT_NL_SHA256"

# ---- 0 the tools --------------------------------------------------------------------------------------------
TOOLS=(pd_flow/scripts/mirror_sync.sh pd_flow/scripts/tt_precheck.sh pd_flow/scripts/signoff_gate.py pd_flow/scripts/regress.sh
  pd_flow/final_assembly/eqy_chip/run_chip_equiv.sh pd_flow/modules/attention_controller/verif/gate/extract_cells.py
  pd_flow/postsignoff/gl_test/sim/tools/glt_ci_gl.sh pd_flow/postsignoff/flow_gate/scripts/gds_notime_sha.py
  pd_flow/chip_flow_area/min_drive/scripts/drc/lyrdb_summary.py
  pd_flow/postsignoff/integration/final_signoff.sh pd_flow/postsignoff/integration/expect_compare.sh
  pd_flow/postsignoff/integration/clk_cone_check.py pd_flow/postsignoff/integration/run_complete_check.py
  pd_flow/postsignoff/ci_parity/scripts/cip_harden.sh pd_flow/postsignoff/ci_parity/scripts/shim_ci4/docker)
( cd "$REPO" && shasum -a 256 "${TOOLS[@]}" ) > "$EV/tools.sha256" 2>&1
trc=0; tdetail=""
[ "$HERE" = "$REPO/pd_flow/postsignoff/integration" ] || { trc=1; tdetail="this script is not the repo's copy ($HERE); "; }
G ls-files --error-unmatch -- "${TOOLS[@]}" > /dev/null 2>&1 || { trc=1; tdetail="${tdetail}a tool is not tracked; "; }
dirty="$(G status --porcelain -- "${TOOLS[@]}" | tr '\n' ';')"; [ -z "$dirty" ] || { trc=1; tdetail="${tdetail}changed against HEAD: $dirty "; }
cmp -s "$T/orch_tools/cip_harden.sh" "$REPO/pd_flow/postsignoff/ci_parity/scripts/cip_harden.sh" || { trc=1; tdetail="${tdetail}orch_tools/cip_harden.sh differs from its tracked copy; "; }
cmp -s "$T/orch_tools/shim_ci4/docker" "$REPO/pd_flow/postsignoff/ci_parity/scripts/shim_ci4/docker" || { trc=1; tdetail="${tdetail}orch_tools/shim_ci4/docker differs from its tracked copy; "; }
ttd="$(git --no-optional-locks -C "$REPO/tt" status --porcelain 2>&1 | tr '\n' ';')"; [ -z "$ttd" ] || { trc=1; tdetail="${tdetail}tt/ has local changes: $ttd "; }
tdetail="${tdetail}${#TOOLS[@]} tools, hashes in tools.sha256; tt tools $(git --no-optional-locks -C "$REPO/tt" rev-parse HEAD 2>/dev/null)"
TOOLNOTE=""
if [ -n "${ALLOW_DIRTY_TOOLS:-}" ] && [ $trc -ne 0 ]; then
  note "tools: NOT CLEAN, allowed by ALLOW_DIRTY_TOOLS ($tdetail)"
  TOOLNOTE=" (the tools were NOT the repo's tracked, unmodified ones: ALLOW_DIRTY_TOOLS=1; not an acceptance)"
else step "tools are the repo's tracked, unmodified ones" $trc "$tdetail"; fi

# mirror_is_commit <mirror>: its HEAD is the commit under test and no tracked file differs from it
mirror_is_commit() { [ "$(git -C "$1" rev-parse HEAD 2>/dev/null)" = "$SHA" ] && [ -z "$(git -C "$1" status --porcelain --untracked-files=no 2>&1)" ]; }
image_note() { note "image $1: $(cat "$2/harden.image" 2>/dev/null); id $(docker image inspect "$3" --format '{{.Id}}' 2>/dev/null)"; }

# ---- 1 arm64 build (the amd64 build runs beside it; cip_harden waits while 2 LibreLane containers are running)
if [ -z "$KEEP_A" ]; then "${SYNC[@]}" "$A" > "$EV/mirror_sync_arm64.log" 2>&1 || { note "mirror_sync arm64 FAILED"; note "FINAL_SIGNOFF: FAIL (mirror_sync arm64)"; exit 2; }; fi
if [ -z "$KEEP_X" ]; then
  rm -f "$EV/amd64.rc"
  ( "${SYNC[@]}" "$X" > "$EV/mirror_sync_amd64.log" 2>&1 \
    && CIP_ENGINE=$T/orch_tools/shim_ci4/docker bash $T/orch_tools/cip_harden.sh "$X" $X_IMAGE; echo "$?" > "$EV/amd64.rc" ) &
fi
if [ -n "$KEEP_A" ]; then note "harden arm64: kept from an earlier run ($(tail -1 "$A/harden.end"))"; else bash $T/orch_tools/cip_harden.sh "$A" $ARM_IMAGE; step "harden arm64" $?; fi
R=$A/runs/wokwi
image_note arm64 "$A" $ARM_IMAGE
mirror_is_commit "$A"; step "mirror arm64 is the commit under test, tracked files unmodified" $?
note "commit_id arm64: $(tr -d '\n ' < "$R/final/commit_id.json" 2>/dev/null)"
grep -q "\"commit\": *\"$SHA\"" "$R/final/commit_id.json" 2>/dev/null; step "commit_id arm64 names the commit under test" $?
python3 -I "$HERE/run_complete_check.py" "$R" > "$EV/run_complete_arm64.txt" 2>&1; step "run arm64 finished, unread checkers report nothing" $? "$(tail -1 "$EV/run_complete_arm64.txt")"

# ---- 2 precheck and gate ------------------------------------------------------------------------------------
if [ -n "$KEEP_P" ]; then note "tt_precheck arm64: kept from an earlier run"
else rm -rf "$EV/tt_precheck"; bash "$REPO/pd_flow/scripts/tt_precheck.sh" "$R" "$EV/tt_precheck" > "$EV/tt_precheck.console.log" 2>&1; step "tt_precheck arm64" $?; fi
"${GATE[@]}" "$R" --precheck "$EV/tt_precheck" ${BANDARG[@]+"${BANDARG[@]}"} > "$EV/gate_arm64.txt" 2>&1; step "gate arm64" $? "$(tail -1 "$EV/gate_arm64.txt")"

# ---- 3 chip equivalence and its negative control ------------------------------------------------------------
rm -rf "$EV/eqy_chip" "$EV/eqy_chip_negctl"
bash "$REPO/pd_flow/final_assembly/eqy_chip/run_chip_equiv.sh" "$R" "$EV/eqy_chip" "$A/src" > "$EV/eqy_chip.console.log" 2>&1; erc=$?
NF="$(sed -n 's/.*netlist_flops=\([0-9][0-9]*\).*/\1/p' "$EV/eqy_chip/RESULT" 2>/dev/null)"
step "chip EQY" $erc "$(cat "$EV/eqy_chip/RESULT" 2>/dev/null)"
NEGCTL=1 bash "$REPO/pd_flow/final_assembly/eqy_chip/run_chip_equiv.sh" "$R" "$EV/eqy_chip_negctl" "$A/src" > "$EV/eqy_chip_negctl.console.log" 2>&1; nrc=$?
# the control must end as an equivalence failure (eqy rc 2) of the mutated netlist, not as a crash or setup error
nok=1; [ $nrc -ne 0 ] && grep -q '^NEGCTL: swapped' "$EV/eqy_chip_negctl.console.log" && grep -q '^eqy_rc=2 .*unmatched_flops=0 .*negctl=1$' "$EV/eqy_chip_negctl/RESULT" 2>/dev/null && nok=0
step "chip EQY negative control ends as an equivalence FAIL" $nok "its rc=$nrc; $(cat "$EV/eqy_chip_negctl/RESULT" 2>/dev/null)"

# ---- 4 clock connectivity -------------------------------------------------------------------------------------
python3 -I "$HERE/clk_cone_check.py" "$R/final/nl/$TOP.nl.v" --expect-flops "${NF:--1}" > "$EV/clk_cone.txt" 2>&1; step "clock connectivity (every flop on clk through buffers; count = the equivalence's ${NF:-?} flops)" $? "$(tail -1 "$EV/clk_cone.txt")"

# ---- 5 gate-level test ----------------------------------------------------------------------------------------
GL=$T/orch_${TAG}_glt; rm -rf "$GL"; mkdir -p "$GL"; for d in test src python; do [ -d "$A/$d" ] && cp -R "$A/$d" "$GL/"; done
VENV=$T/orch_tools/venv_ci bash "$REPO/pd_flow/postsignoff/gl_test/sim/tools/glt_ci_gl.sh" "$GL" "$R/final/pnl/$TOP.pnl.v" > "$EV/gl_test.log" 2>&1; step "gate-level test" $? "$(grep -h 'TESTS=' "$EV/gl_test.log" | tail -1 | tr -s ' ' | cut -c1-60)"

# ---- 6 amd64 build ----------------------------------------------------------------------------------------------
# wait_for <test command...>: poll every 15 s, at most WAIT_MIN minutes; non-zero if the time is up
wait_for() { local n=0; while ! "$@"; do [ $n -lt $((WAIT_MIN * 4)) ] || return 1; sleep 15; n=$((n + 1)); done; }
if [ -n "$KEEP_X" ]; then
  if wait_for fresh_end "$X"; then xrc="$(sed -n 's/^rc=//p' "$X/harden.end" | tail -1)"; note "harden amd64: kept from an earlier run"
  else xrc="no harden.end after $WAIT_MIN min (kept run; killed or still running)"; fi
else
  if wait_for test -f "$EV/amd64.rc"; then xrc="$(cat "$EV/amd64.rc")"
  else xrc="not finished after $WAIT_MIN min"; fi
fi
step "harden amd64" "${xrc:-missing}"
RX=$X/runs/wokwi
image_note amd64 "$X" $X_IMAGE
mirror_is_commit "$X"; step "mirror amd64 is the commit under test, tracked files unmodified" $?
grep -q "\"commit\": *\"$SHA\"" "$RX/final/commit_id.json" 2>/dev/null; step "commit_id amd64 names the commit under test" $?
python3 -I "$HERE/run_complete_check.py" "$RX" > "$EV/run_complete_amd64.txt" 2>&1; step "run amd64 finished, unread checkers report nothing" $? "$(tail -1 "$EV/run_complete_amd64.txt")"
rm -rf "$EV/tt_precheck_amd64"
bash "$REPO/pd_flow/scripts/tt_precheck.sh" "$RX" "$EV/tt_precheck_amd64" > "$EV/tt_precheck_amd64.console.log" 2>&1; step "tt_precheck amd64" $?
"${GATE[@]}" "$RX" --precheck "$EV/tt_precheck_amd64" ${BANDARG[@]+"${BANDARG[@]}"} > "$EV/gate_amd64.txt" 2>&1; step "gate amd64" $? "$(tail -1 "$EV/gate_amd64.txt")"

# ---- 7 the two builds are equal -------------------------------------------------------------------------------
{
  cmp=0
  for f in final/nl/$TOP.nl.v final/pnl/$TOP.pnl.v final/def/$TOP.def final/odb/$TOP.odb final/lef/$TOP.lef; do
    a=$(shasum -a 256 "$R/$f" 2>/dev/null | cut -c1-16); x=$(shasum -a 256 "$RX/$f" 2>/dev/null | cut -c1-16)
    if [ -n "$a" ] && [ "$a" = "$x" ]; then v=SAME; else v=DIFFERENT; cmp=1; fi
    echo "$f arm64=${a:-missing} amd64=${x:-missing} $v"
  done
  GN="$REPO/pd_flow/postsignoff/flow_gate/scripts/gds_notime_sha.py"
  a=$(python3 -I "$GN" "$R/final/gds/$TOP.gds" 2>/dev/null | cut -c1-64); x=$(python3 -I "$GN" "$RX/final/gds/$TOP.gds" 2>/dev/null | cut -c1-64)
  if [ -n "$a" ] && [ "$a" = "$x" ]; then v=SAME; else v=DIFFERENT; cmp=1; fi
  echo "gds_notime arm64=${a:-missing} amd64=${x:-missing} $v"
  echo "raw GDS sha256 (with timestamps): arm64 $(shasum -a 256 "$R/final/gds/$TOP.gds" 2>/dev/null | cut -c1-64) amd64 $(shasum -a 256 "$RX/final/gds/$TOP.gds" 2>/dev/null | cut -c1-64)"
  python3 -I - "$R/final/metrics.json" "$RX/final/metrics.json" <<'PY' || cmp=1
import json, sys
a, b = (json.load(open(p)) for p in sys.argv[1:3])
diff = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
print(f'metrics: {len(a)} keys arm64, {len(b)} keys amd64, {len(diff)} differ: {diff[:6]}')
keys = ['design__instance__area__stdcell', 'design__max_slew_violation__count', 'design__max_cap_violation__count',
        'design__max_fanout_violation__count', 'timing__setup__ws', 'timing__hold__ws', 'klayout__drc_error__count']
for k in keys: print(f'  {k} = {a.get(k)}')
sys.exit(1 if diff or not a else 0)
PY
  echo "layout_compare_rc=$cmp"
} > "$EV/layout_compare.txt" 2>&1
cat "$EV/layout_compare.txt" >> "$S"
step "arm64 and amd64 layouts and metrics are equal" "$(grep -q '^layout_compare_rc=0$' "$EV/layout_compare.txt" && echo 0 || echo 1)"

# ---- 8 identity with the reference run ------------------------------------------------------------------------
IDNOTE=""
if [ "$EXPECT" = none ]; then
  note "identity with a reference run: NOT CHECKED (EXPECT=none)"
  IDNOTE=" (identity with a reference run NOT CHECKED: run the placement hand-off check and the verifier's checks on this layout)"
else
  EXPECT_GDS_NOTIME="$EXPECT_GDS_NOTIME" EXPECT_NL_SHA256="$EXPECT_NL_SHA256" bash "$HERE/expect_compare.sh" "$REPO" "$EXPECT" "$R" "$RX" > "$EV/expect_compare.txt" 2>&1
  step "identity with the reference run" $? "$(grep -c ' SAME$' "$EV/expect_compare.txt") items SAME, $(grep -c ' DIFFERENT$' "$EV/expect_compare.txt") DIFFERENT; $(grep -m1 '^expected run pins' "$EV/expect_compare.txt" | cut -c1-60); expected run $EXPECT"
fi

# ---- 9 regression suites on an export of the commit, driven by the repo's regress.sh ---------------------------
RG=$T/orch_${TAG}_regress; rm -rf "$RG" "$EV/regress"; mkdir -p "$RG"
G archive "$SHA" | tar -x -C "$RG"
mkdir -p "$RG/pd_flow/scripts"; cp "$REPO/pd_flow/scripts/regress.sh" "$RG/pd_flow/scripts/regress.sh"
bash "$RG/pd_flow/scripts/regress.sh" "$EV/regress" > "$EV/regress.console.log" 2>&1; rrc=$?
nok=$(grep -c ' rc=0 ' "$EV/regress/SUMMARY" 2>/dev/null); nall=$(grep -c . "$EV/regress/SUMMARY" 2>/dev/null)
step "regression suites, 6 of 6" "$([ $rrc -eq 0 ] && [ "${nok:-0}" = 6 ] && [ "${nall:-0}" = 6 ] && echo 0 || echo 1)" "$(tr '\n' ';' < "$EV/regress/SUMMARY" 2>/dev/null | cut -c1-160)"

if [ ${#FAILED[@]} -eq 0 ]; then note "FINAL_SIGNOFF: PASS$IDNOTE$TOOLNOTE"; rc=0
else note "FINAL_SIGNOFF: FAIL (${#FAILED[@]} failed: $(IFS=';'; echo "${FAILED[*]}"))"; rc=1; fi
exit $rc
