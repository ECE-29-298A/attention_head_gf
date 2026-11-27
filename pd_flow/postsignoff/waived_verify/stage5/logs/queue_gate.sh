S4="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/postsignoff/waived_verify/stage4"; S5="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/postsignoff/waived_verify/stage5"
for b in orch_7026faf_arm64 orch_7026faf_amd64; do
  bash "$S4/tools/gate_physical.sh" ~/ttharden/$b/runs/wokwi "$S5/A4A5/$b" > "$S5/A4A5/$b.stdout" 2>&1; echo "exit=$?" >> "$S5/A4A5/$b.stdout"
done
echo done > "$S5/logs/queue_gate.done"
