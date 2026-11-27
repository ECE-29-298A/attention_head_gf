#!/bin/bash
# run_eqy_bridge.sh <cand_dir> <OUTPUTS>: EQY form of the observer bridge (eqy_bridge.eqy.in: one partition,
# SAT depth 1, observers + all same-named nets matched; no assumptions). Run after make_bridge.py.
export PATH="/Library/Frameworks/Python.framework/Versions/3.12/bin:$HOME/.local/bin:/opt/homebrew/bin:$PATH"
H="$(cd "$(dirname "$0")" && pwd)"; C="$1"; n=$(basename "$C"); O=$2
python3 "$H/make_bridge.py" "$C" > /dev/null || exit 1
E="$H/../runs/$n/eqy_bridge_O$O"; rm -rf "$E"; mkdir -p "$E"
cp "$H/B_gold.sv" "$E/gold.sv"; cp "$H/C_$n.sv" "$E/gate.sv"
for f in mac_unit.v ripple_add.v max_reg.v exp_lut.v divider.v; do cp /Users/samuelzhang/ttharden/wc_ref2/src/$f "$E/"; done
sed "s/@O@/$O/" "$H/eqy_bridge.eqy.in" > "$E/eq.eqy"
(cd "$E" && timeout 1800 /usr/local/bin/python3 ~/.local/bin/eqy -j 1 -f eq.eqy > eqy.log 2>&1)
P=$(python3 -c "import json,sys; d=json.load(open(sys.argv[1])); print(len(d.get('outputs', d) if isinstance(d, dict) else d))" "$E"/eq/partitions/*.json 2>/dev/null | head -1)
echo "$n O$O: eqy_bridge=$(grep -o 'DONE ([A-Z]*' "$E/eqy.log" | tail -1 | tr -d '(' | sed 's/DONE //')/$(grep -c 'Successfully proved equivalence of partition' "$E/eqy.log")p"
