#!/bin/bash
# cip_harden.sh <mirror_dir> <image>
# Harden a space-free project mirror exactly the way tt-gds-action does
# (tt_tool.py --create-user-config, then tt_tool.py --harden), with LibreLane's
# container image replaced through LIBRELANE_IMAGE_OVERRIDE (librelane/__main__.py).
# Waits while 2 LibreLane containers are already running (machine-wide limit).
set -uo pipefail
M="${1:?mirror}"; IMG="${2:?image}"
source /Users/samuelzhang/ttsetup/env.sh
cd "$M" || exit 2
export LIBRELANE_IMAGE_OVERRIDE="$IMG"
# optional: CIP_ENGINE=<docker shim> (e.g. shim_ci4/docker: --platform linux/amd64, 4 threads)
[ -n "${CIP_ENGINE:-}" ] && export LIBRELANE_CONTAINER_ENGINE="$CIP_ENGINE"
while [ "$(docker ps --format '{{.Image}}' | grep -c librelane)" -ge 2 ]; do sleep 20; done
echo "image=$IMG arch=$(docker image inspect "$IMG" --format '{{.Os}}/{{.Architecture}}') engine=${CIP_ENGINE:-docker}" > harden.image
date > harden.start
./tt/tt_tool.py --create-user-config --pdk gf180mcuD > harden.userconfig.log 2>&1
./tt/tt_tool.py --pdk gf180mcuD --harden > harden.log 2>&1
rc=$?
date > harden.end
echo "rc=$rc" >> harden.end
exit $rc
