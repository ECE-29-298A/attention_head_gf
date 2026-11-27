S4="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/postsignoff/waived_verify/stage4"; S5="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/postsignoff/waived_verify/stage5"
for b in orch_7026faf_arm64 orch_7026faf_amd64; do
  python3 "$S4/tools/check_independent_sta.py" ~/ttharden/$b/runs/wokwi "$S5/A2/$b" > "$S5/A2/$b.txt" 2>&1; echo "$b exit=$?" >> "$S5/logs/queue_sta.log"
done
echo done > "$S5/logs/queue_sta.done"
