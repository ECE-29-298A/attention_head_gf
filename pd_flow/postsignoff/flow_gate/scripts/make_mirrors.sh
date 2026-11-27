#!/bin/bash
# Builds the four flow-gate control mirrors (what was run on 2026-11-27; see ../REPORT.md).
#   gate_base   rsync of the shipped mirror without runs/ and tt_submission/ (src/ byte-identical to HEAD 4f61220)
#   gate_pos         base + config.patch
#   gate_negcap      base + config.patch, then MAX_FANOUT_CONSTRAINT 16 -> 20 and DESIGN_REPAIR_MAX_WIRE_LENGTH removed
#                    (= wc_ref4's settings, the pre-F3 config with 2 cap violations)
#   gate_negsetup_p  base + config.patch, then CLOCK_PERIOD 100 -> 45
#   gate_negsetup_u  base (no patch),     then CLOCK_PERIOD 100 -> 45
# Then: for n in pos negcap negsetup_p negsetup_u; do run_harden.sh ~/ttharden/gate_$n; done
set -euo pipefail
T=/Users/samuelzhang/ttharden
PATCH="$(cd "$(dirname "$0")/.." && pwd)/config.patch"
mkdir -p $T/gate_base
rsync -a --exclude runs/ --exclude tt_submission/ $T/attention_head_gf/ $T/gate_base/
for n in pos negcap negsetup_p negsetup_u; do rsync -a --delete $T/gate_base/ $T/gate_$n/; done
for n in pos negcap negsetup_p; do (cd $T/gate_$n && git apply "$PATCH"); done
python3 - <<'PY'
T = '/Users/samuelzhang/ttharden'
def edit(p, pairs):
    s = open(p).read()
    for a, b in pairs:
        assert s.count(a) == 1, (p, a)
        s = s.replace(a, b)
    open(p, 'w').write(s)
edit(f'{T}/gate_negcap/src/config.json', [('  "MAX_FANOUT_CONSTRAINT": 16,\n', '  "MAX_FANOUT_CONSTRAINT": 20,\n'),
                                         ('  "DESIGN_REPAIR_MAX_WIRE_LENGTH": 300,\n', '')])
for n in ('gate_negsetup_p', 'gate_negsetup_u'):
    edit(f'{T}/{n}/src/config.json', [('  "CLOCK_PERIOD": 100,\n', '  "CLOCK_PERIOD": 45,\n')])
PY
