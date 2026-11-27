#!/bin/bash
# expect_compare.sh <repo> <expected run dir> <run dir>...
# Every layout view of each run must equal the expected (rehearsal) run's: netlist, powered netlist, DEF, ODB,
# GDS without its timestamps, and the three SPEFs without their *DATE line. Prints one line per view;
# exit 0 only if every view is SAME.
set -uo pipefail
REPO="$1"; EXPECT="$2"; shift 2
TOP=tt_um_attention_head_gf; bad=0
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
done
exit $bad
