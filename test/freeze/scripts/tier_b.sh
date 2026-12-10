#!/usr/bin/env bash
# Tier B: 4-state lockstep smoke simulation, golden vs candidate (iverilog).
# Two separate simulations with the same deterministic, output-reactive stimulus;
# the per-cycle pin traces must be identical (bitwise, x/z included). The verdict
# comes from this live comparison, so it does not depend on the iverilog version.
# sim/golden_traces.sha256 is a secondary drift check (see below and README).
# Exit 0 = PASS, 1 = FAIL.
# Env: FREEZE_B_SCENARIOS (space separated subset), FREEZE_UPDATE_TRACE_HASHES=1
#      (rewrite the committed hash file from the golden; only after review).
set -uo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
W="$FREEZE_BUILD/tier_b"
rm -rf "$W"; mkdir -p "$W"; cd "$W"
SIM="$FREEZE_DIR/sim"
SCEN="${FREEZE_B_SCENARIOS:-docs basic n16 head16 sweep_lo sweep_hi mixed abort stall rsweep random1 random2 random3 rflash1 rflash2}"
HASHES="$SIM/golden_traces.sha256"
fail=0
log() { echo "[tier B] $*"; }

yaml_sources "$GOLDEN_DIR/info.yaml" "$GOLDEN_DIR/src" > gold.files
yaml_sources "$FREEZE_INFO" "$FREEZE_SRC" > cand.files
CAND_TOP=$(yaml_top "$FREEZE_INFO")
# The golden build also gets sim/cov_freeze.v: a passive monitor (golden internal
# names) that counts runs, results and N/shift/chunk/table coverage and checks
# every documented result against the docs/info.md arithmetic. It writes
# <trace>.cov only, so the golden trace is the same with or without it.
build() { # tag files
  local args=() tops=(-s tb_freeze)
  while IFS= read -r f; do args+=("$f"); done < "$2"
  if [ "$1" = cand ] && [ "$CAND_TOP" != tt_um_attention_head_gf ]; then
    sed "s/tt_um_attention_head_gf dut/$CAND_TOP dut/" "$SIM/tb_freeze.v" > tb_cand.v; tb=tb_cand.v
  else tb="$SIM/tb_freeze.v"; fi
  if [ "$1" = gold ]; then args+=("$SIM/cov_freeze.v"); tops+=(-s cov_freeze); fi
  "$IVERILOG" -g2012 -I "$3" "${tops[@]}" -o "$1.vvp" "$tb" "${args[@]}" > "$1_build.log" 2>&1
}
build gold gold.files "$GOLDEN_DIR/src" || { cat gold_build.log; log "FAIL: golden does not compile"; exit 1; }
build cand cand.files "$FREEZE_SRC" || { cat cand_build.log; log "FAIL: candidate does not compile with iverilog -g2012 (errors above, $W/cand_build.log)"; exit 1; }

[ -n "$(echo $SCEN)" ] || { log "FAIL: no scenarios selected"; exit 1; }

# Secondary drift check against sim/golden_traces.sha256. A changed testbench
# always fails. A golden trace hash that differs fails only with the simulator
# version the hashes were recorded with; with another version it is a warning,
# because the gate is the live golden-vs-candidate comparison below.
UPD="${FREEZE_UPDATE_TRACE_HASHES:-0}"
SIMVER=$("$IVERILOG" -V 2>&1 | head -n 1 | tr -d '\r')
TBHASH=$(sha256 < "$SIM/tb_freeze.v" | awk '{print $1}')
REC_SIMVER=$(sed -n 's/^# simulator: //p' "$HASHES" 2>/dev/null)
REC_TBHASH=$(sed -n 's/^# tb_freeze.v: //p' "$HASHES" 2>/dev/null)
if [ "$UPD" != 1 ] && [ "$REC_TBHASH" != "$TBHASH" ]; then
  log "FAIL: sim/tb_freeze.v differs from the version the golden trace hashes were recorded with."
  log "      If the testbench edit is reviewed and intended, refresh with FREEZE_UPDATE_TRACE_HASHES=1."
  fail=1
fi
same_sim=0; [ "$REC_SIMVER" = "$SIMVER" ] && same_sim=1
t0=$(date +%s)
pids=()
for s in $SCEN; do
  for side in gold cand; do
    # a candidate stuck in a zero-delay loop never reaches the cycle watchdog
    with_timeout "${FREEZE_B_TIMEOUT:-900}" "$VVP" -n "$side.vvp" "+scenario=$s" "+trace=${side}_$s.trace" > "${side}_$s.out" 2>&1 &
    pids+=($!)
  done
done
crashed=0
for p in "${pids[@]}"; do wait "$p" || crashed=1; done
[ $crashed -eq 0 ] || { log "FAIL: a simulation crashed or timed out (see $W/*.out)"; exit 1; }
# A golden trace must be complete (the scenario ran to its end line), so that
# two empty or truncated traces (an I/O or simulator failure) cannot match.
for s in $SCEN; do
  if [ ! -s "gold_$s.trace" ] || ! tail -n 1 "gold_$s.trace" | grep -q '^end [0-9]* cycles'; then
    log "FAIL: the golden trace of '$s' is missing or incomplete (see $W/gold_$s.out)"; exit 1
  fi
done

# Testbench self-check on the golden (not about the candidate): the documented
# runs must give the docs/info.md results, and the worked example its frames.
for s in $SCEN; do
  if grep -q "model mismatch" "gold_$s.out" 2>/dev/null; then
    log "FAIL: the GOLDEN disagrees with the reference model in '$s' ($W/gold_$s.out)."
    log "      This is a testbench or simulator problem, not your RTL."; fail=1
  fi
  [ -s "gold_$s.trace.cov" ] || { log "FAIL: no coverage report for '$s' (testbench or simulator problem)"; fail=1; }
done
case " $SCEN " in *" docs "*)
  grep -q "docs example: OK" gold_docs.out || { log "FAIL: the golden does not reproduce the docs/info.md worked example ($W/gold_docs.out): testbench problem"; fail=1; } ;;
esac

: > golden_traces.now
for s in $SCEN; do
  gh=$(sha256 < "gold_$s.trace" | awk '{print $1}')
  echo "$gh  $s" >> golden_traces.now
  want=$(awk -v s="$s" '$2==s{print $1}' "$HASHES" 2>/dev/null)
  if [ -z "$want" ] && [ "$UPD" != 1 ]; then log "FAIL: no committed golden hash for '$s'"; fail=1
  elif [ "$want" != "$gh" ] && [ "$UPD" != 1 ]; then
    if [ $same_sim = 1 ]; then
      log "FAIL: golden trace of '$s' drifted from the committed hash with the same simulator ($SIMVER)"
      fail=1
    else
      log "WARN: golden trace of '$s' differs from the committed hash, recorded with '$REC_SIMVER';"
      log "      this run uses '$SIMVER'. Not a failure: the verdict compares golden and"
      log "      candidate traces generated live with the same simulator."
    fi
  fi
  if cmp -s "gold_$s.trace" "cand_$s.trace"; then
    log "$(printf '%-8s' "$s") match  ($(tail -1 "gold_$s.trace" | sed 's/^end //'); $(awk '$1=="kv"{print $2" runs, "$4" results"}' "gold_$s.trace.cov" 2>/dev/null))"
  else
    fail=1
    gl=$(awk 'NR==FNR{g[FNR]=$0;n=FNR;next}{if(g[FNR]!=$0){print FNR; d=1; exit}}END{if(!d)print n+1}' "gold_$s.trace" "cand_$s.trace")
    log "$(printf '%-8s' "$s") MISMATCH at trace line $gl"
    log "   golden:    $(sed -n "${gl}p" "gold_$s.trace")"
    log "   candidate: $(sed -n "${gl}p" "cand_$s.trace")"
    log "   (format: cycle ui_in uio_in ena rst_n | uo_out uio_out[7:0] uio_oe)"
    log "   traces: $W/gold_$s.trace and $W/cand_$s.trace (diff them; the first field is the cycle)"
    diff "gold_$s.trace" "cand_$s.trace" | head -n 80 > "mismatch_$s.txt"
    log "   first differing lines (golden <, candidate >): $W/mismatch_$s.txt"
    grep -hE "^flash:|watchdog" "cand_$s.out" 2>/dev/null | sed 's/^/[tier B]   candidate: /'
  fi
done
if [ "$UPD" = 1 ] && [ -n "${FREEZE_B_SCENARIOS:-}" ]; then
  log "FAIL: FREEZE_UPDATE_TRACE_HASHES=1 needs the full scenario set (unset FREEZE_B_SCENARIOS)"; fail=1
elif [ "$UPD" = 1 ]; then
  { echo "# simulator: $SIMVER"; echo "# tb_freeze.v: $TBHASH"; cat golden_traces.now; } > "$HASHES"
  log "rewrote $HASHES"
fi
# coverage of the golden runs (all scenarios together)
if [ -z "${FREEZE_B_SCENARIOS:-}" ]; then
  r=0; res=0; ck=0; n=0; sh=0; ch=0; ex=0
  while read -r _ a b c d e f g h i; do
    r=$((r + a)); res=$((res + c)); ck=$((ck + d)); n=$((n | 0x$f)); sh=$((sh | 0x$g)); ch=$((ch | 0x$h)); ex=$((ex | 0x$i))
  done < <(grep -h '^kv ' gold_*.trace.cov 2>/dev/null)
  pc() { local x=$1 c=0; while [ "$x" -gt 0 ]; do c=$((c + (x & 1))); x=$((x >> 1)); done; echo $c; }
  log "golden coverage: $r runs completed, $res DRDY results ($ck checked against the docs/info.md model);"
  log "   distinct N $(pc $n)/16, shift $(pc $sh)/16, continue-chunk index $(pc $ch)/8, exp table entries $(pc $ex)/26"
fi
t1=$(date +%s)
[ $fail -eq 0 ] && log "PASS ($((t1-t0)) s simulation)" || log "FAIL ($((t1-t0)) s simulation)"
exit $fail
