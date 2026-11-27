#!/bin/bash
# gl_verify: run one GL variant in a scratch copy.
# usage: run_variant.sh <workdir> <netlist.pnl.v> <test.py> <tb.v> <pdk_root> <log> [extra make args...]
set -u
W="$1"; NL="$2"; TP="$3"; TB="$4"; PR="$5"; LOG="$6"; shift 6
export PATH="${VENV:+$VENV/bin:}/Library/Frameworks/Python.framework/Versions/3.12/bin:$HOME/.local/bin:/opt/homebrew/bin:$PATH"
REPO="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf"
rm -rf "$W"; mkdir -p "$W"
( cd "$REPO" && git archive HEAD src test python ) | tar -x -C "$W"
cp "$NL" "$W/test/gate_level_netlist.v"
cp "$TP" "$W/test/top/test_top_qspi.py"
cp "$TB" "$W/test/tb.v"
cd "$W/test" && rm -f tb.fst results.xml
start=$(date +%s)
PDK_ROOT="$PR" make -B GATES=yes "$@" > "$LOG" 2>&1
rc=$?
echo "GLV_RC=$rc GLV_SECONDS=$(( $(date +%s) - start ))" >> "$LOG"
grep -E "^\s+\*\* (TESTS|top\.)" "$LOG" | sed 's/^ *//' >> "$LOG.summary"
python3 - "$W/test/results.xml" >> "$LOG.summary" <<'PY'
import sys, xml.etree.ElementTree as ET
try:
    r = ET.parse(sys.argv[1]).getroot()
    for tc in r.iter('testcase'):
        st = 'FAIL' if tc.find('failure') is not None or tc.find('error') is not None else ('SKIP' if tc.find('skipped') is not None else 'PASS')
        print('RESULT', tc.get('name'), st, tc.get('sim_time_ns'))
except Exception as e:
    print('RESULT none', e)
PY
