#!/bin/bash
# A4/A5 of acceptance.txt: the real TT precheck on the harden, then the signoff gate with the slew band at 0 and the
# fanout band at 0 (today's value; "fanout violations must not grow"), bound to this layout by gds.sha256.
#   pd_flow/scripts/tt_precheck.sh <run> <out>/precheck      (run on a byte-identical COPY of the final GDS with a
#        unique name, so its work dir ~/ttharden/precheck/<tag> cannot collide with another agent's run of the same
#        run dir; the copy's sha256 is checked equal to final/gds before and after)
#   pd_flow/scripts/signoff_gate.py <run> --precheck <out>/precheck --slew-band 0 --fanout-band 0
# usage: gate_physical.sh <run_dir> <out_dir>
# Exit 0 = both passed; 1 = a check failed; 2 = setup error.
set -uo pipefail
ROOT="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf"
RUN="$(cd "${1:?run_dir}" && pwd)"; OUT="${2:?out_dir}"; mkdir -p "$OUT"; OUT="$(cd "$OUT" && pwd)"
TOP=tt_um_attention_head_gf
G="$RUN/final/gds/$TOP.gds"; [ -f "$G" ] || { echo "missing $G" >&2; exit 2; }
TAG="wv_vt3_$(echo "$RUN" | sed -E 's#^/Users/samuelzhang/ttharden/##; s#[^A-Za-z0-9]+#_#g')"
S=$(mktemp -d /Users/samuelzhang/ttharden/wv_vt3_gate.XXXXXX); cp "$G" "$S/$TAG.gds"
h0=$(shasum -a 256 "$G" | cut -d' ' -f1); h1=$(shasum -a 256 "$S/$TAG.gds" | cut -d' ' -f1)
[ "$h0" = "$h1" ] || { echo "GDS copy differs" >&2; exit 2; }
GDS="$S/$TAG.gds" bash "$ROOT/pd_flow/scripts/tt_precheck.sh" "$RUN" "$OUT/precheck" > "$OUT/tt_precheck.stdout" 2>&1; prc=$?
h2=$(shasum -a 256 "$S/$TAG.gds" | cut -d' ' -f1); [ "$h0" = "$h2" ] || { echo "GDS copy changed during the precheck" >&2; exit 2; }
echo "tt_precheck rc=$prc ($(tail -1 "$OUT/tt_precheck.stdout"))"
python3 "$ROOT/pd_flow/scripts/signoff_gate.py" "$RUN" --precheck "$OUT/precheck" --slew-band 0 --fanout-band 0 > "$OUT/signoff_gate.txt" 2>&1; grc=$?
cat "$OUT/signoff_gate.txt"
rm -rf "$S"
[ "$prc" = 0 ] && [ "$grc" = 0 ] && { echo "PASS"; exit 0; }
echo "FAIL (tt_precheck rc=$prc, signoff_gate rc=$grc)"; exit 1
