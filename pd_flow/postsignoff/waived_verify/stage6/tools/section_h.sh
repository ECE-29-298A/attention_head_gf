#!/bin/bash
# Verifier stage 6, A.4: the input-dependent section-H checks on a build of the submission commit, with my stage-4
# tools (unchanged; their hashes are checked by pins_check.sh). Each check is run twice where it compares runs:
#   (a) against the stage-5 reference (orch_head_17808ff, as for the 7026faf builds), so the verdicts can be set side
#       by side with stage 5;
#   (b) against the signed-off 7026faf build of the same architecture, where the only expected differences are the
#       files A.1 proved comment-only and A.2 proved unread.
# usage: section_h.sh <arch arm64|amd64> <out dir>
set -u
A="$1"; O="$2"; mkdir -p "$O"
S4="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/postsignoff/waived_verify/stage4/tools"
REPO="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf"
H=$HOME/ttharden
RUN=$H/orch_sub_ca67175_$A/runs/wokwi; MIR=$H/orch_sub_ca67175_$A
HEAD=$H/orch_head_17808ff/runs/wokwi; OLD=$H/orch_7026faf_$A/runs/wokwi
PIN=769e6b8a32bb979e9df0472e5d9e3c0c76c0c55284c2ddf77bb5bcc3cae3560b
EXP=DESIGN_REPAIR_MAX_WIRE_LENGTH,MANUAL_GLOBAL_PLACEMENTS,MAX_SLEW_VIOLATION_CORNERS,PNR_SDC_FILE,SIGNOFF_SDC_FILE
run() { local n="$1"; shift; "$@" > "$O/$n.txt" 2>&1; echo "exit=$?" >> "$O/$n.txt"; printf '%-34s %s  %s\n' "$n" "$(tail -1 "$O/$n.txt")" "$(grep -v '^exit=' "$O/$n.txt" | tail -1 | cut -c1-110)"; }
run A1_drv_reports            python3 "$S4/check_drv_reports.py" "$RUN" --json "$O/A1_drv_reports.json"
run A3v3_vs_head              python3 "$S4/diff_signoff_config.py" "$HEAD" "$RUN" --test-baseline $H/wvv_head --allow-mgp-handoff $PIN --json "$O/A3v3_vs_head.json"
run A3v3_vs_head_wrongpin     python3 "$S4/diff_signoff_config.py" "$HEAD" "$RUN" --test-baseline $H/wvv_head --allow-mgp-handoff 0000000000000000000000000000000000000000000000000000000000000000
run A3_vs_7026faf             python3 "$S4/diff_signoff_config.py" "$OLD" "$RUN" --json "$O/A3_vs_7026faf.json"
run step_parity_vs_head       python3 "$S4/step_parity.py" "$HEAD" "$RUN" --expect $EXP --ran-only-in-cand odb-manualglobalplacement
run step_parity_vs_7026faf    python3 "$S4/step_parity.py" "$OLD" "$RUN" --expect ''
run A13_mgp_handoff           python3 "$S4/check_mgp_handoff.py" "$RUN" --pin $PIN --source "$REPO/pd_flow/postsignoff/waived/placements/fz_r3d/manual_global_placements.json" --source "$MIR/src/config.json" --json "$O/A13_mgp_handoff.json"
run census_vs_head            python3 "$S4/warning_census.py" "$HEAD" "$RUN"
run census_vs_7026faf         python3 "$S4/warning_census.py" "$OLD" "$RUN"
f=$RUN/32-openroad-repairdesignpostgpl/tt_um_attention_head_gf.sdc; g=$OLD/32-openroad-repairdesignpostgpl/tt_um_attention_head_gf.sdc
{ echo "step-32 SDC (written by OpenROAD) $f"
  echo "set_load: nets $(grep -c '^set_load.*get_nets' "$f") ports $(grep -c '^set_load.*get_ports' "$f")"
  echo "sha256 $(shasum -a 256 "$f" | cut -c1-16)...; the 7026faf $A build's: $(shasum -a 256 "$g" | cut -c1-16)..."
  cmp -s "$f" "$g" && echo "byte-identical to the 7026faf $A build's step-32 SDC" || echo "DIFFERS from the 7026faf $A build's step-32 SDC"
  echo "input w1_pnr.sdc set_load lines: $(grep -c '^set_load' "$MIR/src/w1_pnr.sdc") (33 on nets + 1 on [all_outputs])"
} > "$O/setload.txt"; printf '%-34s %s\n' setload "$(sed -n 2p "$O/setload.txt"); $(sed -n 4p "$O/setload.txt")"
