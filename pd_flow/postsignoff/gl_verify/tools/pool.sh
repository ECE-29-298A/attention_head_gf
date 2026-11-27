#!/bin/bash
# gl_verify: run a list of commands (one per line on stdin) with at most $1 in parallel.
N="${1:-8}"
while IFS= read -r cmd; do
  while [ "$(jobs -rp | wc -l)" -ge "$N" ]; do sleep 2; done
  bash -c "$cmd" &
done
wait
