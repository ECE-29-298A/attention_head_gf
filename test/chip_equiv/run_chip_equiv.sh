#!/bin/bash
# Full-chip equivalence: a post-route netlist of a harden (final/nl/<top>.nl.v, no power pins) against the RTL top
# built from an RTL directory (default: the repo's src/).
#
# Copied from branch physical-design (pd_flow/final_assembly/eqy_chip/run_chip_equiv.sh, the script the signoffs
# ran) on 2026-12-09. The method is unchanged; only paths changed: the repo root, extract_cells.py (now next to this
# script), the work directory, and the tools and PDK path, which can now be overridden (PYTHON, EQY, PDKSC).
#
# Method (the frozen contracts' eqy_rtl recipe, applied to the whole tile):
#   - gate view: the netlist minus its portless filler/endcap/tap instances (no logic), plus the GF180 7-track Verilog
#     models of the combinational cells and liberty models of the flops, built by extract_cells.py;
#   - EQY, strategy sat, depth 1: every port and every register bit is matched by name (the netlist keeps the RTL
#     register names on the flop Q nets), and the next-state and output functions are proven equal from ANY common
#     state. That is an unbounded equivalence that also fixes the power-up behaviour (no reset or init needed);
#   - all matched entities are merged into ONE partition (as the controller contract does): with separate partitions
#     a matched name that the netlist reads internally (e.g. an output port net) becomes a free cut point and gives
#     spurious failures on a correct netlist. Pass 1 learns the matched names, pass 2 proves with the merge.
#   - fails closed: init attributes are rejected, and the script also checks that every netlist flop is matched.
# It does not compare which net clocks a flop; clk_cone_check.py covers that.
# Negative control: NEGCTL=1 swaps I0/I1 of the first mux2_1 in the netlist; the run must then FAIL.
# usage: run_chip_equiv.sh <run_dir (…/runs/wokwi)> <out_dir> [rtl_dir]
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
RUN="$(cd "$1" && pwd)"; OUT="$2"; mkdir -p "$OUT"; OUT="$(cd "$OUT" && pwd)"; RTL="$(cd "${3:-$ROOT/src}" && pwd)"
export PATH="/Library/Frameworks/Python.framework/Versions/3.12/bin:$HOME/.local/bin:/opt/homebrew/bin:$PATH"
if [ -z "${PYTHON:-}" ]; then
  if [ -x /usr/local/bin/python3 ]; then PYTHON=/usr/local/bin/python3; else PYTHON=python3; fi
fi
EQY="${EQY:-$(command -v eqy || echo "$HOME/.local/bin/eqy")}"
PDKSC="${PDKSC:-$HOME/ttsetup/pdk/ciel/gf180mcu/versions/54435919abffb937387ec956209f9cf5fd2dfbee/gf180mcuD/libs.ref/gf180mcu_fd_sc_mcu7t5v0}"
[ -d "$PDKSC/verilog" ] || { echo "PDK cell library not found: $PDKSC (set PDKSC)"; exit 2; }
run_eqy() { if head -n 1 "$EQY" | grep -q python; then "$PYTHON" "$EQY" "$@"; else "$EQY" "$@"; fi; }
W=$(mktemp -d "${TMPDIR:-/tmp}/chipeq.XXXXXX"); trap 'rm -rf "$W"' EXIT
FILES="project.v attention_controller.sv mac_unit.v ripple_add.v max_reg.v exp_lut.v divider.v"
for f in $FILES; do cp "$RTL/$f" "$W/" || { echo "missing RTL file $RTL/$f"; exit 2; }; done
NL=$(ls "$RUN"/final/nl/*.nl.v)
grep -v -E "^ gf180mcu_fd_sc_mcu7t5v0__(fill|endcap|filltie)[a-z_0-9]* [^ ]+ \(\);" "$NL" > "$W/chip.nl.v"
if [ -n "${NEGCTL:-}" ]; then
  "$PYTHON" - "$W/chip.nl.v" <<'PY'
import re, sys
p = sys.argv[1]; s = open(p).read()
m = re.search(r"gf180mcu_fd_sc_mcu7t5v0__mux2_1 (\S+) \(\.I0\(([^)]*)\),\s*\.I1\(([^)]*)\),", s)
assert m, "no mux2_1"
s = s[:m.start()] + m.group(0).replace(f".I0({m.group(2)})", "\0").replace(f".I1({m.group(3)})", f".I1({m.group(2)})").replace("\0", f".I0({m.group(3)})") + s[m.end():]
open(p, "w").write(s); print("NEGCTL: swapped I0/I1 of", m.group(1))
PY
fi
( cd "$W" && shasum -a 256 $FILES chip.nl.v; echo "rtl dir: $RTL"; echo "source netlist: $NL"; shasum -a 256 "$NL" ) > "$OUT/inputs.sha256"
"$PYTHON" "$HERE/extract_cells.py" "$W/chip.nl.v" "$PDKSC/verilog" \
    "$PDKSC/lib/gf180mcu_fd_sc_mcu7t5v0__tt_025C_3v30.lib" "$W/chip_sim.v" "$W/chip_fv.v" > "$OUT/extract_cells.log" 2>&1 \
    || { echo "extract failed"; exit 2; }
write_eqy() { # $1 = partition section
cat > "$W/chip.eqy" <<EOF
[gold]
read_verilog -sv $FILES
hierarchy -check -top tt_um_attention_head_gf
proc -norom
flatten
select -assert-none a:init
prep -top tt_um_attention_head_gf
dffunmap
splitnets
opt_clean

[gate]
read_verilog -sv chip_fv.v
hierarchy -check -top tt_um_attention_head_gf
proc -norom; flatten; opt_clean
select -assert-none a:init
prep -top tt_um_attention_head_gf
dffunmap

$1
[strategy sat]
use sat
depth 1
EOF
}
write_eqy ""
( cd "$W" && rm -rf chip && run_eqy -f chip.eqy > pass1.out 2>&1 )
[ -f "$W/chip/matched.ids" ] || { echo "pass 1 did not match"; cp "$W/pass1.out" "$OUT/"; exit 2; }
PART=$("$PYTHON" - "$W/chip/matched.ids" <<'PY'
import sys
ents = [l.split()[1] for l in open(sys.argv[1]) if l.strip() and not l.startswith('#')]
first = 'core.state[0]'; assert first in ents
print('[partition *]'); [print(f'merge {first} {e}') for e in ents if e != first]
PY
)
write_eqy "$PART"
cp "$W/chip.eqy" "$OUT/chip.eqy"; cp "$W/chip/matched.ids" "$OUT/matched.ids"
( cd "$W" && rm -rf chip && run_eqy -f chip.eqy > "$OUT/eqy.log" 2>&1 ); rc=$?
# every flop of the netlist must be a matched entity (no free, unmatched state)
grep -A6 -E "gf180mcu_fd_sc_mcu7t5v0__dff[a-z0-9_]* " "$W/chip.nl.v" | grep -o "\.Q([^)]*)" | sed -E 's/\.Q\(\\?//; s/ ?\)$//; s/ +$//' | sort -u > "$OUT/netlist_flops.txt"
grep -v '^#' "$OUT/matched.ids" | awk '{print $3}' | sort -u > "$W/m.txt"
UNM=$(comm -23 "$OUT/netlist_flops.txt" "$W/m.txt" | wc -l | tr -d ' ')
NF=$(wc -l < "$OUT/netlist_flops.txt" | tr -d ' ')
echo "eqy_rc=$rc netlist_flops=$NF unmatched_flops=$UNM matched_entities=$(wc -l < "$W/m.txt" | tr -d ' ') negctl=${NEGCTL:-0}" | tee "$OUT/RESULT"
tail -3 "$OUT/eqy.log"
[ "$rc" = 0 ] && [ "$UNM" = 0 ]
