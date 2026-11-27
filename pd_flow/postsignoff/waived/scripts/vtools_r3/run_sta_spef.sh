#!/bin/bash
# Independent signoff-style STA of a finished run, with the REFERENCE's SDC values (tools/ref_sdc_env.tcl) and the
# flow's default SDC (tools/ref_base.sdc, sha256-checked against the image's base.sdc), at the given corners
# (default: all 9). One LibreLane container (waits while any other wvv container runs). Inputs read-only.
#
# usage: run_sta_spef.sh <run_dir> <out_dir> [corner ...]
#   env WV_ECO=<file>   optional what-if: "instance lib_cell" lines applied with replace_cell before analysis
#   env WV_NETS=<file>  optional: nets to report with report_net
#   env WV_PROBE_LIMITS="2.4 2.7"  optional distribution dumps (pins above each lower limit)
#   env WV_NO_SPEF=1    optional: no parasitics (pin caps only)
# Output: <out_dir>/<corner>.{counts,violators.rpt,timing.rpt,...}, <out_dir>/SUMMARY (one line per corner)
set -uo pipefail
TOOLS="$(cd "$(dirname "$0")" && pwd)"
RUN="$(cd "${1:?run_dir}" && pwd)"; OUT="${2:?out_dir}"; shift 2
CORNERS="${*:-nom_tt_025C_3v30 nom_ss_125C_3v00 nom_ff_n40C_3v60 min_tt_025C_3v30 min_ss_125C_3v00 min_ff_n40C_3v60 max_tt_025C_3v30 max_ss_125C_3v00 max_ff_n40C_3v60}"
IMG=ghcr.io/librelane/librelane:3.0.14
PDKV=/Users/samuelzhang/ttsetup/pdk/ciel/gf180mcu/versions/54435919abffb937387ec956209f9cf5fd2dfbee
LIBD=$PDKV/gf180mcuD/libs.ref/gf180mcu_fd_sc_mcu7t5v0/lib
IMG_SDC=/nix/store/f8bhalkl3s4vjwd7g271xz92bra8yrm5-python3-3.13.9-env/lib/python3.13/site-packages/librelane/scripts/base.sdc
case "$RUN" in *[[:space:]]*) echo "run_dir must be space-free: $RUN" >&2; exit 2;; esac
mkdir -p "$OUT"; OUT="$(cd "$OUT" && pwd)"
# space-free private work dir (the repo path has a space; docker mounts need space-free paths)
W=$(mktemp -d /Users/samuelzhang/ttharden/wv_vt3_sta.XXXXXX)
cp "$TOOLS/sta_spef.tcl" "$TOOLS/ref_sdc_env.tcl" "$TOOLS/ref_base.sdc" "$W/"
[ -n "${WV_ECO:-}" ] && cp "$WV_ECO" "$W/eco.txt"
[ -n "${WV_NETS:-}" ] && cp "$WV_NETS" "$W/nets.txt"
TOP=tt_um_attention_head_gf
NL="$RUN/final/nl/$TOP.nl.v"
[ -f "$NL" ] || { echo "missing $NL" >&2; exit 2; }
{ [ -n "${WV_ECO:-}" ] && echo "export WV_ECO=$W/eco.txt"
  [ -n "${WV_NETS:-}" ] && echo "export WV_NETS=$W/nets.txt"
  [ -n "${WV_PROBE_LIMITS:-}" ] && printf 'export WV_PROBE_LIMITS=%q\n' "$WV_PROBE_LIMITS"
  [ -n "${WV_CAP_PROBE:-}" ] && printf 'export WV_CAP_PROBE=%q\n' "$WV_CAP_PROBE"
  true; } > "$W/opt.env"
cat > "$W/go.sh" <<EOF
set -u
cd $W
want=\$(sha256sum ref_base.sdc | cut -d' ' -f1); have=\$(sha256sum $IMG_SDC | cut -d' ' -f1)
[ "\$want" = "\$have" ] || { echo "base.sdc in the image differs from the frozen copy" > SDC_MISMATCH; exit 3; }
for c in $CORNERS; do
  case \$c in *_tt_*) lib=$LIBD/gf180mcu_fd_sc_mcu7t5v0__tt_025C_3v30.lib;;
              *_ss_*) lib=$LIBD/gf180mcu_fd_sc_mcu7t5v0__ss_125C_3v00.lib;;
              *_ff_*) lib=$LIBD/gf180mcu_fd_sc_mcu7t5v0__ff_n40C_3v60.lib;; esac
  rc=\${c%%_*}
  spef=$RUN/final/spef/\$rc/$TOP.\$rc.spef
  [ -n "${WV_NO_SPEF:-}" ] && spef=""
  export WV_CORNER=\$c WV_LIB=\$lib WV_NL=$NL WV_SPEF="\$spef" WV_ENV=$W/ref_sdc_env.tcl WV_SDC=$W/ref_base.sdc WV_OUT=$W/\$c
  . $W/opt.env
  sta -no_splash -exit sta_spef.tcl > $W/\$c.log 2>&1
  echo "\$c rc=\$? \$(tr '\n' ' ' < $W/\$c.counts 2>/dev/null)"
done
EOF
export PATH="/Applications/Docker.app/Contents/Resources/bin:$PATH"
while [ "$(docker ps --format '{{.Names}}' | grep -c '^wv_vt3_')" -ge 1 ]; do sleep 10; done
docker run --rm --name "wv_vt3_sta_$$" -v "$PDKV:$PDKV:ro" -v "$RUN:$RUN:ro" -v "$W:$W" $IMG bash -lc "bash $W/go.sh" | tee "$W/SUMMARY"
drc=${PIPESTATUS[0]}
cp "$W"/*.counts "$W"/*.count "$W"/*.rpt "$W"/*.log "$W/SUMMARY" "$OUT/" 2>/dev/null
[ -f "$W/SDC_MISMATCH" ] && cp "$W/SDC_MISMATCH" "$OUT/"
{ echo "run: $RUN"; echo "netlist sha256: $(shasum -a 256 "$NL" | cut -d' ' -f1)"; for c in $CORNERS; do r=${c%%_*}; s="$RUN/final/spef/$r/$TOP.$r.spef"; [ -f "$s" ] && echo "spef $c: $(shasum -a 256 "$s" | cut -d' ' -f1)"; done; echo "eco: ${WV_ECO:-none}"; } > "$OUT/INPUTS"
rm -rf "$W"
exit $drc
