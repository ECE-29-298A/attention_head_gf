#!/bin/bash
# Run tools/or_estimate.tcl on an ODB of a finished run, with that run's own resizer environment (the
# RepairDesignPostGPL step's _env.tcl with CURRENT_ODB replaced and SAVE_* removed), all 9 PnR corners as the
# resizer steps load them. The run directory is mounted read-only. One container.
# usage: run_or_estimate.sh <run_dir> <odb (path inside run_dir)> <out_dir> <placement|grt> [nets_file]
#   env WV_PROBE_LIMITS="2.4 2.7"  optional distribution dumps at max_ss
#   env WV_LAYER_RC=<file>   optional shell file exporting _LAYER_RC_<i> (LibreLane LAYERS_RC env format) to test a calibration
#   env WV_TCL=or_rc_probe.tcl  run the RC probe instead of the estimate
set -uo pipefail
TOOLS="$(cd "$(dirname "$0")" && pwd)"
RUN="$(cd "${1:?run_dir}" && pwd)"; ODB="${2:?odb}"; OUT="${3:?out_dir}"; EST="${4:?placement|grt}"; NETS="${5:-}"
IMG=ghcr.io/librelane/librelane:3.0.14
PDKV=/Users/samuelzhang/ttsetup/pdk/ciel/gf180mcu/versions/54435919abffb937387ec956209f9cf5fd2dfbee
LL=/nix/store/f8bhalkl3s4vjwd7g271xz92bra8yrm5-python3-3.13.9-env/lib/python3.13/site-packages/librelane
mkdir -p "$OUT"; OUT="$(cd "$OUT" && pwd)"
case "$ODB" in /*) ;; *) ODB="$RUN/$ODB";; esac
[ -f "$ODB" ] || { echo "missing $ODB" >&2; exit 2; }
ENVSRC=$(ls -d "$RUN"/*-openroad-repairdesignpostgpl | head -1)/_env.tcl
[ -f "$ENVSRC" ] || { echo "missing $ENVSRC" >&2; exit 2; }
W=$(mktemp -d /Users/samuelzhang/ttharden/wvv_ore.XXXXXX)
cp "$TOOLS/or_estimate.tcl" "$TOOLS/or_rc_probe.tcl" "$W/"
[ -n "${WV_LAYER_RC:-}" ] && cp "$WV_LAYER_RC" "$W/layer_rc.sh"
[ -n "$NETS" ] && cp "$NETS" "$W/nets.txt"
grep -v -E '^set ::env\((SAVE_|CURRENT_ODB|STEP_DIR)' "$ENVSRC" > "$W/env.tcl"
echo "set ::env(CURRENT_ODB) $ODB" >> "$W/env.tcl"
python3 - "$RUN/resolved.json" "$W/lib_corners.sh" "$W/excluded.txt" <<'PY'
import json, sys, fnmatch, shlex
r = json.load(open(sys.argv[1]))
with open(sys.argv[2], 'w') as f:
    for i, c in enumerate(r['STA_CORNERS']):
        libs = next(v for k, v in r['LIB'].items() if fnmatch.fnmatch(c, k))
        f.write(f'export _LIB_CORNER_{i}={shlex.quote(" ".join([c] + libs))}\n')
ex = list(r.get('EXTRA_EXCLUDED_CELLS') or [])
p = r.get('PNR_EXCLUDED_CELL_FILE')
if p:
    ex += [l.strip() for l in open(p) if l.strip() and not l.startswith('#')]
open(sys.argv[3], 'w').write(' '.join(ex))
PY
{ [ -n "${WV_PROBE_LIMITS:-}" ] && printf 'export WV_PROBE_LIMITS=%q\n' "$WV_PROBE_LIMITS"; true; } > "$W/opt.env"
cat > "$W/go.sh" <<EOF
set -u
cd $W
. $W/lib_corners.sh
[ -f $W/layer_rc.sh ] && . $W/layer_rc.sh
export _TCL_ENV_IN=$W/env.tcl SCRIPTS_DIR=$LL/scripts STEP_DIR=$W _SDC_IN=$LL/scripts/base.sdc
export _PNR_EXCLUDED_CELLS="\$(cat $W/excluded.txt)" WV_OUT=$W/est WV_EST=$EST
[ -f $W/nets.txt ] && export WV_NETS=$W/nets.txt
. $W/opt.env
openroad -exit -no_splash '${WV_TCL:-or_estimate.tcl}' > $W/or_estimate.log 2>&1
echo "openroad rc=\$?"
cat $W/est.all_corners.counts 2>/dev/null
EOF
export PATH="/Applications/Docker.app/Contents/Resources/bin:$PATH"
while [ "$(docker ps --format '{{.Names}}' | grep -c '^wvv_')" -ge 1 ]; do sleep 10; done
# the PNR_EXCLUDED_CELL_FILE of the run lives in the run's mirror src/: mount the mirror read-only
MIR="$(cd "$RUN/../.." && pwd)"
docker run --rm --name "wvv_ore_$$" -v "$PDKV:$PDKV:ro" -v "$MIR:$MIR:ro" -v "$W:$W" $IMG bash -lc "bash $W/go.sh" | tee "$W/SUMMARY"
cp "$W"/est.* "$W/or_estimate.log" "$W/SUMMARY" "$W/env.tcl" "$OUT/" 2>/dev/null
echo "odb: $ODB $(shasum -a 256 "$ODB" | cut -d' ' -f1)" > "$OUT/INPUTS"
rm -rf "$W"
