#!/bin/bash
S3="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/postsignoff/waived_verify/stage3"
for r in wv_r2p_n03_arm wv_r2p_n03_amd; do
  bash "$S3/tools/gate_physical.sh" ~/ttharden/$r/runs/wokwi "$S3/A4A5/$r" > "$S3/A4A5/$r.stdout" 2>&1; echo "exit=$?" >> "$S3/A4A5/$r.stdout"
done
echo done > "$S3/logs/queue_gate.done"
