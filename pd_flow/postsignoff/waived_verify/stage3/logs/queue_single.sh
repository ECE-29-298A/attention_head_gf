#!/bin/bash
S3="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/postsignoff/waived_verify/stage3"
cd "$S3/area_whatif"
for c in _1152_ _1948_ _2253_ _1254_ _1158_ _1228_ _1605_ _2082_ _1493_ _1207_ _1542_; do
  WV_ECO="$S3/area_whatif/eco_single_$c.txt" WV_PROBE_LIMITS="1.0" bash "$S3/tools/run_sta_spef.sh" ~/ttharden/wv_r2p_n03_arm/runs/wokwi "$S3/area_whatif/single_$c" max_ss_125C_3v00 >> "$S3/logs/queue_single.log" 2>&1
done
echo done > "$S3/logs/queue_single.done"
