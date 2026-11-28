#!/bin/bash
# Full existing regression, suites run in parallel (independent simulators).
# Usage: regress.sh <log_dir>   (run from anywhere; tests use the project's src/)
# Exit status is non-zero if any suite fails. Summary in <log_dir>/SUMMARY.
# cocotb's make exits 0 when tests fail, so each results.xml is checked: after every block, as CI's test.yaml
# does, and for a failure or an error in any testcase (xml_ok.py below; the verifier's finding FS7,
# waived_verify/stage6/review.txt: until then only the last block's file was read, for "<failure" alone).
set -u
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
LOG="${1:?log dir}"; mkdir -p "$LOG"; LOG="$(cd "$LOG" && pwd)"
export PATH="/Library/Frameworks/Python.framework/Versions/3.12/bin:$HOME/.local/bin:/opt/homebrew/bin:$PATH"
PY=/usr/local/bin/python3
cd "$ROOT"

run() { # name, command...
    local name=$1; shift
    local t0=$(date +%s)
    ( "$@" ) > "$LOG/$name.log" 2>&1
    local rc=$?
    echo "$name rc=$rc $(( $(date +%s) - t0 ))s" >> "$LOG/SUMMARY"
}
: > "$LOG/SUMMARY"
cat > "$LOG/xml_ok.py" <<'PYEOF'
"""One cocotb results.xml: it exists, holds at least one testcase, and none failed or errored."""
import sys
import xml.etree.ElementTree as ET
root = ET.parse(sys.argv[1]).getroot()
cases = list(root.iter('testcase'))
bad = [c.get('name') for c in cases if any(ch.tag in ('failure', 'error') for ch in c.iter())]
suites = [root] if root.tag == 'testsuite' else list(root.iter('testsuite'))
counted = sum(int(s.get(k) or 0) for s in suites for k in ('failures', 'errors'))
print(f'{sys.argv[1]}: {len(cases)} testcases, {len(bad)} failed or errored {bad}, suite counters {counted}')
sys.exit(0 if cases and not bad and not counted else 1)
PYEOF
export PY LOG
run python   $PY -m pytest -q python/test_attention_model.py &
run divider  $PY test/divider/run.py &
run controller $PY test/controller/run.py &
run top      $PY test/top/run.py &
run blocks   bash -c 'cd test/blocks && rm -rf sim_build && for b in mac_unit max_reg exp_lut; do rm -f results.xml; make $b && "$PY" -I "$LOG/xml_ok.py" results.xml || exit 1; done' &
run tt_make  bash -c 'cd test && rm -rf sim_build results.xml && make -B && "$PY" -I "$LOG/xml_ok.py" results.xml' &
wait
sort "$LOG/SUMMARY" -o "$LOG/SUMMARY"
cat "$LOG/SUMMARY"
! grep -qv " rc=0 " "$LOG/SUMMARY"
