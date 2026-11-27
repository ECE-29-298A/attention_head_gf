#!/bin/bash
# A9 of acceptance.txt: the TT gate-level test (test/Makefile GATES=yes, as tt-gds-action's gl_test job runs it) on a
# harden's final/pnl netlist, in a scratch copy of that harden's own mirror (test/, src/, python/ untouched there).
# Writes <out_dir>/gl_signature.json: per testcase name, outcome, failure text (paths stripped) and sim time, plus
# the netlist sha256. With [ref_signature.json] it also compares outcome, failure text and sim time per testcase
# and prints SAME / DIFFERENT. (The HEAD test fails at 31 ns with X on the reference too - a test-bench reset issue
# that is under its own review - so "same outcome as the reference" is the criterion until that fix lands.)
# usage: [GL_PATCH=<patch>] [TEST_FROM=<mirror>] gl_test.sh <run_dir> <out_dir> [ref_signature.json]
# Stage-2 copy: TEST_FROM=<mirror> takes test/ (and python/) from that mirror instead of the run's own mirror, so a
# harden built from an older commit is tested with HEAD's committed test (c4643b6, 3 real reset edges). src/ still
# comes from the run's own mirror. The signature records which test/ tree was used (tree sha256).
set -uo pipefail
RUN="$(cd "${1:?run_dir}" && pwd)"; OUT="${2:?out_dir}"; REFSIG="${3:-}"
mkdir -p "$OUT"; OUT="$(cd "$OUT" && pwd)"
MIR="$(cd "$RUN/../.." && pwd)"
TOP=tt_um_attention_head_gf
PNL="$RUN/final/pnl/$TOP.pnl.v"; [ -f "$PNL" ] || { echo "missing $PNL" >&2; exit 2; }
export PDK=gf180mcuD PDK_ROOT=/Users/samuelzhang/ttsetup/pdk/ciel/gf180mcu/versions/54435919abffb937387ec956209f9cf5fd2dfbee
export PATH="/Library/Frameworks/Python.framework/Versions/3.12/bin:/opt/homebrew/bin:/usr/bin:/bin"
export COCOTB_RANDOM_SEED=${COCOTB_RANDOM_SEED:-1}   # fixed seed: reference and candidate get the same stimulus
W=$(mktemp -d /Users/samuelzhang/ttharden/wv_vt3_glt.XXXXXX)
mkdir -p "$W/tt_submission"
TSRC="${TEST_FROM:-$MIR}"; TSRC="$(cd "$TSRC" && pwd)"
rsync -a --exclude sim_build --exclude results.xml --exclude '*.vcd' --exclude '*.fst' --exclude __pycache__ "$TSRC/test/" "$W/test/"
rsync -a "$MIR/src/" "$W/src/"
[ -d "$TSRC/python" ] && rsync -a --exclude __pycache__ "$TSRC/python/" "$W/python/"
TREE=$( (cd "$W/test" && find . -type f | LC_ALL=C sort | xargs shasum -a 256) | shasum -a 256 | cut -c1-16)
echo "test/ from $TSRC (tree $TREE)"
cp "$PNL" "$W/tt_submission/$TOP.v"
cp "$W/tt_submission/$TOP.v" "$W/test/gate_level_netlist.v"
# optional: GL_PATCH=<patch> applies a test-bench patch to the SCRATCH copy only (e.g. the power-up patch
# pd_flow/postsignoff/gl_test/gl_test.patch while it is under review); the mirror's test/ is never changed.
if [ -n "${GL_PATCH:-}" ]; then
  ( cd "$W" && patch -p1 --forward < "$GL_PATCH" > "$W/patch.log" 2>&1 ) || { echo "GL_PATCH does not apply" >&2; cat "$W/patch.log" >&2; exit 2; }
  echo "applied $GL_PATCH ($(shasum -a 256 "$GL_PATCH" | cut -c1-16))"
fi
( cd "$W/test" && make clean >/dev/null 2>&1; GATES=yes make > "$W/gl_test.log" 2>&1 ); mrc=$?
cp "$W/gl_test.log" "$OUT/gl_test.log"; cp "$W/test/results.xml" "$OUT/results.xml" 2>/dev/null
python3 - "$W/test/results.xml" "$OUT/gl_signature.json" "$PNL" "$mrc" "$REFSIG" "$W/gl_test.log" "$TSRC" "$TREE" <<'PY'
import sys, json, hashlib, re, xml.etree.ElementTree as ET
res, out, pnl, mrc, refsig, logp, tsrc, tree = sys.argv[1:9]
log = open(logp, errors='replace').read()
fail_lines = re.findall(r'test_top_qspi\.py", line (\d+)', log)
sig = {'netlist_sha256': hashlib.sha256(open(pnl, 'rb').read()).hexdigest(), 'make_rc': int(mrc), 'tests': [],
       'test_from': tsrc, 'test_tree': tree}
try:
    root = ET.parse(res).getroot()
    for tc in root.iter('testcase'):
        st, msg = 'pass', ''
        for tag in ('failure', 'error', 'skipped'):
            e = tc.find(tag)
            if e is not None:
                st = {'failure': 'fail', 'error': 'error', 'skipped': 'skip'}[tag]
                msg = ' '.join(x for x in (e.get('error_type'), e.get('error_msg'), e.get('message'), e.text) if x)
                msg = re.sub(r'/[^ :]*/', '', msg)[:600]
        sig['tests'].append({'name': tc.get('name'), 'outcome': st, 'message': msg.strip(),
                             'sim_time_ns': tc.get('sim_time_ns'), 'ratio_time': None})
except Exception as ex:
    sig['error'] = f'cannot read results.xml: {ex}'
sig['seed'] = __import__('os').environ.get('COCOTB_RANDOM_SEED')
sig['test_file_lines_in_tracebacks'] = fail_lines
json.dump(sig, open(out, 'w'), indent=1)
print('GL test:', ', '.join(f"{t['name']}={t['outcome']}@{t['sim_time_ns']}" for t in sig['tests']) or sig.get('error'))
if refsig:
    ref = json.load(open(refsig))
    key = lambda s: [(t['name'], t['outcome'], t['message'], t['sim_time_ns']) for t in s['tests']]
    same = key(ref) == key(sig) and 'error' not in sig and ref.get('test_file_lines_in_tracebacks') == sig.get('test_file_lines_in_tracebacks')
    if ref.get('test_tree') != sig.get('test_tree'):
        print('  test/ tree differs from the reference signature:', ref.get('test_tree'), sig.get('test_tree')); same = False
    if ref.get('test_file_lines_in_tracebacks') != sig.get('test_file_lines_in_tracebacks'):
        print('  traceback lines ref', ref.get('test_file_lines_in_tracebacks'), 'cand', sig.get('test_file_lines_in_tracebacks'))
    print('SAME as the reference signature' if same else 'DIFFERENT from the reference signature')
    for a, b in zip(key(ref), key(sig)):
        if a != b:
            print('  ref :', a); print('  cand:', b)
    sys.exit(0 if same else 1)
allpass = sig['tests'] and all(t['outcome'] in ('pass',) for t in sig['tests'])
sys.exit(0 if allpass else 1)
PY
rc=$?
echo "work dir $W (scratch)"
exit $rc
