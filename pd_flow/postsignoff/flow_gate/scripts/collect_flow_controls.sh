#!/bin/bash
# Collects the flow-gate control evidence (read only on the runs) into ../flow_controls.txt.
D="$(cd "$(dirname "$0")/.." && pwd)"; R="$(cd "$D/../../.." && pwd)"; T=/Users/samuelzhang/ttharden
O="$D/flow_controls.txt"; HEADCFG=$(mktemp); git -C "$R" show HEAD:src/config.json > "$HEADCFG"
TOP=tt_um_attention_head_gf
{
echo "# Flow-gate controls, 2026-11-27. LibreLane 3.0.14 (Docker image ghcr.io/librelane/librelane:3.0.14, arm64), tt_tool 21568ef."
echo "# Command in each mirror (scripts/run_harden.sh): source ~/ttsetup/env.sh; python tt/tt_tool.py --pdk gf180mcuD --harden"
for n in pos negcap negsetup_p negsetup_u; do
  W=$T/gate_$n; RUN=$W/runs/wokwi
  echo; echo "======================================================================"
  echo "## gate_$n   ($W)"
  echo "start $(cat $W/gate_harden.start)  end $(cat $W/gate_harden.end)  tt_tool.py --harden exit status: $(cat $W/gate_harden.rc)"
  echo "-- src/config.json vs HEAD:"
  diff "$HEADCFG" $W/src/config.json | grep -E '^[<>]' || echo "   (identical to HEAD)"
  echo "-- resolved.json:"
  python3 -c "import json;r=json.load(open('$RUN/resolved.json'));print('  ',{k:r.get(k) for k in ['SETUP_VIOLATION_CORNERS','HOLD_VIOLATION_CORNERS','MAX_CAP_VIOLATION_CORNERS','MAX_SLEW_VIOLATION_CORNERS','TIMING_VIOLATION_CORNERS','CLOCK_PERIOD','MAX_FANOUT_CONSTRAINT','DESIGN_REPAIR_MAX_WIRE_LENGTH']})"
  echo "-- flow.log from Checker.SetupViolations (step 68) to the end:"
  awk '/Running .Checker.SetupViolations/,0' $RUN/flow.log | sed 's/^/   /'
  echo "-- harden console (gate_harden.log):"
  if grep -q "The following error was encountered" $W/gate_harden.log; then
    grep -n -A16 "The following error was encountered" $W/gate_harden.log | sed -E 's/ +$//; s/^/   /'
    grep -n "harden failed" $W/gate_harden.log | sed 's/^/   /'
  else
    grep -n "Flow complete" $W/gate_harden.log | sed -E 's/ +$//; s/^/   /'; echo "   (no ERROR block)"
  fi
  f() { [ -f "$1" ] && echo "written${2:+ ($(shasum -a 256 "$1" | cut -c1-16))}" || echo "not written"; }
  echo "-- outputs: final/gds $(f $RUN/final/gds/$TOP.gds x); final/metrics.json $(f $RUN/final/metrics.json); final/commit_id.json $(f $RUN/final/commit_id.json); pdk.json $(f $RUN/pdk.json)"
  echo "-- python3 pd_flow/scripts/signoff_gate.py $RUN"
  G=$(mktemp); python3 "$R/pd_flow/scripts/signoff_gate.py" $RUN > "$G" 2>&1; rc=$?; sed 's/^/   /' "$G"; echo "   exit $rc"; rm -f "$G"
done
echo; echo "======================================================================"
echo "## Unpatched reference for the cap control: wc_ref4 (same sources; MAX_FANOUT_CONSTRAINT 20, no wire-length cap)"
echo "-- $T/wc_ref4/runs/wokwi/flow.log:"; awk '/Running .Checker.MaxCapViolations/,0' $T/wc_ref4/runs/wokwi/flow.log | sed 's/^/   /'
for x in nl/$TOP.nl.v pnl/$TOP.pnl.v def/$TOP.def; do cmp -s $T/gate_negcap/runs/wokwi/final/$x $T/wc_ref4/runs/wokwi/final/$x && echo "   gate_negcap $x identical to wc_ref4" || echo "   gate_negcap $x DIFFERS from wc_ref4"; done
echo; echo "## Patched vs unpatched setup control (gate_negsetup_p vs gate_negsetup_u)"
for x in nl/$TOP.nl.v pnl/$TOP.pnl.v def/$TOP.def odb/$TOP.odb metrics.json; do cmp -s $T/gate_negsetup_p/runs/wokwi/final/$x $T/gate_negsetup_u/runs/wokwi/final/$x && echo "   $x identical" || echo "   $x DIFFERS"; done
echo "   GDS, timestamps zeroed (sha256, records, timestamp records):"
python3 "$D/scripts/gds_notime_sha.py" $T/gate_negsetup_p/runs/wokwi/final/gds/$TOP.gds $T/gate_negsetup_u/runs/wokwi/final/gds/$TOP.gds | sed 's/^/   /'
} > "$O" 2>&1
rm -f "$HEADCFG"
