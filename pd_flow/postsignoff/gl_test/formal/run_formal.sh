#!/bin/bash
# Formal checks of pd_flow/postsignoff/gl_test (two copies of the src/ top, free power-up states).
# Usage: run_formal.sh <scratch_dir>   (a space-free directory; the sources are copied there)
# Expected: window w3k PASS, w2 FAIL (counterexample), c2 cover reached;
#           proto c PASS, m PASS, nocfg FAIL, io0 FAIL, cov both covers reached,
#           covm c_cmd reached and c_cont unreached (exit FAIL, see proto.sby);
#           mutant (divider result not reset) mut_m FAIL, mut_mb FAIL.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../../../.." && pwd)"
W="${1:?scratch dir}"; mkdir -p "$W/rtl" "$W/mut/rtl"; W="$(cd "$W" && pwd)"
case "$W" in *" "*) echo "scratch dir must not contain spaces"; exit 2;; esac
export PATH="/Library/Frameworks/Python.framework/Versions/3.12/bin:$HOME/.local/bin:/opt/homebrew/bin:$PATH"
SBY="/usr/local/bin/python3 $HOME/.local/bin/sby"
FILES="project.v attention_controller.sv mac_unit.v ripple_add.v max_reg.v exp_lut.v divider.v"
for f in $FILES; do cp "$ROOT/src/$f" "$W/rtl/"; cp "$ROOT/src/$f" "$W/mut/rtl/"; done
cp "$HERE"/chip_miter.sv "$HERE"/chip_miter_taps.ys "$HERE"/chip_miter_wlemmas.ys "$HERE"/window.sby \
   "$HERE"/chip_proto.sv "$HERE"/proto_taps.ys "$HERE"/proto.sby "$W/"
cp "$HERE"/chip_proto.sv "$HERE"/proto_taps.ys "$HERE"/proto_mut.sby "$W/mut/"
( cd "$W/mut/rtl" && patch -s divider.v < "$HERE/mut_divider_result_noreset.diff" ) || { echo "mutant patch failed"; exit 2; }
( cd "$W" && shasum -a 256 rtl/* chip_miter.sv chip_proto.sv mut/rtl/divider.v ) > "$W/inputs.sha256"
: > "$W/SUMMARY"
run() { # dir sbyfile task
    ( cd "$1" && rm -rf "${2%.sby}_$3" && $SBY -f "$2" "$3" > "${2%.sby}_$3.console.log" 2>&1 )
    local rc=$?
    echo "${2%.sby} $3 rc=$rc: $(grep -hE 'summary:   (failed|reached)|unreached cover|successful proof' "$1/${2%.sby}_$3.console.log" | sed -e 's/.*summary: *//' | tr '\n' ';')" >> "$W/SUMMARY"
}
for t in w3k w2 c2; do run "$W" window.sby $t; done
for t in c m nocfg io0 cov covm; do run "$W" proto.sby $t; done
for t in mut_m mut_mb; do run "$W/mut" proto_mut.sby $t; done
cat "$W/SUMMARY"
