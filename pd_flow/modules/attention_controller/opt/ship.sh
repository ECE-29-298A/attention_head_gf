#!/bin/bash
# ship.sh <cand_dir>... : shipped-flow (x0 config) synthesis in the wc_ref2 context (wc_ref2/src = x0 + divider c06
# + mac_unit c09) with attention_controller.sv and/or project.v replaced by the files present in <cand_dir>.
# One job at a time (Agent 3 budget); waits while 2 or more Docker containers are up. Tag ac_<name>.
# stat.json, netlist, console line -> shipped_flow/; in-context cone split (cone.py) -> <name>.cone.json.
HERE="$(cd "$(dirname "$0")" && pwd)"
source /Users/samuelzhang/ttsetup/env.sh >/dev/null 2>&1
for C in "$@"; do
    n=$(basename "$C"); t=ac_$n
    while [ "$(docker ps -q | wc -l)" -ge 2 ]; do echo "waiting: 2 containers up" >&2; sleep 15; done
    R="$HERE/runs/$n/rtl"; rm -rf "$R"; mkdir -p "$R"
    for f in project.v attention_controller.sv mac_unit.v ripple_add.v max_reg.v exp_lut.v divider.v; do cp /Users/samuelzhang/ttharden/wc_ref2/src/$f "$R/"; done
    for f in attention_controller.sv project.v; do [ -f "$C/$f" ] && cp "$C/$f" "$R/"; done
    "$HERE/ll_synth_x0.sh" "$R" "$t" > "$HERE/shipped_flow/$n.txt" 2>&1
    W=/Users/samuelzhang/ttharden/llsynth/$t
    cp "$W"/runs/synth/*-yosys-synthesis/reports/stat.json "$HERE/shipped_flow/$n.stat.json" 2>/dev/null
    cp "$W"/runs/synth/*-yosys-synthesis/*.nl.v "$HERE/shipped_flow/$n.nl.v" 2>/dev/null
    python3 "$HERE/cone.py" --json "$HERE/shipped_flow/$n.nl.v" > "$HERE/shipped_flow/$n.cone.json" 2>"$HERE/shipped_flow/$n.cone.err"
    echo "$(tail -1 "$HERE/shipped_flow/$n.txt") $(python3 -c 'import json,sys; r=json.load(open(sys.argv[1])); print("ctrl=%.1f (ff %d/%.1f) shared=%.1f rest=%.1f sha=%s" % (r["ctrl_area"], r["ctrl_flops"], r["ctrl_flop_area"], r["shared_area"], r["rest_area"], r["sha"][:8]))' "$HERE/shipped_flow/$n.cone.json" 2>/dev/null)"
done
