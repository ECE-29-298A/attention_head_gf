#!/bin/bash
S3="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/postsignoff/waived_verify/stage3"
ST=/Users/samuelzhang/ttharden/wv_r2p_n03_arm/runs/wokwi/33-odb-manualglobalplacement
for c in C0_reproduce C1_unknown_name C2_missing_entry C3_fixed_tap_in_dict C4_sub_dbu C5_wrong_row_orientation; do
  bash "$S3/tools/mgp_probe.sh" $ST /Users/samuelzhang/ttharden/wvv_mgp_$c "$S3/A13/controls/$c.json" >> "$S3/logs/queue_mgp.log" 2>&1
done
echo done > "$S3/logs/queue_mgp.done"
