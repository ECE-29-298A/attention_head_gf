#!/bin/bash
# run_xor.sh <name> <GDS a> <GDS b> <work dir under $HOME, space-free> <evidence dir> <expect: zero|nonzero>
# XOR of two GDS files, layer by layer, with LibreLane 3.0.14's own script (scripts/klayout/xor.drc) and the
# arguments its KLayout.XOR step uses (4 threads, no ignored layer, default tile size), in the LibreLane image.
# Why: LVS extracts from the DEF, and the template leaves RUN_KLAYOUT_XOR off, so no flow step compares the
# final GDS (Magic's stream) with an independent stream of the same DEF (audit B, finding X1).
# Prints '<name> layers=<n> total_differences=<n> expected=<...> OK|WRONG'. Exit 0 only if as expected.
set -uo pipefail
N="${1:?}"; GA="${2:?}"; GB="${3:?}"; W="${4:?}"; EV="${5:?}"; EXP="${6:?}"
IMAGE=ghcr.io/librelane/librelane:3.0.14; TOP=tt_um_attention_head_gf
case "$W" in *[[:space:]]*) echo "the work dir must be space-free" >&2; exit 2;; esac
mkdir -p "$W/$N" "$EV"; cp "$GA" "$W/$N/a.gds"; cp "$GB" "$W/$N/b.gds"
export PATH="/Applications/Docker.app/Contents/Resources/bin:$PATH"
while [ "$(docker ps --format '{{.Image}}' | grep -c librelane)" -ge 2 ]; do sleep 15; done
docker run --rm -v "$HOME:$HOME" -w "$W/$N" $IMAGE sh -c '
  X=$(python3 -c "import librelane, os; print(os.path.join(os.path.dirname(librelane.__file__), \"scripts/klayout/xor.drc\"))")
  klayout -b -r "$X" -rd top_cell='$TOP' -rd a=a.gds -rd b=b.gds -rd jobs=4 -rd rdb_out=xor.xml -rd ignore= -rd tilesize=' > "$W/$N/xor.log" 2>&1
rc=$?
layers=$(grep -c -- '--- Running XOR for layer' "$W/$N/xor.log"); total=$(sed -n 's/^.*Total XOR differences: \([0-9][0-9]*\).*$/\1/p' "$W/$N/xor.log" | tail -1)
got=unknown; [ $rc -eq 0 ] && [ "${layers:-0}" -gt 0 ] && [ -n "$total" ] && { [ "$total" = 0 ] && got=zero || got=nonzero; }
v=OK; [ "$got" = "$EXP" ] || v=WRONG
{ echo "a: $(shasum -a 256 "$GA" | cut -c1-64)  $GA"; echo "b: $(shasum -a 256 "$GB" | cut -c1-64)  $GB"; grep -E -- '--- Running XOR for layer|XOR differences|Total XOR' "$W/$N/xor.log"; } | sed "s#$HOME#~#g" > "$EV/$N.txt"
echo "$N klayout_rc=$rc layers=${layers:-0} total_differences=${total:-none} expected=$EXP got=$got $v" | tee -a "$EV/SUMMARY"
[ "$v" = OK ]
