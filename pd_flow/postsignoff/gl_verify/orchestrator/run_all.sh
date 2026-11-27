#!/bin/bash
# orchestrator's own gate-level runs for the gl_test verdict (HEAD 70bf335 + gl_test_v2.patch)
G="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/postsignoff/gl_test/sim/tools/glt_ci_gl.sh"
export VENV=$HOME/ttharden/glv_venv
( COCOTB_RANDOM_SEED=20261127 bash "$G" "/Users/samuelzhang/ttharden/orch_glt/v2"   "/Users/samuelzhang/ttharden/orch_head_17808ff/runs/wokwi/final/pnl/tt_um_attention_head_gf.pnl.v"              > "/Users/samuelzhang/ttharden/orch_glt/logs/v2_final.log"  2>&1; echo "v2_final rc=$?"   >> "/Users/samuelzhang/ttharden/orch_glt/logs/rc.txt" ) &
( COCOTB_RANDOM_SEED=20261127 bash "$G" "/Users/samuelzhang/ttharden/orch_glt/head" "/Users/samuelzhang/ttharden/orch_head_17808ff/runs/wokwi/final/pnl/tt_um_attention_head_gf.pnl.v"              > "/Users/samuelzhang/ttharden/orch_glt/logs/head_final.log" 2>&1; echo "head_final rc=$?" >> "/Users/samuelzhang/ttharden/orch_glt/logs/rc.txt" ) &
( COCOTB_RANDOM_SEED=20261127 bash "$G" "/Users/samuelzhang/ttharden/orch_glt/mut"  "/Users/samuelzhang/ttharden/orch_glt/mut_netlist.v" > "/Users/samuelzhang/ttharden/orch_glt/logs/v2_mutant.log" 2>&1; echo "v2_mutant rc=$?"  >> "/Users/samuelzhang/ttharden/orch_glt/logs/rc.txt" ) &
wait
cat "/Users/samuelzhang/ttharden/orch_glt/logs/rc.txt"
