#!/bin/bash
# Block until fewer than 2 LibreLane-image containers run machine-wide (shared limit across agents).
export PATH="/Applications/Docker.app/Contents/Resources/bin:$PATH"
while [ "$(docker ps --format '{{.Image}}' | grep -c librelane)" -ge 2 ]; do sleep 15; done
