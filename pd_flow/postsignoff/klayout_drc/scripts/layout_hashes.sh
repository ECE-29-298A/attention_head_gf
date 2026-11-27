#!/bin/bash
# Layout-unchanged check: final views of each patched harden against the shipped run (read only).
# usage: layout_hashes.sh <run_dir>...      (needs gds_cmp.py next to this script)
A=/Users/samuelzhang/ttharden/attention_head_gf/runs/wokwi
D=tt_um_attention_head_gf
echo "shipped run: $A"
for B in "$@"; do
  echo "== $B"
  for f in nl/$D.nl.v pnl/$D.pnl.v def/$D.def odb/$D.odb; do
    a=$(shasum -a 256 "$A/final/$f" | cut -d' ' -f1); b=$(shasum -a 256 "$B/final/$f" | cut -d' ' -f1)
    echo "  $f  shipped $a  patched $b  $([ "$a" = "$b" ] && echo IDENTICAL || echo DIFFERENT)"
  done
  for f in gds/$D.gds mag_gds/$D.magic.gds klayout_gds/$D.klayout.gds; do
    echo "  $f  sha256 shipped $(shasum -a 256 "$A/final/$f" | cut -c1-16)  patched $(shasum -a 256 "$B/final/$f" | cut -c1-16)"
    echo "    $(python3 "$(dirname "$0")/gds_cmp.py" "$A/final/$f" "$B/final/$f")"
  done
  s=$(ls -d "$B"/*-klayout-drc); echo "  KLayout.DRC input GDS $(shasum -a 256 "$(sed -n 's/.* -rd input=\([^ ]*\) .*/\1/p' "$s/COMMANDS" | head -1)" | cut -c1-16) = final GDS $(shasum -a 256 "$B/final/gds/$D.gds" | cut -c1-16)"
  python3 - "$A/final/metrics.json" "$B/final/metrics.json" <<'PY'
import json, sys
a, b = (json.load(open(p)) for p in sys.argv[1:3])
diff = [k for k in a if k in b and a[k] != b[k]]
print(f"  metrics.json: {len(a)} shipped, {len(b)} patched; only in patched {sorted(set(b) - set(a))}; "
      f"only in shipped {sorted(set(a) - set(b))}; differing values {diff}; "
      f"klayout__drc_error__count = {b.get('klayout__drc_error__count')}")
PY
done
