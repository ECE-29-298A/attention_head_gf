#!/bin/bash
# Verifier stage 6, A.3: are the GDS and LEF tracked on the submission branch the signed-off ones?
# usage: a3_gds_lef.sh <repo> <commit> <new scratch dir ~/ttharden/wvv_*>
# Pins (mine, stage 4/5): GDS without timestamps 2b6f65fe...; raw GDS of the 7026faf arm64 build c12a48b6...;
# gds_notime_sha.py 82875117.... LEF: the final LEF of every build of this layout (7026faf, its r3d rehearsals,
# and both ca67175f builds) must have one hash, and the tracked LEF must be it.
set -u
REPO="$1"; C="$2"; SCR="$3"
mkdir "$SCR" || exit 2
TOP=tt_um_attention_head_gf
K=/Applications/klayout.app/Contents/MacOS/klayout
T="$(cd "$(dirname "$0")" && pwd)"
PIN_NT=2b6f65fe97a2d3d605ad4be2b0fad8c562ce16c7e7589f6fba4c4ea06cb043bf
PIN_RAW=c12a48b6b36593e9d94cee10522fc7d1b9a2c5a8d09c1d805f1a0c0541326a68
PIN_SCRIPT=828751178e74ac10a8870650b3e27b2f3215add1e17eb873164cd8bf904d305e
NT="$REPO/pd_flow/postsignoff/flow_gate/scripts/gds_notime_sha.py"
fails=0
chk() { if [ "$1" = "$2" ]; then echo "PASS  $3"; else echo "FAIL  $3 (got $1, want $2)"; fails=$((fails+1)); fi; }
sha() { shasum -a 256 "$1" | cut -d' ' -f1; }
git -C "$REPO" show "$C:gds/$TOP.gds" > "$SCR/tracked.gds"
git -C "$REPO" show "$C:lef/$TOP.lef" > "$SCR/tracked.lef"
git -C "$REPO" show "$C:gds/gds_notime_sha.py" > "$SCR/tracked_gds_notime_sha.py"
chk "$(sha "$NT")" $PIN_SCRIPT "the pinned hash script in the repository is the one I pinned"
chk "$(sha "$SCR/tracked_gds_notime_sha.py")" $PIN_SCRIPT "gds/gds_notime_sha.py on the branch = my pin"
chk "$(git -C "$REPO" ls-tree "$C" gds/gds_notime_sha.py | cut -c1-6)" 100755 "gds/gds_notime_sha.py mode 100755"
chk "$(sha "$SCR/tracked.gds")" $PIN_RAW "tracked GDS raw sha256 = the 7026faf arm64 build's final GDS (my pin)"
chk "$(python3 "$NT" "$SCR/tracked.gds" | cut -d' ' -f1)" $PIN_NT "tracked GDS without timestamps = 2b6f65fe (my pin)"
B="$HOME/ttharden"
L0=$(sha "$SCR/tracked.lef")
echo "tracked LEF sha256 $L0 ($(wc -c < "$SCR/tracked.lef" | tr -d ' ') bytes)"
for m in orch_7026faf_arm64 orch_7026faf_amd64 wv_r3d wv_r3p_r3d_arm wv_r3p_r3d_amd orch_sub_ca67175_arm64 orch_sub_ca67175_amd64; do
  g="$B/$m/runs/wokwi/final/gds/$TOP.gds"; l="$B/$m/runs/wokwi/final/lef/$TOP.lef"
  echo "-- $m: raw GDS $(sha "$g" | cut -c1-16)..."
  chk "$(python3 "$NT" "$g" | cut -d' ' -f1)" $PIN_NT "$m final GDS without timestamps = 2b6f65fe"
  chk "$(sha "$l")" "$L0" "$m final LEF = tracked LEF"
done
echo "-- second method: KLayout $("$K" -b -v 2>&1 | head -1 | cut -d' ' -f2) LayoutDiff (geometry, cells, instances, texts, properties)"
for m in orch_sub_ca67175_arm64 orch_sub_ca67175_amd64 orch_7026faf_amd64; do
  out=$("$K" -b -r "$T/a3_layout_diff.py" -rd a="$SCR/tracked.gds" -rd b="$B/$m/runs/wokwi/final/gds/$TOP.gds" 2>&1)
  echo "$out" | grep -E "^(a|b):" | sed 's/^/      /'
  chk "$(echo "$out" | grep -c '^LAYOUT_DIFF: SAME$')" 1 "KLayout: tracked GDS = $m final GDS"
done
echo "-- control: a different layout (c4643b6 build) must be DIFFERENT"
out=$("$K" -b -r "$T/a3_layout_diff.py" -rd a="$SCR/tracked.gds" -rd b="$B/orch_c4643b6_arm64/runs/wokwi/final/gds/$TOP.gds" 2>&1)
chk "$(echo "$out" | grep -c '^LAYOUT_DIFF: DIFFERENT$')" 1 "KLayout control: tracked GDS != c4643b6 final GDS"
echo "$out" | grep -v -E "^(a|b):|LAYOUT_DIFF" | head -8 | sed 's/^/      /'
echo "-- control: one byte of geometry changed in a copy must change the timestamp-free hash"
python3 - "$SCR/tracked.gds" "$SCR/mutated.gds" <<'PYEOF'
import struct, sys
d = bytearray(open(sys.argv[1], 'rb').read()); i = 0
while i < len(d):
    (n,) = struct.unpack('>H', d[i:i + 2])
    if n == 0: break
    if d[i + 2] == 0x10:          # XY record: move the first coordinate by one database unit
        (x,) = struct.unpack('>i', d[i + 4:i + 8]); d[i + 4:i + 8] = struct.pack('>i', x + 1); break
    i += n
open(sys.argv[2], 'wb').write(d)
PYEOF
m=$(python3 "$NT" "$SCR/mutated.gds" | cut -d' ' -f1)
if [ "$m" != "$PIN_NT" ]; then echo "PASS  hash control: mutated copy hashes to ${m:0:16}..., not the pin"; else echo "FAIL  hash control"; fails=$((fails+1)); fi
out=$("$K" -b -r "$T/a3_layout_diff.py" -rd a="$SCR/tracked.gds" -rd b="$SCR/mutated.gds" 2>&1)
chk "$(echo "$out" | grep -c '^LAYOUT_DIFF: DIFFERENT$')" 1 "KLayout control: one coordinate moved by 1 dbu is DIFFERENT"
echo "A3_GDS_LEF: $([ $fails = 0 ] && echo PASS || echo FAIL) ($fails failed)"
exit $([ $fails = 0 ] && echo 0 || echo 1)
