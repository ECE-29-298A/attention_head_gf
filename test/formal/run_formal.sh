#!/bin/bash
# Per-module formal verification of the current src/ RTL.
#
# Runs each module's verif/run_all.sh with the src/ file as the candidate (--rtl) and
# writes its results under test/formal/build/<module>/ (results.json, logs/, formal/runs/).
# Each flow proves its module's properties and its equivalence with the golden in
# <module>/snapshot/ (the pre-optimisation RTL these proofs were written against).
#
# Usage: test/formal/run_formal.sh [module ...]     (default: all six)
#        JOBS=N  concurrent jobs per module (default 4, at most 8)
#        SRC=DIR candidate RTL directory (default: <repo>/src)
# Exit status: 0 only if every module's gating items pass.
#
# Origin: pd_flow/modules/<module>/verif and snapshot on branch physical-design; the lemma files
# in <module>/lemmas/ come from pd_flow/modules/<module>/opt/best/ (used by the final contract run,
# pd_flow/final_assembly/contracts/SUMMARY).
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
SRC="${SRC:-$REPO/src}"
JOBS="${JOBS:-4}"
BUILD="$HERE/build"
ALL="ripple_add max_reg exp_lut divider mac_unit attention_controller"
MODS="${*:-$ALL}"
mkdir -p "$BUILD"

candidate() { # module -> path of the candidate file for --rtl
    local m=$1 f
    case $m in
    exp_lut)    # current exp_lut inside the old-interface wrapper (verif/compat_wrapper.v)
        f="$BUILD/cand_exp_lut.v"
        { echo '/* verilator lint_off DECLFILENAME */'   # the core is renamed, so file name != module
          perl -pe 's/^(\s*module\s+)exp_lut\b/${1}exp_lut_core/' "$SRC/exp_lut.v"
          cat "$HERE/exp_lut/verif/compat_wrapper.v"; } > "$f" ;;
    mac_unit)   # mac_unit with the current ripple_add (the flow adds the snapshot copy otherwise)
        f="$BUILD/cand_mac_unit.v"; cat "$SRC/mac_unit.v" "$SRC/ripple_add.v" > "$f" ;;
    attention_controller)  # as in the final contract run: the controller with the golden
        # (snapshot) submodules, which the flow adds; only exp_lut is the current one, because
        # the controller instantiates its new ports. Each submodule has its own contract.
        f="$BUILD/cand_attention_controller.sv"
        cat "$SRC/attention_controller.sv" "$SRC/exp_lut.v" > "$f" ;;
    *)  f="$SRC/$m.v" ;;
    esac
    echo "$f"
}

rc=0; summary=""
for m in $MODS; do
    [ -x "$HERE/$m/verif/run_all.sh" ] || { echo "unknown module: $m" >&2; exit 2; }
    echo "==================== $m"
    extra=""
    [ "$m" = exp_lut ] && extra="--registered 0"   # REGISTERED = 1 no longer exists in src/
    # seq_eq lemmas for the optimised blocks (renamed/merged registers); proven, never assumed
    [ -f "$HERE/$m/lemmas/${m}_lemmas.sv" ] && extra="--lemmas $HERE/$m/lemmas/${m}_lemmas.sv"
    if "$HERE/$m/verif/run_all.sh" --rtl "$(candidate "$m")" --out "$BUILD/$m" --jobs "$JOBS" $extra; then
        summary="$summary\n  PASS  $m"
    else
        summary="$summary\n  FAIL  $m   (see test/formal/build/$m/results.json)"; rc=1
    fi
done
printf "\n== formal summary$summary\n"
[ $rc -eq 0 ] && echo "== FORMAL PASS" || echo "== FORMAL FAIL"
exit $rc
