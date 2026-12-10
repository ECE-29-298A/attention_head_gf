#!/usr/bin/env bash
# Tier A: formal top-level sequential equivalence, golden vs candidate.
# Usage: tier_a.sh   (env: FREEZE_SRC, FREEZE_INFO, FREEZE_BUILD, FREEZE_A_TIMEOUT,
#                     FREEZE_A_BMC_DEPTH, tool overrides; see common.sh)
# Exit 0 = PASS (proved), 1 = FAIL (counterexample / unproven / unsupported).
set -uo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
W="$FREEZE_BUILD/tier_a"
rm -rf "$W"; mkdir -p "$W"; cd "$W"   # everything below uses names relative to $W (paths may contain spaces)
FORMAL="$FREEZE_DIR/formal"
TIMEOUT="${FREEZE_A_TIMEOUT:-300}"
DEPTH="${FREEZE_A_BMC_DEPTH:-20}"
# the tempor branch of the proof relies on the BMC for the first cycles
case "$DEPTH" in ''|*[!0-9]*) echo "[tier A] FAIL: bad FREEZE_A_BMC_DEPTH"; exit 1 ;; esac
[ "$DEPTH" -ge 4 ] || { echo "[tier A] FAIL: FREEZE_A_BMC_DEPTH must be >= 4"; exit 1; }
SIGCYC="${FREEZE_A_SIG_CYCLES:-150000}"
log() { echo "[tier A] $*"; }
die() { echo "[tier A] FAIL: $*"; exit 1; }
# print the miter source line of the first failed assertion in an sby log (which pins differ)
show_assert() { # sby-log miter-file
  local ln; ln=$(grep -m1 "failed assertion" "$1" | sed -n 's/.*miter[_a-z]*\.sv:\([0-9]*\)\..*/\1/p')
  [ -n "$ln" ] && log "failing check ($2:$ln): $(sed -n "${ln}p" "$2" | sed 's/^ *//')"
  grep -m1 "failed assertion" "$1" | sed -n 's/.* step \([0-9]*\)$/[tier A] first failing cycle: \1/p'
}

GOLD_TOP=$(yaml_top "$GOLDEN_DIR/info.yaml")
CAND_TOP=$(yaml_top "$FREEZE_INFO")
[ "$GOLD_TOP" = "$CAND_TOP" ] || log "note: candidate top module is '$CAND_TOP' (golden '$GOLD_TOP')"
yaml_sources "$GOLDEN_DIR/info.yaml" "$GOLDEN_DIR/src" > gold.files
yaml_sources "$FREEZE_INFO" "$FREEZE_SRC" > cand.files
while IFS= read -r f; do [ -f "$f" ] || die "candidate source missing: $f"; done < cand.files

# 1. per-copy front end: elaborate, flatten, strip initial values (silicon has none),
#    lower memories and async resets (async2sync: async reset acts within the cycle).
prep() { # files top tag include-dir
  { printf 'read_verilog -sv -I "%s"' "$4"; while IFS= read -r f; do printf ' "%s"' "$f"; done < "$1"; printf '\n'
    cat <<YS
hierarchy -check -top $2
proc
flatten
# simulation/formal-only constructs: assert/assume/cover (an assume would
# constrain the miter) and \$display are removed; anything else formal-only
# (\$anyseq, \$initstate, ...) is rejected later by freeze_model.py.
chformal -remove
delete t:\$print
setattr -unset init w:*
memory -nomap
write_json $3_mem.json
memory_map
techmap -map "$FORMAL/shiftx_x.v" t:\$shiftx
async2sync
dffunmap
setattr -unset init w:*
opt_clean
check -assert
select -assert-none a:init
write_json $3_base.json
YS
  } > "$3_prep.ys"
  "$YOSYS" -q -l "$3_prep.log" "$3_prep.ys" >/dev/null 2>&1 || {
    grep -m3 -iE "error" "$3_prep.log" | sed 's/^/[tier A] /'
    die "$3 front end failed (see $W/$3_prep.log)"; }
  # Width and net slips that elaborate silently: an implicitly declared net (a
  # typo, or a missing declaration that leaves a 1-bit wire) and a port
  # connection of the wrong width. The golden elaborates without any warning.
  if grep -E "is implicitly declared|Resizing cell port" "$3_prep.log" | sort -u | sed 's/^/[tier A] /' | grep .; then
    die "$3: implicit net or port width mismatch (see the warnings above; declare the net / fix the width)"
  fi
  # a RAM (memory with write ports) must not have initial contents: silicon has
  # none. ROMs (constant tables, e.g. from proc_rom) are fine.
  "$PYTHON" "$FORMAL/freeze_model.py" memcheck "$3_mem.json" | sed 's/^/[tier A] /' || die "$3: initialised RAM"
}
prep gold.files "$GOLD_TOP" gold "$GOLDEN_DIR/src"
# Lemma A3 does not depend on the candidate: it runs in the background, in
# parallel with the candidate front end and the main proof (waited for in step 4).
a3_t0=$(date +%s)
(
# Lemma A3 (golden only): the frozen golden's outputs do not depend on its
#    initial state (two golden copies, independent initial states and x/undriven
#    values, same inputs). Golden-specific helper invariants make it 2-inductive.
SEL=$(grep -v '^#' "$FORMAL/a3_signals.txt" | awk 'NF{printf "w:%s ", $2}')
"$YOSYS" -q -p "read_json gold_base.json; expose $SEL; setundef -undriven -anyseq; setundef -anyseq; rename $GOLD_TOP freeze_gold; write_rtlil gold_a3.il" >/dev/null 2>&1 || { echo 1 > a3.rc; exit 1; }
"$PYTHON" "$FORMAL/gen_a3.py" "$FORMAL/a3_signals.txt" > a3_top.sv || { echo 1 > a3.rc; exit 1; }
cp "$FORMAL/a3_helpers.vh" "$FORMAL/contract.v" .
cat > freeze_a3.sby <<SBY
[options]
mode prove
depth 3
timeout $TIMEOUT

[engines]
smtbmc $FREEZE_SMT_SOLVER

[script]
read_rtlil gold_a3.il
read_verilog -formal contract.v
read_verilog -sv -formal a3_top.sv
prep -top freeze_a3

[files]
gold_a3.il
a3_top.sv
a3_helpers.vh
contract.v
SBY
run_sby -f freeze_a3.sby > a3.log 2>&1; echo $? > a3.rc; date +%s > a3.t1
) &
A3_PID=$!
trap 'kill $A3_PID 2>/dev/null; pkill -P $A3_PID 2>/dev/null' EXIT
prep cand.files "$CAND_TOP" cand "$FREEZE_SRC"
M() { "$PYTHON" "$FORMAL/freeze_model.py" "$@"; }
M ports "$W/gold_base.json" "$W/cand_base.json" | sed 's/^/[tier A] /' || die "candidate interface (top name / ports) differs from the golden"
ENVSEL=$(M envsel)
"$YOSYS" -q -p "read_json gold_base.json; expose $ENVSEL; write_json gold_env.json" >/dev/null 2>&1 || die "golden contract-monitor signals"
M couple "$W/gold_env.json" "$W/gold_couple.json" "$W/gold_meta.json" | sed 's/^/[tier A] gold /' || die "golden netlist transform"
M expose "$W/gold_base.json" "$W/gold_expose.json" "$W/gold_meta2.json" >/dev/null || die "golden expose"
M expose "$W/cand_base.json" "$W/cand_expose.json" "$W/cand_meta.json" | sed 's/^/[tier A] cand /' || die "candidate netlist transform (unsupported construct?)"

# 2. FF correspondence hint by lockstep simulation (all-0 and all-1 initial states).
#    Heuristic only: affects convergence, never soundness (see README).
for side in gold cand; do
  for v in 0 1; do
    val=$([ $v = 0 ] && echo -zero || echo -one)
    "$YOSYS" -q -p "read_json ${side}_expose.json; setundef -undriven -zero; setundef -zero; setundef -init $val; opt_clean; rename $([ $side = gold ] && echo "$GOLD_TOP" || echo "$CAND_TOP") fz_${side:0:1}$v; write_verilog -noattr sim_${side:0:1}$v.v" \
      >/dev/null 2>&1 || die "sim netlist ($side)"
  done
done
GW=$(grep -c '"cell"' "$W/gold_meta.json"); CW=$(grep -c '"cell"' "$W/cand_meta.json")
for v in 0 1; do
  M sigtb "$GW" "$CW" "$SIGCYC" $v "sig_tb$v.v"
  "$IVERILOG" -g2012 -o "sig$v.vvp" "sig_tb$v.v" sim_g$v.v sim_c$v.v 2> "sig_build$v.log" || die "signature sim build (see $W/sig_build$v.log)"
done
( with_timeout 600 "$VVP" -n sig0.vvp > misr0.txt ) & p0=$!
( with_timeout 600 "$VVP" -n sig1.vvp > misr1.txt ) & p1=$!
wait $p0 || die "signature simulation (all-0 start) failed or timed out"
wait $p1 || die "signature simulation (all-1 start) failed or timed out"
cat misr0.txt misr1.txt > misr.txt
M match "$W/gold_meta.json" "$W/cand_meta.json" "$W/misr.txt" "$W/pairs.json" | tee match.txt | sed 's/^/[tier A] /' || die "FF matching"
M miter "$W/pairs.json" "$W/miter.sv" masked || die "miter generation"
M miter "$W/pairs.json" "$W/miter_window.sv" window || die "miter generation"

# 3. formal models: each copy gets its own $anyseq for x constants / undriven nets.
"$YOSYS" -q -p "read_json gold_couple.json; setundef -undriven -anyseq; setundef -anyseq; rename $GOLD_TOP freeze_gold; write_rtlil gold.il" >/dev/null 2>&1 || die "golden formal model"
"$YOSYS" -q -p "read_json cand_expose.json; setundef -undriven -anyseq; setundef -anyseq; rename $CAND_TOP freeze_cand; write_rtlil cand.il" >/dev/null 2>&1 || die "candidate formal model"

cat > "$W/freeze_a.sby" <<SBY
[tasks]
bmc
prove
window

[options]
bmc: mode bmc
bmc: depth $DEPTH
prove: mode prove
window: mode prove
timeout $TIMEOUT
aigsmt $FREEZE_SMT_SOLVER

[engines]
bmc: abc bmc3
prove: abc scorr; dc2; scorr; pdr
prove: abc tempor -F 1; scorr; dc2; scorr; pdr
window: abc pdr
window: abc scorr; dc2; scorr; pdr

[script]
read_rtlil gold.il
read_rtlil cand.il
read_verilog -formal contract.v
~window: read_verilog -sv -formal miter.sv
window: read_verilog -sv -formal miter_window.sv
prep -top freeze_miter

[files]
gold.il
cand.il
miter.sv
miter_window.sv
contract.v
SBY
t0=$(date +%s)
run_sby -f freeze_a.sby bmc > bmc.log 2>&1; rb=$?
t1=$(date +%s)
grep -E "summary|DONE" bmc.log | sed 's/^/[tier A] bmc: /' | tail -4
if [ $rb -ne 0 ]; then
  ls freeze_a_bmc/engine_0/*.vcd 2>/dev/null | sed "s|^|[tier A] counterexample VCD: $W/|"
  if grep -q "DONE (FAIL" bmc.log; then
    show_assert bmc.log miter.sv
    log "the VCD shows both copies (gold.*, cand.*) from cycle 0"
    die "REAL DIFFERENCE: counterexample within $DEPTH cycles ($((t1-t0)) s), VCD above"
  fi
  if grep -q "engine_0 (abc bmc3) returned FAIL" bmc.log; then
    die "counterexample within $DEPTH cycles ($((t1-t0)) s); writing the trace failed (see $W/bmc.log)"; fi
  die "bounded check errored (see $W/bmc.log)"
fi
run_sby -f freeze_a.sby prove > prove.log 2>&1; rp=$?
t2=$(date +%s)
grep -E "summary|DONE" prove.log | sed 's/^/[tier A] prove: /' | tail -4
if [ $rp -ne 0 ]; then
  if grep -q "returned FAIL" prove.log; then
    show_assert prove.log miter.sv
    ls freeze_a_prove/engine_*/trace.vcd 2>/dev/null | sed "s|^|[tier A] counterexample VCD: $W/|"
    die "REAL DIFFERENCE: counterexample deeper than $DEPTH cycles ($((t2-t1)) s). Localise with Tier C (per module) and Tier B (first diverging cycle)"
  fi
  log "no counterexample was found within the timeout. A real difference deeper than the first DRDY (any datapath"
  log "  slip: a LUT entry, a signedness or rounding change, a swapped data bit) usually ends exactly like this, so"
  log "  treat it as a possible behaviour change until the edit is understood; it may also be a proof that did not converge."
  log "next steps: (1) Tier B: a MISMATCH there is a real difference; (2) Tier C: FAIL/UNKNOWN names the module;"
  log "  (3) revert the last edit, or split it into smaller steps and re-run after each; (4) retry with FREEZE_A_TIMEOUT=1200."
  log "  Known non-converging cleanups are listed in test/freeze/README.md (Known limitations)."
  if grep -q "without a golden partner" match.txt 2>/dev/null; then
    log "  unpaired candidate registers (their values differed from every golden register in the matching"
    log "  simulation): $(sed -n 's/^match: candidate FF bits without a golden partner: //p' match.txt | tr ',' '\n' | sed 's/\[[0-9]*\]//; s/^ *//; s/ \.\.\.$//' | awk 'NF && !seen[$0]++' | tr '\n' ' ')"
    log "  Either they behave differently (Tier B MISMATCH: a real change), or they hold the golden's state in"
    log "  another encoding (renumbered FSM states, an inverted or re-packed register): keep the golden's encoding."
  fi
  die "equivalence NOT PROVEN within ${TIMEOUT} s (not a counterexample, but the gate stays closed)"
fi

# 3b. init-dependent windows (cycle 0; uio_out[1] before the first run, while
#     uio_oe[1] = 0). Must equal the golden started from psi(b). Sound (psi(b) is
#     a valid golden power-up state), but relies on the FF match.
run_sby -f freeze_a.sby window > window.log 2>&1; rw=$?
t2w=$(date +%s)
grep -E "DONE" window.log | sed 's/^/[tier A] power-up window: /' | tail -1
if [ $rw -ne 0 ]; then
  die "the power-up window (cycle 0 pins; IO0 value before the first run, undriven) does not match the golden from the matched power-up state ($((t2w-t2)) s; see $W/window.log)"
fi
t2=$t2w

# 4. Wait for lemma A3 (started after the golden front end).
wait $A3_PID; trap - EXIT
r3=$(cat a3.rc 2>/dev/null || echo 1); t3=$(cat a3.t1 2>/dev/null || date +%s)
grep -E "summary|DONE" a3.log 2>/dev/null | sed 's/^/[tier A] lemma A3: /' | tail -3
[ "$r3" -eq 0 ] || die "golden init-independence lemma A3 not proven ($((t3-a3_t0)) s; see $W/a3.log). This is a suite or tool problem, not your RTL"
log "PASS: bmc ${DEPTH} cycles $((t1-t0)) s, unbounded equivalence + power-up window $((t2-t1)) s, golden lemma A3 $((t3-a3_t0)) s (in parallel)"
