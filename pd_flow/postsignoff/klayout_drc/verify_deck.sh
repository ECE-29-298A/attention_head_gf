#!/bin/bash
# Is the vendored TT DRC deck (src/klayout_drc/deck, klayout_drc.patch) still the deck TT's precheck runs?
#
# usage: verify_deck.sh [--online] [<tree> [<e8daeda ciel version dir>]]
#   <tree>     a checkout with klayout_drc.patch applied (default: this repo)
#   offline    1. every file in deck/ matches deck.sha256, and deck/ has no file the manifest does not list
#                 (tt_precheck_drc.rb checks the same before every flow run)
#              2. deck/ is byte-identical to gf180mcuD/libs.tech/klayout/tech/drc of the local open_pdks e8daeda
#                 install, apart from README.md and testing/, which are not vendored (skipped if not installed)
#   --online   3. (GitHub GETs) the precheck action this repo's gds.yaml uses still pins open_pdks e8daeda for
#                 gf180mcuD, and the precheck.py of the tt-support-tools ref it checks out still runs the deck
#                 with the switches tt_precheck_drc.rb uses
# exit 0 = all checks passed; 1 = a mismatch: re-vendor the deck of the new PDK_VERSION (copy the drc/ files
# above, regenerate deck.sha256 with `shasum -a 256`) and update tt_precheck_drc.rb if the switches changed.
set -uo pipefail
ONLINE=0; [ "${1:-}" = "--online" ] && { ONLINE=1; shift; }
HERE=$(cd "$(dirname "$0")/../../.." && pwd)
TREE=${1:-$HERE}
PIN=e8daeda73ca8f5814dbc0b11d1d05802251a3750
REF_DIR=${2:-$HOME/ttharden/md_pdk_tt/ciel/gf180mcu/versions/$PIN}/gf180mcuD/libs.tech/klayout/tech/drc
K="$TREE/src/klayout_drc"
fail=0
ok() { echo "PASS  $*"; }
bad() { echo "FAIL  $*"; fail=1; }

[ -f "$K/deck.sha256" ] || { echo "no $K/deck.sha256 (is klayout_drc.patch applied?)"; exit 1; }
n=$(grep -c . "$K/deck.sha256")
if (cd "$K/deck" && shasum -a 256 -c --quiet ../deck.sha256); then ok "deck/: $n files match deck.sha256"; else bad "deck/ differs from deck.sha256"; fi
extra=$(cd "$K/deck" && comm -13 <(awk '{print $2}' ../deck.sha256 | LC_ALL=C sort) <(find . -type f | sed 's#^\./##' | LC_ALL=C sort))
[ -z "$extra" ] && ok "deck/: no files outside deck.sha256" || bad "deck/ files not in deck.sha256: $extra"
grep -q "$PIN" "$K/tt_precheck_drc.rb" && ok "tt_precheck_drc.rb names open_pdks $PIN" || bad "tt_precheck_drc.rb does not name $PIN"

if [ -d "$REF_DIR" ]; then
  if diff -r -q -x README.md -x testing "$K/deck" "$REF_DIR"; then ok "deck/ == $REF_DIR (minus README.md, testing/)"
  else bad "deck/ differs from $REF_DIR"; fi
else
  echo "SKIP  no local e8daeda install at $REF_DIR"
fi

if [ $ONLINE = 1 ]; then
  ref=$(sed -n 's#.*uses: *TinyTapeout/tt-gds-action/precheck@\([^ ]*\).*#\1#p' "$TREE/.github/workflows/gds.yaml" | head -1)
  act=$(gh api "repos/TinyTapeout/tt-gds-action/contents/precheck/action.yml?ref=$ref" --jq .content | base64 -d)
  ver=$(printf '%s\n' "$act" | grep -A1 '"gf180mcuD"' | sed -n 's/.*PDK_VERSION="\([0-9a-f]*\)".*/\1/p' | head -1)
  [ "$ver" = "$PIN" ] && ok "tt-gds-action/precheck@$ref pins gf180mcuD open_pdks $ver" \
    || bad "tt-gds-action/precheck@$ref pins gf180mcuD open_pdks '${ver}', the deck is $PIN"
  tref=$(printf '%s\n' "$act" | awk '/tools-ref:/{f=1} f && /default:/{gsub(/[^A-Za-z0-9._\/-]/,"",$2); print $2; exit}')
  sha=$(gh api "repos/TinyTapeout/tt-support-tools/commits/$tref" --jq .sha)
  py=$(gh api "repos/TinyTapeout/tt-support-tools/contents/precheck/precheck.py?ref=$sha" --jq .content | base64 -d)
  missing=""
  for s in 'libs.tech/klayout/tech/drc/gf180mcu.drc' '"variant": "gf180mcuD"' '"run_mode": "deep"' '"threads": "1"' \
           '"decks": decks' 'gds, top_module, "antenna", "antenna"' '"gf180mcuD", "all,-density,-antenna"'; do
    printf '%s\n' "$py" | grep -qF -- "$s" || missing="$missing [$s]"
  done
  [ -z "$missing" ] && ok "tt-support-tools $tref ($sha): precheck.py runs gf180mcu.drc with the same switches" \
    || bad "tt-support-tools $tref ($sha): precheck.py no longer has$missing"
fi
[ $fail = 0 ] && echo "verify_deck: OK" || echo "verify_deck: MISMATCH"
exit $fail
