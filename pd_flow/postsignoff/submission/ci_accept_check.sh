#!/bin/bash
# ci_accept_check.sh <CI's run directory (.../runs/wokwi)> <clean clone of the pushed commit>
# The rule for accepting Tiny Tapeout's first real CI build of the clean branch, as the verifier set it
# (pd_flow/postsignoff/waived_verify/stage6/review.txt, required change 7), made executable. It does not replace
# the verifier's pin check: it runs it and reads its result.
#
# Read first, from GitHub: the gds workflow's harden step ended green. This script cannot see that.
# Then, PASS only if all of these hold:
#   1 the clone is the tree that was accepted: tree 04651def4b713318e37723a63d2e5d98acf1085e (commit ca67175f's;
#     a squashed or merged commit with the same tree is the same sources), no tracked file modified;
#   2 CI's run finished and its unread checkers report nothing (../integration/run_complete_check.py);
#   3 the run's final/commit_id.json names the clone's HEAD, and was made with tt-support-tools 21568ef7 (the
#     tools every local build used; CI takes "main" at run time);
#   4 the verifier's stage-5 pin check, working-tree mode, on CI's run and the clone: every pin holds (the eight
#     layout views, the 312 metrics, the step-32 DEF, the tools), except exactly these two, with exactly these
#     hashes. They are the two files whose comments were edited on the clean branch:
#       check0 src/config.json  got 2076dd06a2bd534c1c8e828e386d0ed2a27b17a1d998f0b9aa27a04fb671f068
#       check0 src/w1_pnr.sdc   got 2d14dcd11981914cfc14cce33e7836d4f773ca89030bdde2795c4b8a8c52bc3f
# Prints each check and 'CI_ACCEPT: PASS' or 'CI_ACCEPT: FALLBACK NEEDED (<reasons>)'. Exit 0 / 1; 2 on a usage error.
# FALLBACK NEEDED means: that GDS is not signed off as it is. Follow pd_flow/REPORT.md section 10 (pins_check.sh
# --fallback, the equivalence against the clone's src/ with its negative control, the gate-level test with the
# clone's test/); if CI's run directory is not available in full, revert.
# Needs this repository at its usual path with the branch physical-design checked out (the pin check's tools).
set -uo pipefail
[ $# -eq 2 ] || { echo "usage: $0 <CI run dir .../runs/wokwi> <clean clone of the pushed commit>" >&2; exit 2; }
RUN="$1"; CLONE="$2"; HERE="$(cd "$(dirname "$0")" && pwd)"; REPO="$(cd "$HERE/../../.." && pwd)"
[ -d "$RUN" ] && [ -d "$CLONE" ] || { echo "not a directory: $RUN or $CLONE" >&2; exit 2; }
PINS="$REPO/pd_flow/postsignoff/waived_verify/stage5/gate/pins_check.sh"
[ -f "$PINS" ] || { echo "the verifier's pin check is not there: $PINS (check out physical-design)" >&2; exit 2; }
TREE=04651def4b713318e37723a63d2e5d98acf1085e; TT=21568ef7
WHY=()
ok() { echo "PASS  $1"; }; no() { echo "FAIL  $1"; WHY+=("$2"); }
# 1
t="$(git -C "$CLONE" rev-parse --verify --quiet 'HEAD^{tree}' 2>/dev/null)"; h="$(git -C "$CLONE" rev-parse --verify --quiet HEAD 2>/dev/null)"
if [ "$t" = "$TREE" ]; then ok "the clone's tree is $TREE (HEAD $h)"; else no "the clone's tree is ${t:-not readable}, not $TREE" "another tree"; fi
d="$(git -C "$CLONE" status --porcelain --untracked-files=no 2>&1 | head -3 | tr '\n' ';')"
if [ -n "$h" ] && [ -z "$d" ]; then ok "no tracked file of the clone is modified"; else no "the clone has modified tracked files: $d" "clone not clean"; fi
# 2
rc_out="$(python3 -I "$REPO/pd_flow/postsignoff/integration/run_complete_check.py" "$RUN" 2>&1 | tail -1)"
if [ "$rc_out" = "RUN_COMPLETE: PASS" ]; then ok "the run finished ($rc_out)"; else no "the run did not finish cleanly ($rc_out)" "run not complete"; fi
# 3
cj="$RUN/final/commit_id.json"
if [ -n "$h" ] && grep -q "\"commit\": *\"$h\"" "$cj" 2>/dev/null; then ok "commit_id.json names the clone's HEAD"; else no "commit_id.json does not name the clone's HEAD ($(tr -d '\n ' < "$cj" 2>/dev/null | cut -c1-120))" "commit_id"; fi
app="$(sed -n 's/.*"app": *"\([^"]*\)".*/\1/p' "$cj" 2>/dev/null | head -1)"
case "$app" in *" $TT"*) ok "built with tt-support-tools $TT ($app)";; *) no "built with other tt-support-tools: '${app:-not readable}', not $TT" "tt tools";; esac
# 4
out="$(bash "$PINS" "$RUN" "$CLONE" 2>&1)"; prc=$?
want="$(printf '%s\n%s\n' "FAIL  check0 src/config.json  expected 98d7c357d0276a80 got 2076dd06a2bd534c1c8e828e386d0ed2a27b17a1d998f0b9aa27a04fb671f068" "FAIL  check0 src/w1_pnr.sdc  expected 9c6ef1228ebed493 got 2d14dcd11981914cfc14cce33e7836d4f773ca89030bdde2795c4b8a8c52bc3f")"
got="$(printf '%s\n' "$out" | grep '^FAIL')"; np="$(printf '%s\n' "$out" | grep -c '^PASS')"; last="$(printf '%s\n' "$out" | tail -1)"
if [ "$got" = "$want" ] && [ "$np" = 50 ] && [ "$prc" = 1 ] && [ "$last" = "PINS: FAIL" ]; then
  ok "pin check: 50 pins hold; the only 2 that do not are the two comment-edited files, with the expected hashes"
else
  no "pin check: $np pins hold, $(printf '%s\n' "$got" | grep -c .) do not (rc $prc, '$last'); expected 50 and exactly the two check0 lines" "pins"
  printf '%s\n' "$got" | head -12 | sed 's/^/      /'
fi
if [ ${#WHY[@]} -eq 0 ]; then echo "CI_ACCEPT: PASS"; exit 0; fi
echo "CI_ACCEPT: FALLBACK NEEDED ($(IFS=';'; echo "${WHY[*]}"))"; exit 1
