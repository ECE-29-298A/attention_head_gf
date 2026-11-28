#!/bin/bash
# Controls for expect_compare.sh and for final_signoff.sh's argument checks.
# Version 4 (after the verifier's stage-6 review): the LEF is compared (E16), the expected run can be pinned by
# its recorded hashes (E17 to E22), and final_signoff.sh checks its tag, the reference pins and the evidence
# directory before it builds anything (F05 to F10).
# usage: controls_expect.sh <mirror of the shipped build> <mirror of an identical build> <mirror of another layout> <scratch dir>
#   e.g. ~/ttharden/orch_7026faf_arm64  ~/ttharden/wv_r3p_r3d_arm  ~/ttharden/orch_head_17808ff
# The first mirror must be named orch_<tag>_arm64 (F06 uses its tag as one that is in use).
# Prints one line per case: <case> expected rc=<n> got rc=<n> <OK|WRONG> and what differed, then ALL-AS-INTENDED.
set -uo pipefail
M="${1:?}"; SAME="${2:?}"; OTHER="${3:?}"; W="${4:?}"; HERE="$(cd "$(dirname "$0")/.." && pwd)"; REPO="$(cd "$HERE/../../.." && pwd)"
TOP=tt_um_attention_head_gf; wrong=0; mkdir -p "$W"
EC=(bash "$HERE/expect_compare.sh" "$REPO")
case_() { # <name> <expected rc> <command...>
  local name="$1" exp="$2"; shift 2
  "$@" > "$W/$name.out" 2>&1; local rc=$?
  local v=OK; [ "$rc" = "$exp" ] || { v=WRONG; wrong=$((wrong+1)); }
  echo "$name expected rc=$exp got rc=$rc $v :: $(grep -c ' SAME$' "$W/$name.out") SAME, $(grep -c ' DIFFERENT$' "$W/$name.out") DIFFERENT: $(grep ' DIFFERENT$' "$W/$name.out" | awk '{print $2}' | tr '\n' ' ')$(grep -h -E '^(REFUSED|usage|EXPECT|expected run pins|the tag|with a reference|the evidence|AMD64|not a commit)' "$W/$name.out" | head -1 | cut -c1-110)"
}
copy() { # <case>: a private copy of the shipped build's views under $W/<case>/runs/wokwi, with its config_merged.json
  rm -rf "$W/$1"; mkdir -p "$W/$1/runs/wokwi/final" "$W/$1/src"
  for d in nl pnl def odb gds lef spef; do cp -R "$M/runs/wokwi/final/$d" "$W/$1/runs/wokwi/final/"; done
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
copy E16; echo "# x" >> "$W/E16/runs/wokwi/final/lef/$TOP.lef"; case_ E16_only_the_lef_differs 1 "${EC[@]}" "$R" "$W/E16/runs/wokwi"
# the expected run pinned by its recorded hashes (the signed-off layout's; pd_flow/REPORT.md section 10)
PG=2b6f65fe97a2d3d605ad4be2b0fad8c562ce16c7e7589f6fba4c4ea06cb043bf; PN=faee98438c14315d803dff2ecba02a2334196062012615b4800b8f57366a7fb5
case_ E17_pinned_reference_identical_build 0 env EXPECT_GDS_NOTIME=$PG EXPECT_NL_SHA256=$PN "${EC[@]}" "$SAME/runs/wokwi" "$R"
# the verifier's EC3: a candidate of another layout, with a copy of itself passed as the expected run
rm -rf "$W/E18"; mkdir -p "$W/E18/runs/wokwi/final" "$W/E18/src"; for d in nl pnl def odb gds lef spef metrics.json; do cp -R "$OTHER/runs/wokwi/final/$d" "$W/E18/runs/wokwi/final/"; done; cp "$OTHER/src/config_merged.json" "$W/E18/src/"
case_ E18_copy_of_the_candidate_as_reference_no_pins 0 "${EC[@]}" "$W/E18/runs/wokwi" "$OTHER/runs/wokwi"
case_ E19_copy_of_the_candidate_as_reference_pinned 1 env EXPECT_GDS_NOTIME=$PG EXPECT_NL_SHA256=$PN "${EC[@]}" "$W/E18/runs/wokwi" "$OTHER/runs/wokwi"
case_ E20_wrong_netlist_pin 1 env EXPECT_GDS_NOTIME=$PG EXPECT_NL_SHA256=${PN%5}6 "${EC[@]}" "$SAME/runs/wokwi" "$R"
case_ E21_only_one_pin_given 2 env EXPECT_GDS_NOTIME=$PG "${EC[@]}" "$SAME/runs/wokwi" "$R"
case_ E22_malformed_pin 2 env EXPECT_GDS_NOTIME=2b6f65fe EXPECT_NL_SHA256=$PN "${EC[@]}" "$SAME/runs/wokwi" "$R"
echo "== final_signoff.sh argument checks (nothing is built)"
FS="$HERE/final_signoff.sh"
case_ F01_no_arguments 2 bash "$FS"
case_ F02_expect_unset 2 env -u EXPECT bash "$FS" "$REPO" ctl_x "$W/F02_ev"
case_ F03_expect_not_a_run 2 env EXPECT="$W" bash "$FS" "$REPO" ctl_x "$W/F03_ev"
rm -rf "$W"/F0*_ev "$W"/F10_ev
case_ F04_not_a_commit 2 env EXPECT=none REV=0000000000000000000000000000000000000000 bash "$FS" "$REPO" ctl_x "$W/F04_ev"
case_ F05_tag_with_other_characters 2 env EXPECT=none bash "$FS" "$REPO" 'ctl x/..' "$W/F05_ev"
case_ F06_tag_in_use 2 env EXPECT=none bash "$FS" "$REPO" "$(basename "$M" | sed 's/^orch_//; s/_arm64$//')" "$W/F06_ev"
case_ F07_reference_without_pins 2 env EXPECT="$R" bash "$FS" "$REPO" ctl_x "$W/F07_ev"
case_ F08_reference_with_a_malformed_pin 2 env EXPECT="$R" EXPECT_GDS_NOTIME=$PG EXPECT_NL_SHA256=xyz bash "$FS" "$REPO" ctl_x "$W/F08_ev"
mkdir -p "$W/F09_ev"; echo old > "$W/F09_ev/SUMMARY"; case_ F09_evidence_dir_not_empty 2 env EXPECT=none bash "$FS" "$REPO" ctl_x "$W/F09_ev"
case_ F10_wait_not_a_number 2 env EXPECT=none AMD64_WAIT_MIN=soon bash "$FS" "$REPO" ctl_x "$W/F10_ev"
ls -d "$HOME"/ttharden/orch_ctl_x_* > /dev/null 2>&1 && { echo "a control built something: $(ls -d "$HOME"/ttharden/orch_ctl_x_*) WRONG"; wrong=$((wrong+1)); }
[ $wrong -eq 0 ] && echo "ALL-AS-INTENDED" || echo "WRONG CASES: $wrong"
exit $wrong
