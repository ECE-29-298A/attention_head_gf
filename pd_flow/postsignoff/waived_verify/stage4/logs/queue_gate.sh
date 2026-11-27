#!/bin/bash
S4="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/postsignoff/waived_verify/stage4"
for r in wv_r3p_r3d_arm wv_r3p_r3d_amd; do
  bash "$S4/tools/gate_physical.sh" ~/ttharden/$r/runs/wokwi "$S4/A4A5/$r" > "$S4/A4A5/$r.stdout" 2>&1; echo "exit=$?" >> "$S4/A4A5/$r.stdout"
done
echo done > "$S4/logs/queue_gate.done"
