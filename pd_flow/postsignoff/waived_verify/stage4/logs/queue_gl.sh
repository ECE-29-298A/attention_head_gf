#!/bin/bash
S4="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/postsignoff/waived_verify/stage4"
S2="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/postsignoff/waived_verify/stage2"
for r in wv_r3p_r3d_arm wv_r3p_r3d_amd; do
  TEST_FROM=/Users/samuelzhang/ttharden/wvv_head bash "$S4/tools/gl_test.sh" ~/ttharden/$r/runs/wokwi "$S4/A9/$r" "$S2/A9/ref_headtest/gl_signature.json" > "$S4/A9/$r.stdout" 2>&1; echo "exit=$?" >> "$S4/A9/$r.stdout"
done
echo done > "$S4/logs/queue_gl.done"
