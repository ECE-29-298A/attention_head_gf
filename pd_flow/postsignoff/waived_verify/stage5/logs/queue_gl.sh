S4="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/postsignoff/waived_verify/stage4"; S5="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/postsignoff/waived_verify/stage5"; S2="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/postsignoff/waived_verify/stage2"
for b in orch_7026faf_arm64 orch_7026faf_amd64; do
  TEST_FROM=/Users/samuelzhang/ttharden/wvv_head bash "$S4/tools/gl_test.sh" ~/ttharden/$b/runs/wokwi "$S5/A9/$b" "$S2/A9/ref_headtest/gl_signature.json" > "$S5/A9/$b.stdout" 2>&1; echo "exit=$?" >> "$S5/A9/$b.stdout"
done
echo done > "$S5/logs/queue_gl.done"
