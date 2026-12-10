# Shared settings for the post-layout spot checks; sourced by every run_*.sh.
#   CHIP_RUN         the harden's run directory (the folder with final/). Default: the accepted final harden.
#   PDK              the gf180mcuD folder. Default: PDK_ROOT from the run's resolved.json, + /gf180mcuD.
#   LIBRELANE_IMAGE  the image that provides OpenSTA and OpenROAD. Default: the one the signoff used.
#   SPOT_BUILD       where results go. Default: test/post_layout_spot_checks/build (ignored by git).
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
RUN="${CHIP_RUN:-$HOME/ttharden/orch_7026faf_arm64/runs/wokwi}"
TOP=tt_um_attention_head_gf
[ -f "$RUN/final/nl/$TOP.nl.v" ] || { echo "no harden at $RUN (set CHIP_RUN)" >&2; exit 2; }
PDK="${PDK:-$(python3 -I -c "import json,sys; print(json.load(open(sys.argv[1]))['PDK_ROOT'])" "$RUN/resolved.json")/gf180mcuD}"
SCL="$PDK/libs.ref/gf180mcu_fd_sc_mcu7t5v0"
[ -d "$SCL/lib" ] || { echo "no GF180 standard cells at $SCL (set PDK)" >&2; exit 2; }
IMAGE="${LIBRELANE_IMAGE:-ghcr.io/librelane/librelane:3.0.14}"
OUT="${SPOT_BUILD:-$HERE/build}"
mkdir -p "$OUT"
# run a command in the LibreLane image with the run, the PDK, the scripts and the output mounted at their host paths
in_image() {
  docker info > /dev/null 2>&1 || { echo "docker is not running" >&2; return 2; }
  docker run --rm -v "$RUN:$RUN:ro" -v "$PDK:$PDK:ro" -v "$HERE:$HERE:ro" -v "$OUT:$OUT" "$IMAGE" bash -lc "$*"
}
