#!/bin/bash
# Agent 2: clean rerun of the attention_controller contract from `git archive HEAD` (unmodified),
# then every mutant through that copy (2 jobs). Usage: rerun_git_archive.sh <scratch_dir>
set -u
R="$(cd "$(dirname "$0")" && pwd)"; ROOT="$(cd "$R/../../../.." && pwd)"; S=$1
rm -rf "$S/head" && mkdir -p "$S/head" && (cd "$ROOT" && git archive HEAD pd_flow/modules/attention_controller/verif pd_flow/modules/attention_controller/snapshot pd_flow/scripts python) | tar -x -C "$S/head"
V="$S/head/pd_flow/modules/attention_controller/verif"
mkdir -p "$R/rerun"; (cd "$V" && ./run_all.sh --jobs 2 > "$R/rerun/golden.console.txt" 2>&1); echo "golden rc=$?"
cp "$V/results.json" "$R/rerun/golden_results.json"
(cd "$V" && ./run_all.sh --gate --rtl gate/netlists/attention_controller_8_gf180.v --out "$S/gate_golden" --jobs 2 > "$R/rerun/gate_golden.console.txt" 2>&1); echo "gate golden rc=$?"
cp "$S/gate_golden/results.json" "$R/rerun/gate_golden_results.json"
export CONTRACT_VERIF="$V"
cd "$R" && /usr/local/bin/python3 run_mutants.py mutants/*.sv > mutant_runs_rtl.console.txt 2>&1
rm -rf gate_mutants; cp "$V/gate/netlists/attention_controller_8_gf180.v" gate_netlists/agent1_golden_8.v
/usr/local/bin/python3 make_gate_mutants.py > gate_mutants.build.txt 2>&1
cp gate_netlists/agent1_golden_8.v gate_mutants/g00_golden_agent1.v
/usr/local/bin/python3 -c "
import json;m=json.load(open('gate_mutants/MANIFEST.json'));m['g00_golden_agent1']={'class':'equivalent','description':'Agent 1 golden netlist itself (baseline)'};json.dump(m,open('gate_mutants/MANIFEST.json','w'),indent=1)"
/usr/local/bin/python3 run_mutants.py --gate gate_mutants/*.v > mutant_runs_gate.console.txt 2>&1
echo all-done
