#!/bin/bash
# Controls for pd_flow/scripts/regress.sh after the verifier's finding FS7 (waived_verify/stage6/review.txt):
# the "blocks" suite read only the last block's results.xml, and only for "<failure".
# usage: controls_regress.sh <repo> <an export of a commit whose tests pass> <scratch dir (new)>
# Part 1: a stub `make` that always exits 0 and writes a failing results.xml for the block max_reg (not the last
#         block), as cocotb's make does when it does not pass the test result on. The old script (git 1efde836)
#         must show the gap (blocks rc=0), the new one must fail the suite.
# Part 2: xml_ok.py, the check the new script writes: failure, error, no testcase, no file.
# Part 3: the new script on the real export passes 6 of 6; with the comparison in src/max_reg.v inverted, it fails.
# Prints one line per case with OK or WRONG, then ALL-AS-INTENDED or the number of wrong cases.
set -uo pipefail
REPO="${1:?}"; GOOD="${2:?}"; W="${3:?}"; wrong=0
[ ! -e "$W" ] || { echo "the scratch dir exists: $W" >&2; exit 2; }
mkdir -p "$W/stub/bin" "$W/logs"
say() { local v=OK; [ "$2" = "$3" ] || { v=WRONG; wrong=$((wrong+1)); }; echo "$1 expected=$2 got=$3 $v${4:+ :: $4}"; }
xml() { # <file> <testcase body>
  printf '<testsuites name="results">\n<testsuite name="all" package="all">\n<testcase name="t" classname="c" time="0">%s</testcase>\n</testsuite>\n</testsuites>\n' "$2" > "$1"; }
cat > "$W/stub/bin/make" <<'MK'
#!/bin/bash
# stub: always exit 0; results.xml fails for the target max_reg, passes for everything else
body=""; for a in "$@"; do [ "$a" = max_reg ] && body='<failure message="stub"/>'; done
printf '<testsuites name="results">\n<testsuite name="all" package="all">\n<testcase name="t" classname="c" time="0">%s</testcase>\n</testsuite>\n</testsuites>\n' "$body" > results.xml
exit 0
MK
chmod 755 "$W/stub/bin/make"
echo "== 1 a failing block that is not the last one, make exits 0 (stub)"
for v in old new; do
  rm -rf "$W/stub/$v"; mkdir -p "$W/stub/$v/pd_flow/scripts"; cp -R "$GOOD/src" "$GOOD/test" "$GOOD/python" "$W/stub/$v/"
  if [ $v = old ]; then git -C "$REPO" show 1efde836:pd_flow/scripts/regress.sh > "$W/stub/$v/pd_flow/scripts/regress.sh"
  else cp "$REPO/pd_flow/scripts/regress.sh" "$W/stub/$v/pd_flow/scripts/regress.sh"; fi
  PATH="$W/stub/bin:$PATH" bash "$W/stub/$v/pd_flow/scripts/regress.sh" "$W/logs/stub_$v" > "$W/logs/stub_$v.console" 2>&1
  b="$(grep '^blocks ' "$W/logs/stub_$v/SUMMARY" | awk '{print $2}')"
  [ $v = old ] && say S01_old_script_blocks_suite "rc=0" "$b" "the gap: the failing max_reg result is overwritten by exp_lut's"
  [ $v = new ] && say S02_new_script_blocks_suite "rc=1" "$b" "$(grep -h 'failed or errored' "$W/logs/stub_$v/blocks.log" | tail -1 | sed 's/^[^:]*: //')"
done
echo "== 2 xml_ok.py"
X="$W/logs/stub_new/xml_ok.py"; PYX=/usr/local/bin/python3
t() { "$PYX" -I "$X" "$2" > "$W/logs/$1.out" 2>&1; local rc=$?; [ $rc -ne 0 ] && rc=fail || rc=pass; say "$1" "$3" "$rc" "$(tail -1 "$W/logs/$1.out" | sed 's/^[^:]*: //' | cut -c1-90)"; }
xml "$W/x_pass.xml" ""; t X01_one_passing_testcase "$W/x_pass.xml" pass
xml "$W/x_fail.xml" '<failure message="m"/>'; t X02_failure "$W/x_fail.xml" fail
xml "$W/x_err.xml" '<error message="m"/>'; t X03_error "$W/x_err.xml" fail
printf '<testsuites name="results">\n<testsuite name="all" package="all">\n</testsuite>\n</testsuites>\n' > "$W/x_none.xml"; t X04_no_testcase "$W/x_none.xml" fail
printf '<testsuites name="results">\n<testsuite name="all" package="all" errors="1">\n<testcase name="t" classname="c" time="0"></testcase>\n</testsuite>\n</testsuites>\n' > "$W/x_attr.xml"; t X05_suite_error_counter "$W/x_attr.xml" fail
t X06_no_file "$W/does_not_exist.xml" fail
echo "== 3 the new script on real trees"
for v in good mutant; do
  rm -rf "$W/real_$v"; mkdir -p "$W/real_$v/pd_flow/scripts"; cp -R "$GOOD/src" "$GOOD/test" "$GOOD/python" "$W/real_$v/"; rm -rf "$W/real_$v/test/sim_build" "$W/real_$v/test/blocks/sim_build"
  cp "$REPO/pd_flow/scripts/regress.sh" "$W/real_$v/pd_flow/scripts/regress.sh"
  if [ $v = mutant ]; then python3 -I - "$W/real_$v/src/max_reg.v" <<'PY' || { echo "the mutation could not be made: WRONG"; wrong=$((wrong+1)); }
import sys
p = sys.argv[1]; s = open(p).read(); old = "S_in > M"; assert s.count(old) == 1; open(p, "w").write(s.replace(old, "S_in < M"))
PY
  fi
  bash "$W/real_$v/pd_flow/scripts/regress.sh" "$W/logs/real_$v" > "$W/logs/real_$v.console" 2>&1; rc=$?
  ok=$(grep -c ' rc=0 ' "$W/logs/real_$v/SUMMARY")
  [ $v = good ] && say T01_export_as_is "rc=0, 6 of 6" "rc=$rc, $ok of 6" "$(tr '\n' ';' < "$W/logs/real_$v/SUMMARY")"
  [ $v = mutant ] && say T02_max_reg_comparison_inverted "fails, blocks fails" "$([ $rc -ne 0 ] && echo fails || echo passes), blocks $(grep -q '^blocks rc=0 ' "$W/logs/real_$v/SUMMARY" && echo passes || echo fails)" "$(tr '\n' ';' < "$W/logs/real_$v/SUMMARY")"
done
[ $wrong -eq 0 ] && echo "ALL-AS-INTENDED" || echo "WRONG CASES: $wrong"
exit $wrong
