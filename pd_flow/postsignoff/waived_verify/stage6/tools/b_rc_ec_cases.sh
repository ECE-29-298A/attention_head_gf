#!/bin/bash
# Verifier stage 6, B: odd cases for run_complete_check.py and expect_compare.sh at 8429e61c (copies from git; no stubs).
# usage: b_rc_ec_cases.sh <repo> <shipped run dir> <new scratch dir ~/ttharden/wvv_*>
set -u
REPO="$1"; RUN="$2"; W="$3"; mkdir "$W" || exit 2; TOP=tt_um_attention_head_gf
mkdir -p "$W/repo/pd_flow/postsignoff/integration" "$W/repo/pd_flow/postsignoff/flow_gate/scripts"
for f in run_complete_check.py expect_compare.sh; do git -C "$REPO" show 8429e61c:pd_flow/postsignoff/integration/$f > "$W/repo/pd_flow/postsignoff/integration/$f"; done
git -C "$REPO" show 8429e61c:pd_flow/postsignoff/flow_gate/scripts/gds_notime_sha.py > "$W/repo/pd_flow/postsignoff/flow_gate/scripts/gds_notime_sha.py"
RC=(python3 -I "$W/repo/pd_flow/postsignoff/integration/run_complete_check.py"); EC=(bash "$W/repo/pd_flow/postsignoff/integration/expect_compare.sh" "$W/repo")
c() { local n="$1" want="$2"; shift 2; "$@" > "$W/$n.out" 2>&1; local rc=$?; local ok=WRONG; case "$want" in nz) [ $rc -ne 0 ] && ok=OK;; *) [ "$rc" = "$want" ] && ok=OK;; esac
  printf '%-44s want rc=%-3s got rc=%-2s %-5s :: %s\n' "$n" "$want" "$rc" "$ok" "$(tail -1 "$W/$n.out" | cut -c1-100)"; }
mk() { rm -rf "$W/$1"; mkdir -p "$W/$1/final"; cp "$RUN/flow.log" "$RUN/error.log" "$W/$1/"; cp "$RUN/final/metrics.json" "$W/$1/final/"; }
setm() { python3 -I - "$W/$1/final/metrics.json" "$2" <<'PY'
import json, sys
p = sys.argv[1]; m = json.load(open(p)); exec(sys.argv[2]); json.dump(m, open(p, 'w'), allow_nan=True)
PY
}
echo "== run_complete_check.py"
c RC1_no_argument 2 "${RC[@]}"
c RC2_two_arguments 2 "${RC[@]}" "$RUN" "$RUN"
c RC3_nonexistent_dir nz "${RC[@]}" "$W/nope"
mk RC4_infinite; setm RC4_infinite "m['flow__errors__count'] = float('inf')"; c RC4_metric_infinite nz "${RC[@]}" "$W/RC4_infinite"
mk RC5_negative; setm RC5_negative "m['design__violations'] = -1"; c RC5_metric_negative nz "${RC[@]}" "$W/RC5_negative"
mk RC6_bool; setm RC6_bool "m['design__violations'] = False"; c RC6_metric_false_instead_of_0 nz "${RC[@]}" "$W/RC6_bool"
mk RC7_nan; setm RC7_nan "m['design__violations'] = float('nan')"; c RC7_metric_nan nz "${RC[@]}" "$W/RC7_nan"
mk RC8_flow_complete_indented; sed -i.bak 's/^Flow complete\./  Flow complete./' "$W/RC8_flow_complete_indented/flow.log"; rm "$W/RC8_flow_complete_indented/flow.log.bak"; c RC8_flow_complete_not_at_line_start nz "${RC[@]}" "$W/RC8_flow_complete_indented"
echo "== expect_compare.sh"
cp() { command cp "$@"; }
view() { rm -rf "$1"; mkdir -p "$1/runs/wokwi/final" "$1/src"; for d in nl pnl def odb gds spef lef; do command cp -R "$RUN/final/$d" "$1/runs/wokwi/final/"; done; command cp "$RUN/final/metrics.json" "$1/runs/wokwi/final/"; command cp "$RUN/../../src/config_merged.json" "$1/src/"; }
view "$W/with space"; c EC1_run_path_with_a_space 0 "${EC[@]}" "$RUN" "$W/with space/runs/wokwi"
ln -s "$RUN" "$W/link_to_run"; c EC2_expected_is_a_symlink_to_the_run 2 "${EC[@]}" "$W/link_to_run" "$RUN"
view "$W/copy"; c EC3_expected_is_a_copy_of_the_run 0 "${EC[@]}" "$W/copy/runs/wokwi" "$RUN"
view "$W/lef"; sed -i.bak '1s/^/# edited\n/' "$W/lef/runs/wokwi/final/lef/$TOP.lef"; rm "$W/lef/runs/wokwi/final/lef/$TOP.lef.bak"; c EC4_only_the_LEF_differs__not_compared 0 "${EC[@]}" "$RUN" "$W/lef/runs/wokwi"
view "$W/gdsrot"; python3 -I - "$W/gdsrot/runs/wokwi/final/gds/$TOP.gds" <<'PY'
import struct, sys
p = sys.argv[1]; d = bytearray(open(p, 'rb').read()); i = 0
while i < len(d):
    (n,) = struct.unpack('>H', d[i:i + 2])
    if n == 0: break
    if d[i + 2] == 0x10:
        (x,) = struct.unpack('>i', d[i + 4:i + 8]); d[i + 4:i + 8] = struct.pack('>i', x + 1); break
    i += n
open(p, 'wb').write(d)
PY
c EC5_gds_one_coordinate_moved 1 "${EC[@]}" "$RUN" "$W/gdsrot/runs/wokwi"
