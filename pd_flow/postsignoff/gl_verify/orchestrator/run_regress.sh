#!/bin/bash
# orchestrator: full regression on the working tree (HEAD 70bf335 + gl_test_v2.patch) and CI-like container
L=$HOME/ttharden/orch_glt/logs
( bash "/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/scripts/regress.sh" "$L/regress" > "$L/regress.console" 2>&1; echo "regress rc=$?" >> "$L/rc2.txt" ) &
( docker run --rm -v "/Users/samuelzhang/ttharden/orch_ci_test":/work -w /work cidiv-ci:2404 bash ci_steps.sh /work/_logs > "$L/ci_container.console" 2>&1; echo "ci_container rc=$?" >> "$L/rc2.txt" ) &
wait
cat "$L/rc2.txt"; echo "--- regress"; cat "$L/regress/SUMMARY"; echo "--- container"; cat "/Users/samuelzhang/ttharden/orch_ci_test/_logs/summary.txt"
