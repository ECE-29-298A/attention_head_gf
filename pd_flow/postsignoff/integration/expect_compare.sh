#!/bin/bash
# expect_compare.sh <repo> <expected run dir> <run dir>...
# Every layout view of each run must equal the expected (reference) run's: netlist, powered netlist, DEF, ODB,
# GDS without its timestamps, the three SPEFs without their *DATE line, and every key of final/metrics.json.
# The flow configuration each harden read (<mirror>/src/config_merged.json, two levels above the run directory)
# must be byte-identical too, when both mirrors still hold it. Prints one line per item.
# Exit 0 only if every item of every run is SAME; 1 if any is DIFFERENT or missing; 2 on a usage error
# (no run given, the expected run is not a run directory, or a run is the expected run itself).
set -uo pipefail
[ $# -ge 3 ] || { echo "usage: $0 <repo> <expected run dir> <run dir>..." >&2; exit 2; }
REPO="$1"; EXPECT="$2"; shift 2
TOP=tt_um_attention_head_gf; bad=0
real() { python3 -I -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "$1"; }
[ -f "$EXPECT/final/gds/$TOP.gds" ] || { echo "REFUSED: the expected run has no final GDS: $EXPECT" >&2; exit 2; }
[ -f "$REPO/pd_flow/postsignoff/flow_gate/scripts/gds_notime_sha.py" ] || { echo "REFUSED: no gds_notime_sha.py in $REPO" >&2; exit 2; }
ER="$(real "$EXPECT")"
for run in "$@"; do
  [ "$(real "$run")" != "$ER" ] || { echo "REFUSED: this run is the expected run itself: $run" >&2; exit 2; }
done
nodate() { [ -f "$1" ] && grep -v '^\*DATE' "$1" | shasum -a 256 | cut -c1-16; }
gdsn() { python3 -I "$REPO/pd_flow/postsignoff/flow_gate/scripts/gds_notime_sha.py" "$1" 2>/dev/null | cut -c1-64; }
sha() { [ -f "$1" ] && shasum -a 256 "$1" | cut -c1-16; }
line() { if [ -n "$3" ] && [ "$3" = "$4" ]; then r=SAME; else r=DIFFERENT; bad=1; fi; echo "$1 $2 expect=${3:-missing} got=${4:-missing} $r"; }
for run in "$@"; do
  for f in final/nl/$TOP.nl.v final/pnl/$TOP.pnl.v final/def/$TOP.def final/odb/$TOP.odb; do
    line "$run" "$f" "$(sha "$EXPECT/$f")" "$(sha "$run/$f")"
  done
  line "$run" gds_notime "$(gdsn "$EXPECT/final/gds/$TOP.gds")" "$(gdsn "$run/final/gds/$TOP.gds")"
  for c in max nom min; do
    fe=$(ls "$EXPECT"/final/spef/${c}*/*.spef 2>/dev/null | head -1); fg=$(ls "$run"/final/spef/${c}*/*.spef 2>/dev/null | head -1)
    line "$run" "spef_nodate_$c" "$(nodate "$fe")" "$(nodate "$fg")"
  done
  m=$(python3 -I - "$EXPECT/final/metrics.json" "$run/final/metrics.json" <<'PY'
import json, sys
try:
    a, b = (json.load(open(p)) for p in sys.argv[1:3])
except Exception as e:
    print('unreadable'); sys.exit()
d = sorted(k for k in set(a) | set(b) if a.get(k, '<absent>') != b.get(k, '<absent>'))
print(f'{len(a)}_keys_equal' if a and not d else f'{len(d)}_of_{len(set(a) | set(b))}_keys_differ:{",".join(d[:4])}')
PY
)
  line "$run" metrics "$(python3 -I -c 'import json,sys; print(str(len(json.load(open(sys.argv[1])))) + "_keys_equal")' "$EXPECT/final/metrics.json" 2>/dev/null)" "$m"
  ce="$EXPECT/../../src/config_merged.json"; cg="$run/../../src/config_merged.json"
  if [ -f "$ce" ] && [ -f "$cg" ]; then line "$run" config_merged "$(sha "$ce")" "$(sha "$cg")"
  else echo "$run config_merged: not compared (the file is missing in $([ -f "$ce" ] || echo 'the expected mirror ')$([ -f "$cg" ] || echo 'this mirror'))"; fi
done
exit $bad
