#!/bin/bash
# Run the real Tiny Tapeout precheck (tt/precheck/precheck.py, every gf180mcuD check) on a finished harden,
# so a DRC or layout failure shows up here and not after the GDS is submitted.
#
# usage: pd_flow/scripts/tt_precheck.sh <run_dir> [out_dir]
#   run_dir  a LibreLane run dir, e.g. /Users/samuelzhang/ttharden/dp_xpk20/runs/wokwi
#            (uses final/gds/<top>.gds, final/lef/<top>.lef, final/pnl/<top>.pnl.v, as create_tt_submission does)
#   out_dir  optional: copy results.md, results.xml, the DRC reports and precheck.log here (evidence)
#   GDS=<file>  optional env: check this GDS instead of the run's final GDS (LEF/netlist still from run_dir)
# Exit status: 0 = precheck passed, 1 = precheck failed, 2 = usage/setup error.
#
# What it runs (the checks precheck.py selects for --tech gf180mcuD):
#   KLayout pin label overlapping drawing, KLayout zero area, KLayout Checks (top name, forbidden and
#   boundary layers), Pin check, Boundary check, Power pin check, Layer check, Cell name check,
#   KLayout GF180MCU DRC (gf180mcu.drc decks=all,-density,-antenna, variant gf180mcuD, deep, 1 thread),
#   Antenna check (decks=antenna), Analog pin check, Verilog syntax check.
# Tool and PDK versions follow tt-gds-action@ttgf26c (.github/workflows/gds.yaml):
#   PDK     open_pdks e8daeda73ca8f5814dbc0b11d1d05802251a3750 (read-only copy fetched by ciel into md_pdk_tt)
#   KLayout the LibreLane 3.0.14 image's 0.30.7 (the TT deck needs Ruby >= 3; the host app embeds Ruby 2.6).
#           TT pins 0.30.4 (tt/precheck/tool-versions.json); the pip module in the venv is 0.30.x.
#   Python  ~/ttsetup/precheck_venv, from tt/precheck/requirements.txt (gdstk, klayout, pyyaml, yowasp-yosys)
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
T=/Users/samuelzhang/ttharden
VENV=/Users/samuelzhang/ttsetup/precheck_venv
IMAGE=ghcr.io/librelane/librelane:3.0.14
PDKV=$T/md_pdk_tt/ciel/gf180mcu/versions/e8daeda73ca8f5814dbc0b11d1d05802251a3750
RUN="${1:?usage: tt_precheck.sh <run_dir> [out_dir]}"; OUT="${2:-}"
RUN=$(cd "$RUN" && pwd) || exit 2
[ -n "$OUT" ] && { mkdir -p "$OUT" && OUT=$(cd "$OUT" && pwd) || exit 2; }
TOP=$(grep -E '^\s*top_module:' "$ROOT/info.yaml" | sed -E 's/.*"(.*)".*/\1/')
SRC_GDS="${GDS:-$RUN/final/gds/$TOP.gds}"
for f in "$SRC_GDS" "$RUN/final/lef/$TOP.lef" "$RUN/final/pnl/$TOP.pnl.v" "$PDKV/gf180mcuD/libs.tech/klayout/tech/drc/gf180mcu.drc" "$VENV/bin/python"; do
    [ -e "$f" ] || { echo "missing: $f" >&2; exit 2; }
done

# Work dir: space-free and under $HOME, because the KLayout container mounts $HOME at the same path.
TAG=$(echo "$RUN" | sed -E "s#^$T/##; s#[^A-Za-z0-9_.-]+#_#g")
[ -n "${GDS:-}" ] && TAG="${TAG}__$(basename "$GDS" .gds)"
W=$T/precheck/$TAG; rm -rf "$W"; mkdir -p "$W/tt_submission" "$W/shim" "$W/shim_in"
rsync -a --exclude .git --exclude precheck/reports "$ROOT/tt/" "$W/tt/"
mkdir -p "$W/tt/precheck/reports"
cp "$ROOT/info.yaml" "$W/"
cp "$SRC_GDS" "$W/tt_submission/$TOP.gds"
cp "$RUN/final/lef/$TOP.lef" "$W/tt_submission/$TOP.lef"
cp "$RUN/final/pnl/$TOP.pnl.v" "$W/tt_submission/$TOP.v"

# shim/klayout (host side): every KLayout run of the precheck goes to the image's KLayout, same paths, same cwd.
# shim_in/pmap (container side): the TT deck's logger calls `pmap <pid>`, which the image does not have.
cat > "$W/shim_in/pmap" <<'EOF'
#!/bin/sh
rss=$(ps -o rss= -p "$1" 2>/dev/null | tr -d ' ')
printf ' total    %12sK\n' "${rss:-0}"
EOF
export PATH="/Applications/Docker.app/Contents/Resources/bin:$PATH"
docker info >/dev/null 2>&1 || { echo "docker is not running" >&2; exit 2; }
IMG_PATH=$(docker run --rm $IMAGE printenv PATH) || { echo "cannot run $IMAGE" >&2; exit 2; }
cat > "$W/shim/klayout" <<EOF
#!/bin/bash
# at most 2 containers of the LibreLane image at once, machine-wide (this one counts)
while [ "\$(docker ps --format '{{.Image}}' | grep -c librelane)" -ge 2 ]; do sleep 15; done
exec docker run --rm -v "$HOME:$HOME" -w "\$PWD" -e PATH="$W/shim_in:$IMG_PATH" $IMAGE klayout "\$@"
EOF
chmod +x "$W/shim_in/pmap" "$W/shim/klayout"
export PATH="$W/shim:$VENV/bin:$PATH"

export PDK_ROOT=$PDKV PDK=gf180mcuD
cd "$W/tt/precheck" || exit 2
echo "precheck: $SRC_GDS  (work dir $W)"
t0=$(date +%s)
python precheck.py --gds "$W/tt_submission/$TOP.gds" --tech gf180mcuD > "$W/precheck.log" 2>&1
rc=$?
echo "precheck rc=$rc in $(( $(date +%s) - t0 )) s"
cat reports/results.md 2>/dev/null | sed -n '/^| Check/,/^$/p'
for x in reports/drc_*.xml; do
    [ -e "$x" ] && echo "$(basename "$x"): $(python3 "$ROOT/pd_flow/chip_flow_area/min_drive/scripts/drc/lyrdb_summary.py" "$x" 2>&1 | head -1)"
done
if [ -n "$OUT" ]; then
    mkdir -p "$OUT"
    cp reports/results.md reports/results.xml reports/drc_*.xml "$W/precheck.log" "$OUT/" 2>/dev/null
    shasum -a 256 "$W/tt_submission/$TOP.gds" | sed "s#$W/##" > "$OUT/gds.sha256"
    echo "evidence: $OUT"
fi
[ $rc -eq 0 ] && exit 0 || exit 1
