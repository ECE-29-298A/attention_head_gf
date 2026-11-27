#!/bin/bash
S3="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/postsignoff/waived_verify/stage3"
for r in wv_r2p_n03_arm wv_r2p_n03_amd orch_head_17808ff wv_r2p_g02_arm; do
  [ -d ~/ttharden/$r/runs/wokwi ] || { echo "skip $r" >> "$S3/logs/queue_sta.log"; continue; }
  python3 "$S3/tools/check_independent_sta.py" ~/ttharden/$r/runs/wokwi "$S3/A2/$r" > "$S3/A2/$r.txt" 2>&1; echo "$r exit=$?" >> "$S3/logs/queue_sta.log"
done
echo done > "$S3/logs/queue_sta.done"
