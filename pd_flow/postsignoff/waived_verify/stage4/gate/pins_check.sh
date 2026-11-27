#!/usr/bin/env bash
# Verifier stage 4: every pin of candidate r3d in one fail-closed check (no container, read-only).
#
# usage: pins_check.sh <run dir .../runs/wokwi> <mirror root that built it> [<repo commit>]
#
# Checks:
#   check 0   the mirror's src/config.json, src/w1_pnr.sdc and src/w1_signoff.sdc
#   check 2   nl, pnl, DEF, ODB, timestamp-free GDS, the three SPEFs without *DATE, and final/metrics.json
#             (all 312 keys equal to the rehearsals'; stage4/identity/r3d_metrics_ref.json)
#   check 10  the step-32 DEF
#   tools     my stage-4 tools (stage4/tools_sha256.txt) and the repo scripts the gate calls
#   commit    only with <repo commit>:
#               - the files the src/config.json comments cite, and the generator, are committed, byte-identical
#                 to what was reviewed;
#               - the build inputs (src test info.yaml tt .github) differ from 7b53fea in exactly the three
#                 src files, and those equal the check-0 pins.
# Prints one line per pin. Exit 0 only if every pin holds.
set -u
[ $# -ge 2 ] || { echo "usage: $0 <run> <mirror> [<commit>]"; exit 2; }
RUN="$1"; MIR="$2"; COMMIT="${3:-}"
REPO="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf"
S4="$REPO/pd_flow/postsignoff/waived_verify/stage4"
TOP=tt_um_attention_head_gf
fail=0
sha() { [ -f "$1" ] && shasum -a 256 "$1" | cut -d' ' -f1; }
chk() { if [ -n "$3" ] && [ "$2" = "$3" ]; then echo "PASS  $1  ${3:0:16}"; else echo "FAIL  $1  expected ${2:0:16} got ${3:-<missing>}"; fail=1; fi; }
echo "run    $RUN"; echo "mirror $MIR"; [ -n "$COMMIT" ] && echo "commit $COMMIT"

# check 0
chk "check0 src/config.json" 98d7c357d0276a80dead1a2b89e1facc7f41f20724b4fa63f53841ff614228f3 "$(sha "$MIR/src/config.json")"
chk "check0 src/w1_pnr.sdc" 9c6ef1228ebed4938b2fe88fc2bc3217483188247422cf80fb080bb7c287b8bd "$(sha "$MIR/src/w1_pnr.sdc")"
chk "check0 src/w1_signoff.sdc" 34c8f331c366db51a78ed8a0d2a7bbac3b6c1cfe0277a04c6aca9ba4948e7f78 "$(sha "$MIR/src/w1_signoff.sdc")"

# check 2 (layout identity)
F="$RUN/final"
chk "layout nl" faee98438c14315d803dff2ecba02a2334196062012615b4800b8f57366a7fb5 "$(sha "$F/nl/$TOP.nl.v")"
chk "layout pnl" 39e40bccf5b20b9f4609c9cbda1d972e252d9cf8ddcc6cd9fed0b817256e7639 "$(sha "$F/pnl/$TOP.pnl.v")"
chk "layout def" ca68f66f6c46ab6652ee58d06c10af49efefd04f61e8a2828448ef971c1ace8e "$(sha "$F/def/$TOP.def")"
chk "layout odb" a04a0edb51591ed01eb15c73018783606cea98208bff3f98a4cc0cd35262b1cf "$(sha "$F/odb/$TOP.odb")"
g=""; [ -f "$F/gds/$TOP.gds" ] && g=$(python3 "$REPO/pd_flow/postsignoff/flow_gate/scripts/gds_notime_sha.py" "$F/gds/$TOP.gds" | cut -d' ' -f1)
chk "layout gds_notime" 2b6f65fe97a2d3d605ad4be2b0fad8c562ce16c7e7589f6fba4c4ea06cb043bf "$g"
for c in max:b74f76b937893b97020bc2134307a58a3c1d36ff1929d8f8a948a2874a6c7e8f \
         nom:792333d3330a2e7dd83fe7d48b200f00de6cd6c943c2c90d753feaef59be042e \
         min:b3bc973b8dd5642385696d2044d00c04f50a4ec52aadf3f4185c82f779b00300; do
  k=${c%%:*}; v=${c#*:}; f="$F/spef/$k/$TOP.$k.spef"; a=""
  [ -f "$f" ] && a=$(grep -v '^\*DATE' "$f" | shasum -a 256 | cut -d' ' -f1)
  chk "layout spef_nodate_$k" "$v" "$a"
done
chk "reference metrics file" 4af84cf871ef7adc144d0de5bda04483a300edca2f4ff9b59a30324ecb11774a "$(sha "$S4/identity/r3d_metrics_ref.json")"
m=$(python3 - "$F/metrics.json" "$S4/identity/r3d_metrics_ref.json" <<'EOF'
import json, sys
try:
    a, b = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))
except Exception as e:
    print('unreadable'); sys.exit()
d = sorted(k for k in set(a) | set(b) if a.get(k, '<absent>') != b.get(k, '<absent>'))
print('equal' if len(b) == 312 and not d else f'{len(d)} differ: {d[:5]}')
EOF
)
chk "metrics (312 keys, no exemption)" equal "$m"

# check 10 (step-32 pin)
chk "step-32 DEF" dd4683e6f65f76d98ca33103e33d768ab8f573ae9b59e26b9b15ec25ce22692b "$(sha "$RUN/32-openroad-repairdesignpostgpl/$TOP.def")"

# tools
while read -r h f; do chk "tool stage4/tools/$f" "$h" "$(sha "$S4/tools/$f")"; done < "$S4/tools_sha256.txt"
# the creator's copies (scripts/vtools_r3/), if the gate is run from them: byte-identical to mine, except the
# scratch/container prefix (wv_vt3_ for wvv_) in gate_physical.sh, gl_test.sh and run_sta_spef.sh
V="$REPO/pd_flow/postsignoff/waived/scripts/vtools_r3"
while read -r h f; do
  [ -f "$V/$f" ] || { echo "NOTE  vtools_r3/$f absent (not used by the gate)"; continue; }
  case "$f" in
    gate_physical.sh|gl_test.sh|run_sta_spef.sh) a=$(sed 's/wv_vt3_/wvv_/g' "$V/$f" | shasum -a 256 | cut -d' ' -f1); n=" (after wv_vt3_ -> wvv_)";;
    *) a=$(sha "$V/$f"); n="";;
  esac
  chk "copy vtools_r3/$f = mine$n" "$h" "$a"
done < "$S4/tools_sha256.txt"
while read -r h f; do chk "repo script $f" "$h" "$(sha "$REPO/$f")"; done <<'EOF'
828751178e74ac10a8870650b3e27b2f3215add1e17eb873164cd8bf904d305e pd_flow/postsignoff/flow_gate/scripts/gds_notime_sha.py
60ae3dc31f079ff4b7020314c08a2e608285913dab0c07e6653eb2e8163d81ac pd_flow/scripts/signoff_gate.py
ef529d53a6f4ddf8f10ca2ddec15ef04f96ddad069a60cebbb706eb357bbed77 pd_flow/scripts/tt_precheck.sh
36c107dd4ae7d156561993355455f64601bafb66abbe8f0b8917b8fb0781afec pd_flow/final_assembly/eqy_chip/run_chip_equiv.sh
EOF

# commit (required change 8 and stage-4 required change 1)
if [ -n "$COMMIT" ]; then
  while read -r h f; do
    a=""; git -C "$REPO" cat-file -e "$COMMIT:$f" 2>/dev/null && a=$(git -C "$REPO" show "$COMMIT:$f" | shasum -a 256 | cut -d' ' -f1)
    chk "committed $f" "$h" "$a"
  done <<'EOF'
98d7c357d0276a80dead1a2b89e1facc7f41f20724b4fa63f53841ff614228f3 src/config.json
9c6ef1228ebed4938b2fe88fc2bc3217483188247422cf80fb080bb7c287b8bd src/w1_pnr.sdc
34c8f331c366db51a78ed8a0d2a7bbac3b6c1cfe0277a04c6aca9ba4948e7f78 src/w1_signoff.sdc
ab60ccba99b6e00a0a0cadb65a37a399e40384b312190fe674a89ba9c3ca6931 pd_flow/postsignoff/waived/scripts/vtools_r3/check_mgp_handoff.py
2973c52c251b1eb03adfd6a1b833a8ee1ee28ddaa0f3b6e8ae7fa20ecbe4bacf pd_flow/postsignoff/waived/scripts/tetris/freeze.py
77bae7100e8a67f63954b6de943f98f0277d326adf5b3584c9a2774b67e2cec5 pd_flow/postsignoff/waived/scripts/tetris/defnets.py
39c52c316d296c3e5f098af37cf53b2f54546cff47f4d514cf19dfbc460328ef pd_flow/chip_partition_b/tools/pdlib.py
11f850020dd0d5a41366dee7c3707b2a3a8cba913f718432e159cffe14ffd143 pd_flow/postsignoff/waived/placements/fz_r3d/freeze_args.json
9684767138d9aa474bf0b93062e0ab4842ed98cdcb04c1a3ff5fb1e659cd4325 pd_flow/postsignoff/waived/placements/fz_r3d/freeze_report.json
2a2fd518e88343d46f9a0c512fd8670cd75b2cfd6086953341da963379cba40e pd_flow/postsignoff/waived/placements/fz_r3d/macro_placement.cfg
f639d2b3bed8a7e766de75d24012db30de2949b5f2a1e66619ce84427eb31d7e pd_flow/postsignoff/waived/placements/fz_r3d/manual_global_placements.json
eb95d98703a46c19d4198d93559d9b1234737ffcbbed9a90989ef7b11d447e2c pd_flow/postsignoff/waived/placements/fz_r3d/placement.json
EOF
  for f in pd_flow/postsignoff/waived/plan/PLAN_round2.txt pd_flow/postsignoff/waived/plan/PLAN_round3.txt; do
    if git -C "$REPO" cat-file -e "$COMMIT:$f" 2>/dev/null; then echo "PASS  committed $f (present)"; else echo "FAIL  committed $f missing"; fail=1; fi
  done
  ch=$(git -C "$REPO" diff --name-only 7b53fea "$COMMIT" -- src test info.yaml tt .github | sort | tr '\n' ' ')
  chk "build inputs changed since 7b53fea" "src/config.json src/w1_pnr.sdc src/w1_signoff.sdc " "$ch"
else
  echo "NOTE  no commit given: the committed-file checks were not run"
fi

if [ $fail -eq 0 ]; then echo "PINS: PASS"; exit 0; else echo "PINS: FAIL"; exit 1; fi
