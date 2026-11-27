#!/bin/bash
# CI-viability harden of klayout_drc.patch: a clean checkout of HEAD plus the patch, hardened the way the CI gds
# job hardens it (tt_tool --create-user-config, merged config, `python3 -m librelane --pdk-root <ciel root>
# --pdk gf180mcuD --run-tag wokwi --force-run-dir runs/wokwi src/config_merged.json` in the LibreLane image), but
# in a container that sees only the checkout and the flow PDK (ciel gf180mcu 54435919, read-only), no network,
# no home directory.
# usage: [M=<mirror>] [L=<log dir>] ci_viability.sh [image]      (default ghcr.io/librelane/librelane:3.0.14)
# Inside the container, memory.current of the container cgroup is sampled at 10 Hz into <mirror>/kdrc_memcur.log
# and memory.peak is printed at the end of harden.log.
set -euo pipefail
IMAGE=${1:-ghcr.io/librelane/librelane:3.0.14}
R="/Users/samuelzhang/Desktop/2B ECE/attention_head_gf"
M=${M:-/Users/samuelzhang/ttharden/kdrc_ci}
PATCH=/Users/samuelzhang/ttharden/kdrc_work/klayout_drc.patch
V=54435919abffb937387ec956209f9cf5fd2dfbee
PDKV=/Users/samuelzhang/ttsetup/pdk/ciel/gf180mcu/versions/$V
L=${L:-/Users/samuelzhang/ttharden/kdrc_work/logs/ci}
NAME=kdrc_ci_harden
source /Users/samuelzhang/ttsetup/env.sh
mkdir -p "$L"
{
  rm -rf "$M"
  git clone -q --shared -b physical-design "$R" "$M"   # committed tree only; submodule pdk/gf180mcu-pdk left out
  echo "checkout: $(git -C "$M" rev-parse HEAD) (submodules not initialised)"
  git -C "$M" apply "$PATCH"
  echo "patch: $(shasum -a 256 "$PATCH" | cut -d' ' -f1) applied; git status:"
  git -C "$M" status --short | sed 's/^/  /' | head -3; echo "  ... $(git -C "$M" status --short | wc -l | tr -d ' ') entries"
  rsync -a "$R/tt/" "$M/tt/"   # tt-support-tools (CI: tt-gds-action checks it out into tt/)
  echo "tt/: $(git -C "$M/tt" rev-parse HEAD)"
} > "$L/setup.log" 2>&1
cd "$M"
python tt/tt_tool.py --create-user-config --pdk gf180mcuD > "$L/create_user_config.log" 2>&1
python - <<'PY'   # Project.create_merged_config() (tt/project.py:491), the first thing tt_tool --harden does
import sys
sys.path.insert(0, 'tt')
from config_utils import override_config, read_config, write_config
write_config(override_config(read_config('src/config'), read_config('src/user_config')), 'src/config_merged')
PY
rm -rf runs/wokwi; mkdir -p runs/wokwi
/Users/samuelzhang/ttharden/kdrc_work/bin/wait_slot.sh
( sleep 3; docker inspect -f 'mounts={{json .Mounts}} network={{.HostConfig.NetworkMode}} image={{.Config.Image}} arch={{.Platform}}' $NAME > "$L/container.txt" 2>&1
  while docker ps -q -f name=$NAME | grep -q .; do
    echo "$(date +%s) $(docker stats --no-stream --format '{{.MemUsage}}' $NAME 2>/dev/null)"
    sleep 1
  done ) > "$L/mem.log" 2>/dev/null &
date '+%s %F %T start' > "$L/times"
set +e
docker run --rm --name $NAME --network none \
  -v "$M:$M" -w "$M" \
  -v "$PDKV:/pdkroot/ciel/gf180mcu/versions/$V:ro" \
  -e PDK_ROOT=/pdkroot \
  "$IMAGE" \
  sh -c '( while :; do echo "$(date +%s.%N) $(cat /sys/fs/cgroup/memory.current)"; sleep 0.1; done ) > kdrc_memcur.log &
    python3 -m librelane --pdk-root /pdkroot --pdk gf180mcuD --run-tag wokwi --force-run-dir runs/wokwi \
      --hide-progress-bar src/config_merged.json
    rc=$?; echo "cgroup memory.peak $(cat /sys/fs/cgroup/memory.peak)"; exit $rc' > "$L/harden.log" 2>&1
rc=$?
date '+%s %F %T end rc='$rc >> "$L/times"
wait
echo "harden rc=$rc"
exit $rc
