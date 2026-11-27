#!/bin/bash
S4="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/postsignoff/waived_verify/stage4"
for r in wv_r3p_r3d_arm wv_r3p_r3d_amd; do
  python3 "$S4/tools/check_independent_sta.py" ~/ttharden/$r/runs/wokwi "$S4/A2/$r" > "$S4/A2/$r.txt" 2>&1; echo "$r exit=$?" >> "$S4/logs/queue_sta.log"
done
echo done > "$S4/logs/queue_sta.done"
