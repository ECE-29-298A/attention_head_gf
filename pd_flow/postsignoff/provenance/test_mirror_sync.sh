#!/bin/bash
# Refusal-path and dirty-overlay tests for pd_flow/scripts/mirror_sync.sh (no harden).
# usage: test_mirror_sync.sh <log>
# Protected-target tests use the real repo (the protected check runs before anything is written).
# Dirty-tree tests use a scratch clone "/Users/samuelzhang/ttharden/prov_src repo" (space in the path on purpose).
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../../.." && pwd)"
S="$REPO/pd_flow/scripts/mirror_sync.sh"
LOG="${1:?log}"
TTH=/Users/samuelzhang/ttharden
SRC="$TTH/prov_src repo"
PASS=0; FAIL=0
: > "$LOG"
say() { echo "$*" | tee -a "$LOG"; }
# expect <want_exit: 0|nonzero> <grep pattern for output> -- args...
expect() {
  local want="$1" pat="$2"; shift 3
  echo "### \$ mirror_sync.sh ${*:2}" >> "$LOG"
  out="$("$@" 2>&1)"; rc=$?
  echo "$out" >> "$LOG"; echo "### exit=$rc" >> "$LOG"
  ok=1
  if [ "$want" = 0 ]; then [ $rc -eq 0 ] || ok=0; else [ $rc -ne 0 ] || ok=0; fi
  echo "$out" | grep -q -- "$pat" || ok=0
  if [ $ok = 1 ]; then PASS=$((PASS+1)); echo "### RESULT PASS" >> "$LOG"; else FAIL=$((FAIL+1)); echo "### RESULT FAIL (want exit $want, pattern '$pat')" >> "$LOG"; fi
  echo >> "$LOG"
}
pstate() { (cd "$TTH/attention_head_gf" && git rev-parse HEAD && stat -f '%m %N' . .git .git/HEAD .git/index runs runs/wokwi runs/wokwi/final/commit_id.json tt_submission/commit_id.json src tt && ls -A | shasum && shasum -a 256 runs/wokwi/final/commit_id.json tt_submission/commit_id.json); }

say "== protected targets (real repo)"
BEFORE="$(pstate)"
expect 1 "protected signoff evidence" -- "$S" "$TTH/attention_head_gf"
expect 1 "protected signoff evidence" -- "$S" "$TTH/attention_head_gf/"
expect 1 "protected signoff evidence" -- "$S" "$TTH/./prov_x/../attention_head_gf"
expect 1 "protected signoff evidence" -- "$S" --commit HEAD "$TTH/attention_head_gf/src"
expect 1 "protected signoff evidence" -- "$S" "$TTH/wc_cap_f"
expect 1 "protected signoff evidence" -- "$S" "$TTH/baseline_h0"
expect 1 "protected signoff evidence" -- "$S" "$TTH/md_drc"
expect 1 "protected signoff evidence" -- "$S" "$TTH/fa_ref"
ln -sfn "$TTH/attention_head_gf" "$TTH/prov_link_to_shipped"
expect 1 "protected signoff evidence" -- "$S" "$TTH/prov_link_to_shipped"
rm -f "$TTH/prov_link_to_shipped"
AFTER="$(pstate)"
if [ "$BEFORE" = "$AFTER" ]; then say "shipped mirror state unchanged: PASS"; PASS=$((PASS+1)); else say "shipped mirror state CHANGED: FAIL"; FAIL=$((FAIL+1)); fi
echo "$AFTER" >> "$LOG"

say "== bad targets / bad commit"
expect 1 "whitespace" -- "$S" "$TTH/prov has space"
expect 1 "must be absolute" -- "$S" prov_rel
expect 1 "whitespace" -- "$S" "$REPO/build_mirror"
ln -sfn "$REPO" "$TTH/prov_link_to_repo"          # space-free path that resolves inside the repo
expect 1 "inside the source repo" -- "$S" "$TTH/prov_link_to_repo/build_mirror"
rm -f "$TTH/prov_link_to_repo"
expect 1 "not a commit" -- "$S" --commit deadbeefdeadbeef "$TTH/prov_t_badrev"
rm -rf "$TTH/prov_t_badrev"

say "== dirty source tree (scratch clone with a space in its path)"
rm -rf "$SRC" "$TTH/prov_t_dirty"
git clone -q "$REPO" "$SRC"
git -C "$SRC" remote set-url origin "$(git -C "$REPO" remote get-url origin)"
rsync -a --exclude __pycache__ "$REPO/tt/" "$SRC/tt/"
mkdir -p "$TTH/prov_t_nonempty"; echo x > "$TTH/prov_t_nonempty/file"
expect 1 "not empty and not a git repo" -- "$S" --repo "$SRC" "$TTH/prov_t_nonempty"
rm -rf "$TTH/prov_t_nonempty"
echo "// scratch edit" >> "$SRC/src/project.v"
expect 1 "uncommitted changes to build inputs" -- "$S" --repo "$SRC" "$TTH/prov_t_dirty"
[ ! -e "$TTH/prov_t_dirty" ] && { say "no mirror created on refusal: PASS"; PASS=$((PASS+1)); } || { say "mirror created on refusal: FAIL"; FAIL=$((FAIL+1)); }
git -C "$SRC" add src/project.v
expect 1 "src/project.v" -- "$S" --repo "$SRC" "$TTH/prov_t_dirty"            # staged change
git -C "$SRC" reset -q; git -C "$SRC" checkout -q -- src/project.v
touch "$SRC/src/stray.v"
expect 1 "src/stray.v" -- "$S" --repo "$SRC" "$TTH/prov_t_dirty"              # untracked file in src/
rm "$SRC/src/stray.v"
echo "# scratch" >> "$SRC/info.yaml"
expect 1 "info.yaml" -- "$S" --repo "$SRC" "$TTH/prov_t_dirty"                # info.yaml change
expect 1 "cannot be combined" -- "$S" --repo "$SRC" --allow-dirty --commit HEAD~1 "$TTH/prov_t_dirty"
echo "// scratch edit" >> "$SRC/src/project.v"
echo "docs only" >> "$SRC/README.md"                                         # not a build input
expect 0 "DIRTY" -- "$S" --repo "$SRC" --allow-dirty "$TTH/prov_t_dirty"
M="$TTH/prov_t_dirty"
if [ -f "$M/NOT_A_CLEAN_COMMIT.txt" ] && grep -q "src/project.v" "$M/NOT_A_CLEAN_COMMIT.txt" && grep -q "info.yaml" "$M/NOT_A_CLEAN_COMMIT.txt" \
   && cmp -s "$SRC/src/project.v" "$M/src/project.v" && cmp -s "$SRC/info.yaml" "$M/info.yaml" \
   && ! grep -q "docs only" "$M/README.md" && grep -q "clean:       NO" "$M/MIRROR_SYNC.txt"; then
  say "dirty marker + overlay of src/info.yaml only: PASS"; PASS=$((PASS+1))
else say "dirty marker/overlay: FAIL"; FAIL=$((FAIL+1)); fi
cat "$M/NOT_A_CLEAN_COMMIT.txt" >> "$LOG"
# re-sync clean source into the same mirror: marker must disappear
git -C "$SRC" checkout -q -- src/project.v info.yaml README.md
expect 0 "clean" -- "$S" --repo "$SRC" "$TTH/prov_t_dirty"
if [ ! -e "$M/NOT_A_CLEAN_COMMIT.txt" ] && [ -z "$(git -C "$M" status --porcelain --untracked-files=no)" ] \
   && [ "$(git -C "$M" rev-parse HEAD)" = "$(git -C "$SRC" rev-parse HEAD)" ]; then
  say "clean re-sync removes marker, tracked files == commit: PASS"; PASS=$((PASS+1))
else say "clean re-sync: FAIL"; FAIL=$((FAIL+1)); fi
# older commit into the same mirror
OLD="$(git -C "$SRC" rev-parse HEAD~1)"
expect 0 "$OLD" -- "$S" --repo "$SRC" --commit HEAD~1 "$TTH/prov_t_dirty"
[ "$(git -C "$M" rev-parse HEAD)" = "$OLD" ] && [ -z "$(git -C "$M" status --porcelain --untracked-files=no)" ] \
  && { say "--commit HEAD~1: PASS"; PASS=$((PASS+1)); } || { say "--commit HEAD~1: FAIL"; FAIL=$((FAIL+1)); }
say "== --allow-protected override (fake HOME, so the real evidence is never a target)"
FH="$TTH/prov_fakehome"; rm -rf "$FH"; mkdir -p "$FH/ttharden"
FM="$FH/ttharden/attention_head_gf"
expect 1 "protected signoff evidence" -- env HOME="$FH" "$S" --repo "$SRC" "$FM"
[ ! -e "$FM" ] && { say "nothing written without override: PASS"; PASS=$((PASS+1)); } || { say "written without override: FAIL"; FAIL=$((FAIL+1)); }
expect 0 "clean" -- env HOME="$FH" "$S" --repo "$SRC" --allow-protected "$FM"
grep -q "protected_override: yes" "$FM/MIRROR_SYNC.txt" && { say "override recorded in MIRROR_SYNC.txt: PASS"; PASS=$((PASS+1)); } || { say "override record: FAIL"; FAIL=$((FAIL+1)); }
rm -rf "$FH"
rm -rf "$SRC" "$TTH/prov_t_dirty"

say "TOTAL: $PASS pass, $FAIL fail"
[ $FAIL -eq 0 ]
