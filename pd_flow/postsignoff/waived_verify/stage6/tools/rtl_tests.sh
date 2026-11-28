#!/bin/bash
# Verifier stage 6, A.1/A.2 behaviour check: the RTL test workflow (.github/workflows/test.yaml of the submission
# branch: top cocotb test, block tests, controller test, divider test) on an export of <old> and of <new>, with
# CI's Python packages (test/requirements.txt: cocotb 2.1.0, pytest 8.4.2), the same seed, natively (iverilog 13,
# verilator 5). For <old> the step the branch removed (make -C test/spi_byte test lint) is also run, for the record.
# usage: rtl_tests.sh <repo> <old commit> <new commit> <new work dir ~/ttharden/wvv_*>
# Writes <work>/<tag>/steps.txt (step, rc) and <work>/<tag>/*.results.xml; prints the comparison.
set -u
REPO="$1"; OLD="$2"; NEW="$3"; W="$4"
mkdir "$W" || exit 2
/Library/Frameworks/Python.framework/Versions/3.12/bin/python3 -m venv "$W/venv" || exit 2
git -C "$REPO" show "$NEW:test/requirements.txt" > "$W/requirements.txt"
"$W/venv/bin/pip" install -q -r "$W/requirements.txt" > "$W/pip.log" 2>&1 || { echo "pip failed"; tail -5 "$W/pip.log"; exit 2; }
"$W/venv/bin/pip" freeze > "$W/pip_freeze.txt"
export PATH="$W/venv/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin" COCOTB_RANDOM_SEED=1 PYTHONDONTWRITEBYTECODE=1
echo "iverilog: $(iverilog -V 2>&1 | head -1); verilator: $(verilator --version 2>&1); cocotb: $(cocotb-config --version)"
for tag in old new; do
  c=$OLD; [ $tag = new ] && c=$NEW
  D="$W/$tag"; mkdir -p "$D/tree"; git -C "$REPO" archive "$c" .github test src python info.yaml | tar -x -C "$D/tree"
  T="$D/tree"; : > "$D/steps.txt"
  st() { echo "$1 rc=$2" >> "$D/steps.txt"; }
  ( cd "$T/test" && make clean > /dev/null 2>&1; make > "$D/top.log" 2>&1; python -m cocotb_tools.check_results results.xml >> "$D/top.log" 2>&1 ); st top $?
  cp "$T/test/results.xml" "$D/top.results.xml" 2>/dev/null
  for b in mac_unit max_reg exp_lut; do
    ( cd "$T/test/blocks" && rm -rf "sim_build/$b" results.xml && make $b > "$D/block_$b.log" 2>&1 && python -m cocotb_tools.check_results results.xml >> "$D/block_$b.log" 2>&1 ); st "block_$b" $?
    cp "$T/test/blocks/results.xml" "$D/block_$b.results.xml" 2>/dev/null
  done
  ( cd "$T" && python test/controller/run.py > "$D/controller.log" 2>&1 ); st controller $?
  ( cd "$T" && python test/divider/run.py > "$D/divider.log" 2>&1 ); st divider $?
  if [ $tag = old ] && [ -d "$T/test/spi_byte" ]; then ( cd "$T" && make -C test/spi_byte test lint > "$D/spi_byte.log" 2>&1 ); st spi_byte_removed_step $?; fi
  echo "== $tag ($c)"; cat "$D/steps.txt"
done
python3 - "$W" <<'PY'
import os, re, sys, xml.etree.ElementTree as ET
w = sys.argv[1]
def cases(p):
    try:
        return [(t.get('classname'), t.get('name'), 'fail' if t.find('failure') is not None or t.find('error') is not None
                 else 'skip' if t.find('skipped') is not None else 'pass', t.get('sim_time_ns'))
                for t in ET.parse(p).getroot().iter('testcase')]
    except Exception as e:
        return [('unreadable', str(e))]
def mask(p):
    s = open(p, errors='replace').read()
    s = re.sub(r'/[^\s:]*/', '/', s)
    return [l for l in s.splitlines() if re.search(r'(PASS|FAIL|passed|failed|mismatch|error)', l, re.I)
            and not re.search(r'(real|wall|seconds|s/ns|ratio|TIME \(s\)|\d+\.\d+s)', l)]
ok = True
for f in ('top.results.xml', 'block_mac_unit.results.xml', 'block_max_reg.results.xml', 'block_exp_lut.results.xml'):
    a, b = cases(os.path.join(w, 'old', f)), cases(os.path.join(w, 'new', f))
    same = a == b and a and all(x[2] == 'pass' for x in a if x[2] != 'skip')
    ok &= bool(same)
    print(f"{'SAME' if same else 'DIFFERENT'}  {f}: {len(a)} testcases; outcomes and sim times " + ('equal' if a == b else f'old {a} new {b}'))
for f in ('controller.log', 'divider.log'):
    a, b = mask(os.path.join(w, 'old', f)), mask(os.path.join(w, 'new', f))
    print(f"{'SAME' if a == b else 'DIFFERENT'}  {f}: {len(a)} result lines (paths and run times masked)")
    ok &= a == b
sa = [l for l in open(os.path.join(w, 'old', 'steps.txt')).read().split('\n') if l and not l.startswith('spi_byte')]
sb = [l for l in open(os.path.join(w, 'new', 'steps.txt')).read().split('\n') if l]
print(f"{'SAME' if sa == sb else 'DIFFERENT'}  step results: old {sa} new {sb}")
ok &= sa == sb and all(l.endswith('rc=0') for l in sb)
print('RTL_TESTS: ' + ('PASS' if ok else 'FAIL'))
PY
