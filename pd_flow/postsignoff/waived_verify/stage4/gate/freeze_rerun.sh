#!/usr/bin/env bash
# Verifier stage 4, check 10c: re-run the placement generator for r3d and compare its outputs byte for byte.
#
# usage: freeze_rerun.sh <new empty output dir, e.g. ~/ttharden/wvv_freeze_gate1> [<repo root>]
#   <repo root> defaults to the working tree; pass a clean export of the implementation commit to test the
#   committed freeze.py, defnets.py and placements/fz_r3d/ instead.
# Checks: the three input DEFs have the pinned sha256s; freeze.py run with placements/fz_r3d/freeze_args.json
# (output directory replaced) writes manual_global_placements.json, macro_placement.cfg, placement.json and
# freeze_report.json byte-identical to placements/fz_r3d/. Exit 0 only if all hold.
set -u
[ $# -ge 1 ] || { echo "usage: $0 <new output dir> [<repo root>]"; exit 2; }
OUT="$1"; ROOT="${2:-/Users/samuelzhang/Desktop/2B ECE/attention_head_gf}"
W="$ROOT/pd_flow/postsignoff/waived"
[ -e "$OUT" ] && { echo "refusing: $OUT exists (use a new directory)"; exit 2; }
mkdir -p "$OUT" || exit 2
fail=0
chk() { if [ -n "$3" ] && [ "$2" = "$3" ]; then echo "PASS  $1"; else echo "FAIL  $1  expected ${2:0:16} got ${3:-<missing>}"; fail=1; fi; }
sha() { [ -f "$1" ] && shasum -a 256 "$1" | cut -d' ' -f1; }
H=/Users/samuelzhang/ttharden
chk "input REF step 35 DEF" 9656070d257cdececf70289c28157acc37278d6c184936bd81bab4e30d0de02f "$(sha $H/orch_head_17808ff/runs/wokwi/35-openroad-cts/tt_um_attention_head_gf.def)"
chk "input REF step 32 DEF" b627f4bf170f0203082347fa9cb2a18ef2dad2286ff7ea1f2fb2625644191201 "$(sha $H/orch_head_17808ff/runs/wokwi/32-openroad-repairdesignpostgpl/tt_um_attention_head_gf.def)"
chk "input candidate step-32 DEF (p_r3a probe)" dd4683e6f65f76d98ca33103e33d768ab8f573ae9b59e26b9b15ec25ce22692b "$(sha $H/wv_p_r3a/runs/s32probe/32-openroad-repairdesignpostgpl/tt_um_attention_head_gf.def)"
chk "freeze_args.json" 11f850020dd0d5a41366dee7c3707b2a3a8cba913f718432e159cffe14ffd143 "$(sha "$W/placements/fz_r3d/freeze_args.json")"
chk "freeze.py" 2973c52c251b1eb03adfd6a1b833a8ee1ee28ddaa0f3b6e8ae7fa20ecbe4bacf "$(sha "$W/scripts/tetris/freeze.py")"
chk "defnets.py" 77bae7100e8a67f63954b6de943f98f0277d326adf5b3584c9a2774b67e2cec5 "$(sha "$W/scripts/tetris/defnets.py")"
# freeze.py imports pdlib from the hard-coded working tree (freeze.py line 38), whatever <repo root> is
chk "pdlib.py (working tree, imported)" 39c52c316d296c3e5f098af37cf53b2f54546cff47f4d514cf19dfbc460328ef "$(sha "/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/chip_partition_b/tools/pdlib.py")"
python3 - "$W/placements/fz_r3d/freeze_args.json" "$OUT/fz_r3d" "$W/scripts/tetris/freeze.py" > "$OUT/run.sh" <<'EOF'
import json, sys, shlex
a = json.load(open(sys.argv[1]))['argv']
assert a[2] == 'placements/fz_r3d', a[2]
a[2] = sys.argv[2]
print('python3 ' + shlex.quote(sys.argv[3]) + ' ' + ' '.join(shlex.quote(x) for x in a))
EOF
(cd "$OUT" && bash run.sh > freeze.stdout 2>&1); echo "freeze.py rc=$?"
for f in manual_global_placements.json macro_placement.cfg placement.json freeze_report.json; do
  if cmp -s "$OUT/fz_r3d/$f" "$W/placements/fz_r3d/$f"; then echo "PASS  $f byte-identical"; else echo "FAIL  $f differs or is missing"; fail=1; fi
done
if [ $fail -eq 0 ]; then echo "GENERATOR: PASS"; exit 0; else echo "GENERATOR: FAIL"; exit 1; fi
