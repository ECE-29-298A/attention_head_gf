#!/bin/bash
# verify.sh <cand_dir> [bridge] [notests]: provisional checks for an attention_controller / top candidate
# (no frozen contract yet; verif/ and review/ not read).
#  1. Verilator -Wall lint of the chip top (wc_ref2 neighbours + candidate files) and of the controller alone at
#     OUTPUTS = 8, 4, 2; warning counts compared with the golden's.
#  2. Equivalence vs the immutable golden snapshot:
#       default : EQY on the flattened chip top at OUTPUTS = 8, 4, 2 (eqy_top.eqy.in: SAT depth 1, all flops by name)
#       bridge  : observer bridge at OUTPUTS = 8, 4, 2 for re-encoded / merged state: bridge/run_bridge.sh (Yosys
#                 equiv_induct + reset base case) and bridge/run_eqy_bridge.sh (EQY, one partition, SAT depth 1)
#  3. Existing tests, unmodified, in a temp copy of the repo layout with src/ = wc_ref2 sources + candidate:
#     test/controller/run.py, test/top/run.py, test/divider/run.py, test/blocks (make mac_unit max_reg exp_lut, OUTPUTS=8), test/ (make -B).
set -u
export PATH="/Library/Frameworks/Python.framework/Versions/3.12/bin:$HOME/.local/bin:/opt/homebrew/bin:$PATH"
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../../../.." && pwd)"
C="$(cd "$1" && pwd)"; NAME=$(basename "$C"); MODE="${2:-}"
S=/Users/samuelzhang/ttharden/wc_ref2/src; G="$HERE/../snapshot"
D="$HERE/runs/$NAME"; mkdir -p "$D"; rm -rf "$D/eqy_O"* "$D/tests" "$D/lint"*; mkdir -p "$D/tests" "$D/lint"
T="$(mktemp -d "${TMPDIR:-/tmp}/ac_opt.XXXXXX")"
mkdir "$T/c" "$T/g"
for f in project.v attention_controller.sv mac_unit.v ripple_add.v max_reg.v exp_lut.v divider.v; do cp "$S/$f" "$T/c/"; cp "$S/$f" "$T/g/"; done
cp "$G/attention_controller.sv" "$G/project.v" "$T/g/"
for f in attention_controller.sv project.v; do [ -f "$C/$f" ] && cp "$C/$f" "$T/c/"; done
LINT=""
for side in g c; do
    (cd "$T/$side" && verilator --lint-only -Wall --top-module tt_um_attention_head_gf project.v attention_controller.sv mac_unit.v ripple_add.v max_reg.v exp_lut.v divider.v > lint_top.log 2>&1; echo "rc=$?" >> lint_top.log)
    for O in 8 4 2; do
        (cd "$T/$side" && verilator --lint-only -Wall -GOUTPUTS=$O --top-module attention_controller attention_controller.sv mac_unit.v ripple_add.v max_reg.v exp_lut.v divider.v > lint_O$O.log 2>&1; echo "rc=$?" >> lint_O$O.log)
    done
    cp "$T/$side"/lint_*.log "$D/lint/" 2>/dev/null; for l in "$D"/lint/lint_*.log; do [ "$side" = g ] && mv "$l" "${l%.log}.golden.log" 2>/dev/null; done
done
for l in top O8 O4 O2; do
    LINT="$LINT $l:$(tail -1 "$D/lint/lint_$l.log"),w=$(grep -c '^%Warning' "$D/lint/lint_$l.log")(gold $(grep -c '^%Warning' "$D/lint/lint_$l.golden.log"))"
done
EQ=""
if [ "$MODE" = bridge ]; then
    for O in 8 4 2; do EQ="$EQ | $("$HERE/bridge/run_bridge.sh" "$C" $O | sed "s/^$NAME //") $("$HERE/bridge/run_eqy_bridge.sh" "$C" $O | sed "s/^$NAME O$O: //")"; done
else
    for O in 8 4 2; do
        E="$T/e$O"; mkdir "$E"
        for f in mac_unit.v ripple_add.v max_reg.v exp_lut.v divider.v; do cp "$S/$f" "$E/"; done
        cp "$T/g/project.v" "$E/gold_project.v"; cp "$T/g/attention_controller.sv" "$E/gold_ac.sv"
        cp "$T/c/project.v" "$E/gate_project.v"; cp "$T/c/attention_controller.sv" "$E/gate_ac.sv"
        sed "s/@O@/$O/g" "$HERE/eqy_top.eqy.in" > "$E/eq.eqy"
        (cd "$E" && timeout 2400 /usr/local/bin/python3 "$HOME/.local/bin/eqy" -j 1 -f eq.eqy > eqy.log 2>&1)
        mkdir -p "$D/eqy_O$O"; cp "$E/eqy.log" "$E/eq.eqy" "$D/eqy_O$O/"
        EQ="$EQ O$O:$(grep -o 'DONE ([A-Z]*' "$D/eqy_O$O/eqy.log" | tail -1 | tr -d '(' | sed 's/DONE //')/$(grep -c 'Successfully proved equivalence of partition' "$D/eqy_O$O/eqy.log")p/$(grep -ci 'failed to prove\|unknown' "$D/eqy_O$O/eqy.log")bad"
    done
fi
TS=""
if [ "${3:-}" != notests ]; then
    mkdir -p "$T/r/src" "$T/r/python"
    cp -R "$ROOT/test" "$T/r/test"; rm -rf "$T/r/test/sim_build" "$T/r/test/blocks/sim_build" "$T/r/test/results.xml" "$T/r/test/blocks/results.xml"
    cp -R "$ROOT/python/src" "$T/r/python/src"
    [ -f "$ROOT/info.yaml" ] && cp "$ROOT/info.yaml" "$T/r/"
    cp "$T"/c/* "$T/r/src/"; rm -f "$T"/r/src/lint_*.log
    for t in controller top divider; do
        (cd "$T/r" && timeout 1800 /usr/local/bin/python3 test/$t/run.py > "$D/tests/$t.log" 2>&1; echo "rc=$?" >> "$D/tests/$t.log")
        TS="$TS $t:$(tail -1 "$D/tests/$t.log")"
    done
    (cd "$T/r/test/blocks" && OUTPUTS=8 timeout 1200 make mac_unit max_reg exp_lut > "$D/tests/blocks.log" 2>&1; rc=$?; grep -q "<failure" results.xml && rc=99; echo "rc=$rc" >> "$D/tests/blocks.log")
    TS="$TS blocks:$(tail -1 "$D/tests/blocks.log")"
    (cd "$T/r/test" && timeout 1800 make -B > "$D/tests/tt_make.log" 2>&1; rc=$?; grep -q "<failure" results.xml && rc=99; echo "rc=$rc" >> "$D/tests/tt_make.log")
    TS="$TS tt_make:$(tail -1 "$D/tests/tt_make.log")"
fi
rm -rf "$T"
echo "$NAME lint=[$LINT ] eq=[$EQ ] tests=[$TS ]"
