#!/bin/bash
# Controls for expect_compare.sh and for final_signoff.sh's argument checks.
# usage: controls_expect.sh <mirror of the shipped build> <mirror of an identical build> <mirror of another layout> <scratch dir>
#   e.g. ~/ttharden/orch_7026faf_arm64  ~/ttharden/wv_r3p_r3d_arm  ~/ttharden/orch_head_17808ff
# Prints one line per case: <case> expected rc=<n> got rc=<n> <OK|WRONG> and what differed, then ALL-AS-INTENDED.
set -uo pipefail
M="${1:?}"; SAME="${2:?}"; OTHER="${3:?}"; W="${4:?}"; HERE="$(cd "$(dirname "$0")/.." && pwd)"; REPO="$(cd "$HERE/../../.." && pwd)"
TOP=tt_um_attention_head_gf; wrong=0; mkdir -p "$W"
EC=(bash "$HERE/expect_compare.sh" "$REPO")
case_() { # <name> <expected rc> <command...>
  local name="$1" exp="$2"; shift 2
  "$@" > "$W/$name.out" 2>&1; local rc=$?
  local v=OK; [ "$rc" = "$exp" ] || { v=WRONG; wrong=$((wrong+1)); }
  echo "$name expected rc=$exp got rc=$rc $v :: $(grep -c ' SAME$' "$W/$name.out") SAME, $(grep -c ' DIFFERENT$' "$W/$name.out") DIFFERENT: $(grep ' DIFFERENT$' "$W/$name.out" | awk '{print $2}' | tr '\n' ' ')$(grep -h -E '^(REFUSED|usage|EXPECT)' "$W/$name.out" | head -1 | cut -c1-70)"
}
copy() { # <case>: a private copy of the shipped build's views under $W/<case>/runs/wokwi, with its config_merged.json
  rm -rf "$W/$1"; mkdir -p "$W/$1/runs/wokwi/final" "$W/$1/src"
  for d in nl pnl def odb gds spef; do cp -R "$M/runs/wokwi/final/$d" "$W/$1/runs/wokwi/final/"; done
  cp "$M/runs/wokwi/final/metrics.json" "$W/$1/runs/wokwi/final/"; cp "$M/src/config_merged.json" "$W/$1/src/"
}
R="$M/runs/wokwi"
echo "== expect_compare.sh"
case_ E01_identical_build 0 "${EC[@]}" "$SAME/runs/wokwi" "$R"
case_ E02_other_layout 1 "${EC[@]}" "$OTHER/runs/wokwi" "$R"
case_ E03_no_run 2 "${EC[@]}" "$SAME/runs/wokwi"
case_ E04_run_is_the_reference 2 "${EC[@]}" "$R" "$R"
case_ E05_reference_without_gds 2 "${EC[@]}" "$W" "$R"
copy E06; case_ E06_private_copy 0 "${EC[@]}" "$R" "$W/E06/runs/wokwi"
copy E07; python3 -I - "$W/E07/runs/wokwi/final/metrics.json" <<'PY'
import json, sys
p = sys.argv[1]; m = json.load(open(p)); m['design__lint_warning__count'] += 1; json.dump(m, open(p, 'w'))
PY
case_ E07_one_metric_differs 1 "${EC[@]}" "$R" "$W/E07/runs/wokwi"
copy E08; rm "$W/E08/runs/wokwi/final/odb/$TOP.odb"; case_ E08_view_missing_in_run 1 "${EC[@]}" "$R" "$W/E08/runs/wokwi"
copy E09a; copy E09b; rm "$W/E09a/runs/wokwi/final/odb/$TOP.odb" "$W/E09b/runs/wokwi/final/odb/$TOP.odb"
case_ E09_view_missing_in_both 1 "${EC[@]}" "$W/E09a/runs/wokwi" "$W/E09b/runs/wokwi"
copy E10; echo " " >> "$W/E10/src/config_merged.json"; case_ E10_config_merged_differs 1 "${EC[@]}" "$R" "$W/E10/runs/wokwi"
copy E11; rm "$W/E11/src/config_merged.json"; case_ E11_config_merged_absent_is_not_compared 0 "${EC[@]}" "$R" "$W/E11/runs/wokwi"
copy E12; rm "$W/E12/runs/wokwi/final/metrics.json"; case_ E12_metrics_missing 1 "${EC[@]}" "$R" "$W/E12/runs/wokwi"
copy E13; f=$(ls "$W"/E13/runs/wokwi/final/spef/max*/*.spef | head -1); sed -i.bak '50s/$/ /' "$f"; rm "$f.bak"; case_ E13_spef_differs 1 "${EC[@]}" "$R" "$W/E13/runs/wokwi"
copy E14; f=$(ls "$W"/E14/runs/wokwi/final/spef/max*/*.spef | head -1); sed -i.bak 's/^\*DATE.*/*DATE "another day"/' "$f"; rm "$f.bak"; case_ E14_only_the_spef_date_differs 0 "${EC[@]}" "$R" "$W/E14/runs/wokwi"
case_ E15_two_runs_one_other_layout 1 "${EC[@]}" "$SAME/runs/wokwi" "$R" "$OTHER/runs/wokwi"
echo "== final_signoff.sh argument checks (nothing is built)"
FS="$HERE/final_signoff.sh"
case_ F01_no_arguments 2 bash "$FS"
case_ F02_expect_unset 2 env -u EXPECT bash "$FS" "$REPO" ctl_x "$W/F02_ev"
case_ F03_expect_not_a_run 2 env EXPECT="$W" bash "$FS" "$REPO" ctl_x "$W/F03_ev"
case_ F04_not_a_commit 2 env EXPECT=none REV=0000000000000000000000000000000000000000 bash "$FS" "$REPO" ctl_x "$W/F04_ev"
[ $wrong -eq 0 ] && echo "ALL-AS-INTENDED" || echo "WRONG CASES: $wrong"
exit $wrong
