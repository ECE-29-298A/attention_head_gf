#!/bin/bash
# A8 of acceptance.txt: the repo's regression, pd_flow/scripts/regress.sh (python model, divider, controller, top,
# blocks, tt_make), on the candidate's src/ and test/, in a FRESH scratch mirror, so neither the repo's nor the
# candidate's test/ is touched.
#   - the scratch mirror is made with mirror_sync.sh at the commit the candidate's mirror records (MIRROR_SYNC.txt);
#   - the candidate mirror's src/ and test/ are copied over it (build products excluded) and must then be identical;
#   - the only edit to the scratch copy of regress.sh: at most 3 suites at once (agent rule: at most 4 CPU-heavy jobs).
#     Suites and their commands are unchanged; the diff is saved as <out>/regress_sched.diff.
# PASS iff every suite has rc=0 (<out>/SUMMARY).
# usage: regress_check.sh <cand_run_dir> <new_mirror (~/ttharden/wvv_*)> <out_dir>
set -uo pipefail
ROOT="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf"
RUN="$(cd "${1:?cand run_dir}" && pwd)"; NEW="${2:?new mirror}"; OUT="${3:?out_dir}"
case "$(basename "$NEW")" in wvv_*) ;; *) echo "the new mirror must be a wvv_* scratch dir" >&2; exit 2;; esac
[ -e "$NEW" ] && { echo "$NEW exists: use a fresh name" >&2; exit 2; }
mkdir -p "$OUT"; OUT="$(cd "$OUT" && pwd)"
SRCM="$(cd "$RUN/../.." && pwd)"
REV=$(grep '^commit:' "$SRCM/MIRROR_SYNC.txt" | awk '{print $2}')
[ -n "$REV" ] || { echo "cannot read the commit of $SRCM" >&2; exit 2; }
bash "$ROOT/pd_flow/scripts/mirror_sync.sh" --commit "$REV" "$NEW" > "$OUT/mirror_sync.log" 2>&1 || { cat "$OUT/mirror_sync.log"; exit 2; }
EX=(--exclude sim_build --exclude results.xml --exclude __pycache__ --exclude '*.vcd' --exclude '*.fst' --exclude '*.pyc' --exclude user_config.json)
rsync -a "${EX[@]}" "$SRCM/src/" "$NEW/src/"
rsync -a "${EX[@]}" "$SRCM/test/" "$NEW/test/"
DX=(-x sim_build -x results.xml -x __pycache__ -x '*.vcd' -x '*.fst' -x '*.pyc' -x user_config.json)
if diff -r "${DX[@]}" "$SRCM/src" "$NEW/src" > "$OUT/src_diff.txt" 2>&1 && diff -r "${DX[@]}" "$SRCM/test" "$NEW/test" > "$OUT/test_diff.txt" 2>&1; then
  echo "src/ and test/ identical to the candidate's (build products excluded)"
else
  echo "src/ or test/ differs from the candidate's"; cat "$OUT/src_diff.txt" "$OUT/test_diff.txt"; exit 2
fi
( cd "$NEW" && git status --short ) > "$OUT/new_mirror_status.txt"
R="$NEW/pd_flow/scripts/regress.sh"; cp "$R" "$OUT/regress.sh.orig"
python3 - "$R" <<'EOF'
import sys
p = sys.argv[1]; L = open(p).read().split('\n'); out = []; n = 0
for l in L:
    out.append(l)
    if l.startswith('run ') and l.rstrip().endswith('&'):
        n += 1
        if n == 3:
            out.append('wait  # wvv: at most 3 suites at once')
assert n == 6, f'expected 6 suites, found {n}'
open(p, 'w').write('\n'.join(out))
EOF
diff "$OUT/regress.sh.orig" "$R" > "$OUT/regress_sched.diff"
bash "$R" "$OUT/logs"; rc=$?
cp "$OUT/logs/SUMMARY" "$OUT/SUMMARY"
cat "$OUT/SUMMARY"
[ "$rc" = 0 ] && ! grep -qv " rc=0 " "$OUT/SUMMARY" && { echo "PASS: every suite rc=0"; exit 0; }
echo "FAIL: a suite failed (rc=$rc)"; exit 1
