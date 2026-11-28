S4="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/postsignoff/waived_verify/stage4"; S6="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/postsignoff/waived_verify/stage6"; S2="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/postsignoff/waived_verify/stage2"
for b in orch_sub_ca67175_arm64 orch_sub_ca67175_amd64; do
  bash "$S6/tools/eqy_check_rtl.sh" ~/ttharden/$b/runs/wokwi "$S6/H/A7/$b" ~/ttharden/$b/src > "$S6/H/A7/$b.stdout" 2>&1; echo "exit=$?" >> "$S6/H/A7/$b.stdout"
  bash "$S4/tools/gl_test.sh" ~/ttharden/$b/runs/wokwi "$S6/H/A9/$b" "$S2/A9/ref_headtest/gl_signature.json" > "$S6/H/A9/$b.stdout" 2>&1; echo "exit=$?" >> "$S6/H/A9/$b.stdout"
done
echo done > "$S6/logs/queue_beh_gl.done"
