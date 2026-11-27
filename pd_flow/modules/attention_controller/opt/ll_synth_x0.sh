#!/bin/bash
# Private copy of mac_unit/opt/ll_synth_x0.sh (attention_controller Agent 3). Shipping x0 config
# (config_merged.json + pnr_exclude_md.cells of /Users/samuelzhang/ttharden/wc_ref2, identical to md_x0_full).
# Usage: ll_synth_x0.sh <rtl_dir> <tag> -> prints "tag area_um2 cells"; run dir /Users/samuelzhang/ttharden/llsynth/<tag>/.
# Golden (wc_ref2 src) must reproduce wc_ref2 06-yosys-synthesis: 39,632.1408 um2, 1,347 cells, netlist f2e8ad43.
set -euo pipefail
RTL="$(cd "$1" && pwd)"; TAG="$2"
BASE=/Users/samuelzhang/ttharden/wc_ref2
W=/Users/samuelzhang/ttharden/llsynth/$TAG
rm -rf "$W"; mkdir -p "$W/src"
cp "$BASE/src/config_merged.json" "$BASE/src/pnr_exclude_md.cells" "$W/src/"
for f in project.v attention_controller.sv mac_unit.v ripple_add.v max_reg.v exp_lut.v divider.v; do
    cp "$RTL/$f" "$W/src/"
done
ln -s "$BASE/tt" "$W/tt"; mkdir -p "$W/runs/synth"
source /Users/samuelzhang/ttsetup/env.sh
cd "$W"
python -m librelane --docker-no-tty --dockerized --pdk-root "$PDK_ROOT" --pdk gf180mcuD \
    --run-tag synth --force-run-dir runs/synth --to Yosys.Synthesis src/config_merged.json \
    > "$W/librelane.log" 2>&1 || { tail -30 "$W/librelane.log"; exit 1; }
J=$(ls "$W"/runs/synth/*-yosys-synthesis/reports/stat.json)
python3 - "$J" "$TAG" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
top = d.get("design") or next(iter(d["modules"].values()))
print(sys.argv[2], top["area"], top["num_cells"])
PY
