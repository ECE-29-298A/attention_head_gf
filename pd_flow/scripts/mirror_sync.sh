#!/bin/bash
# Prepare a space-free harden mirror whose git HEAD is the commit it is built from.
#
# usage: mirror_sync.sh [--commit REV] [--allow-dirty] [--allow-protected] [--repo DIR] MIRROR_DIR
#
#   REV           commit of the repo to build (default HEAD).
#   MIRROR_DIR    absolute, space-free directory (tt/tt_tool.py does not quote paths).
#   --allow-dirty proceed although src/ or info.yaml differ from HEAD in the repo working tree
#                 (only with REV = HEAD): the working-tree versions are overlaid on the checkout and
#                 MIRROR_DIR/NOT_A_CLEAN_COMMIT.txt says so. commit_id.json then names the base commit only.
#   --allow-protected  allow MIRROR_DIR to be a protected evidence mirror (the shipped run
#                 ~/ttharden/attention_head_gf, baseline_h0, fa_ref, md_drc, wc_*). This deletes its old files.
#   --repo DIR    source repo (default: the repo containing this script).
#
# Result: `git -C MIRROR_DIR rev-parse HEAD` prints REV's full hash; the tracked files equal REV exactly
# (verified with git status); origin is set to the repo's origin URL so commit_id.json's "repo" field is
# unchanged; the repo's untracked tt/ tools directory is copied (with its .git, which tt_tool.py reads);
# untracked and ignored leftovers are removed except runs/ (the harden replaces runs/wokwi itself).
# A record of the sync is written to MIRROR_DIR/MIRROR_SYNC.txt (untracked).
#
# The repo is only read: rev-parse, diff/ls-files with --no-optional-locks, and git fetch run *in the
# mirror* with the repo as the source (upload-pack is read-only). No worktree, ref, or config is added
# to the repo. Then harden as TT CI does (src/user_config.json is generated, not copied):
#   cd MIRROR_DIR && python tt/tt_tool.py --create-user-config --pdk gf180mcuD \
#                 && python tt/tt_tool.py --pdk gf180mcuD --harden
set -euo pipefail

die() { echo "mirror_sync: ERROR: $*" >&2; exit 2; }

REV=HEAD; ALLOW_DIRTY=0; ALLOW_PROTECTED=0; MIRROR=""
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
while [ $# -gt 0 ]; do
  case "$1" in
    --commit) [ $# -ge 2 ] || die "--commit needs a value"; REV="$2"; shift 2 ;;
    --allow-dirty) ALLOW_DIRTY=1; shift ;;
    --allow-protected) ALLOW_PROTECTED=1; shift ;;
    --repo) [ $# -ge 2 ] || die "--repo needs a value"; REPO="$2"; shift 2 ;;
    -h|--help) sed -n '2,27p' "${BASH_SOURCE[0]}"; exit 0 ;;
    -*) die "unknown option $1" ;;
    *) [ -z "$MIRROR" ] || die "more than one MIRROR_DIR given"; MIRROR="$1"; shift ;;
  esac
done
[ -n "$MIRROR" ] || die "usage: mirror_sync.sh [--commit REV] [--allow-dirty] [--allow-protected] [--repo DIR] MIRROR_DIR"

G() { git --no-optional-locks -C "$REPO" "$@"; }   # read-only git in the source repo
REPO="$(G rev-parse --show-toplevel)" || die "$REPO is not a git repo"

# ---- target checks ------------------------------------------------------------------------------
case "$MIRROR" in /*) ;; *) die "MIRROR_DIR must be absolute: $MIRROR" ;; esac
case "$MIRROR" in *[[:space:]]*) die "MIRROR_DIR must not contain whitespace (tt_tool.py does not quote paths): $MIRROR" ;; esac
MIRROR_REAL="$(python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "$MIRROR")"
REPO_REAL="$(python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "$REPO")"
case "$MIRROR_REAL/" in "$REPO_REAL"/*) die "MIRROR_DIR is inside the source repo: $MIRROR_REAL" ;; esac
case "$REPO_REAL/" in "$MIRROR_REAL"/*) die "MIRROR_DIR contains the source repo: $MIRROR_REAL" ;; esac
[ "$MIRROR_REAL" != "/" ] && [ "$MIRROR_REAL" != "$(python3 -c 'import os; print(os.path.realpath(os.path.expanduser("~")))')" ] \
  || die "refusing MIRROR_DIR=$MIRROR_REAL"

TTH="$(python3 -c 'import os; print(os.path.realpath(os.path.expanduser("~/ttharden")))')"
PROTECTED=0
case "$MIRROR_REAL" in
  "$TTH/attention_head_gf"|"$TTH/baseline_h0"|"$TTH/fa_ref"|"$TTH/md_drc"|"$TTH"/wc_*) PROTECTED=1 ;;
esac
# also protect any path inside one of them
for p in attention_head_gf baseline_h0 fa_ref md_drc; do
  case "$MIRROR_REAL/" in "$TTH/$p"/*) PROTECTED=1 ;; esac
done
case "$MIRROR_REAL" in "$TTH"/wc_*/*) PROTECTED=1 ;; esac
if [ "$PROTECTED" = 1 ] && [ "$ALLOW_PROTECTED" != 1 ]; then
  die "$MIRROR_REAL is protected signoff evidence (shipped run or reference mirror). Pass --allow-protected to overwrite it on purpose."
fi

# ---- source checks ------------------------------------------------------------------------------
SHA="$(G rev-parse --verify --quiet "$REV^{commit}")" || die "not a commit in $REPO: $REV"
HEAD_SHA="$(G rev-parse --verify HEAD^{commit})"
[ -d "$REPO/tt" ] || die "$REPO/tt (Tiny Tapeout tools, untracked) is missing"
git -C "$REPO/tt" rev-parse --verify --quiet HEAD >/dev/null || die "$REPO/tt is not a git checkout (tt_tool.py reads its version from git)"
[ -f "$REPO/tt/tt_tool.py" ] || die "$REPO/tt/tt_tool.py missing"

# Build inputs that differ from HEAD: staged or unstaged changes, deletions, and untracked files.
DIRTY="$( { G diff --name-only HEAD -- src info.yaml; G ls-files --others --exclude-standard -- src info.yaml; } | sort -u )"
if [ -n "$DIRTY" ]; then
  if [ "$ALLOW_DIRTY" != 1 ]; then
    echo "mirror_sync: the repo working tree has uncommitted changes to build inputs:" >&2
    sed 's/^/  /' <<< "$DIRTY" >&2
    die "commit them, or pass --allow-dirty to build the working tree (the mirror is then marked NOT_A_CLEAN_COMMIT)."
  fi
  [ "$SHA" = "$HEAD_SHA" ] || die "--allow-dirty overlays working-tree changes onto HEAD; it cannot be combined with --commit $REV ($SHA != HEAD)"
fi

# ---- mirror git ---------------------------------------------------------------------------------
mkdir -p "$MIRROR_REAL"
M() { git -C "$MIRROR_REAL" "$@"; }
if [ -e "$MIRROR_REAL/.git" ]; then
  [ "$(M rev-parse --show-toplevel 2>/dev/null)" = "$MIRROR_REAL" ] || die "$MIRROR_REAL/.git exists but is not the top of a git repo"
else
  [ -z "$(ls -A "$MIRROR_REAL")" ] || die "$MIRROR_REAL is not empty and not a git repo; give an empty or new directory"
  M init -q
fi
# Fetch the commit into the mirror (reads the repo, writes only the mirror).
if ! M cat-file -e "$SHA^{commit}" 2>/dev/null; then
  M fetch -q --no-tags "$REPO_REAL" "$SHA" 2>/dev/null \
    || M fetch -q --no-tags "$REPO_REAL" "+refs/heads/*:refs/mirror-sync/heads/*"
  M cat-file -e "$SHA^{commit}" 2>/dev/null || die "could not fetch $SHA into the mirror"
fi
M -c advice.detachedHead=false checkout -q -f --detach "$SHA"
M reset -q --hard "$SHA"
# Remove untracked and ignored leftovers (old tt/, tt_submission/, generated configs, markers, logs),
# keep runs/ (tt_tool.py --harden deletes and rewrites runs/wokwi itself).
M clean -ffdxq -e /runs/
ORIGIN="$(G remote get-url origin 2>/dev/null || true)"
if [ -n "$ORIGIN" ]; then
  if M remote get-url origin >/dev/null 2>&1; then M remote set-url origin "$ORIGIN"; else M remote add origin "$ORIGIN"; fi
fi

# ---- tt/ tools ----------------------------------------------------------------------------------
rsync -a --delete --exclude __pycache__ "$REPO_REAL/tt/" "$MIRROR_REAL/tt/"
TT_VER="$(git -C "$MIRROR_REAL/tt" rev-parse HEAD)"

# ---- verify tracked files == commit ---------------------------------------------------------------
[ "$(M rev-parse HEAD)" = "$SHA" ] || die "mirror HEAD is not $SHA"
if [ -n "$(M status --porcelain --untracked-files=no)" ]; then
  M status --porcelain --untracked-files=no >&2; die "mirror tracked files differ from $SHA after checkout"
fi

# ---- optional dirty overlay ---------------------------------------------------------------------
NOW="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
if [ -n "$DIRTY" ]; then
  {
    echo "NOT A CLEAN COMMIT BUILD"
    echo "This mirror is commit $SHA PLUS uncommitted working-tree changes to build inputs,"
    echo "overlaid by pd_flow/scripts/mirror_sync.sh --allow-dirty at $NOW from $REPO_REAL."
    echo "runs/wokwi/final/commit_id.json will name $SHA, but the build does not match that commit."
    echo "Overlaid paths (sha256 of the working-tree file, or DELETED):"
  } > "$MIRROR_REAL/NOT_A_CLEAN_COMMIT.txt"
  while IFS= read -r f; do
    [ -n "$f" ] || continue
    if [ -e "$REPO_REAL/$f" ]; then
      mkdir -p "$MIRROR_REAL/$(dirname "$f")"
      cp -p "$REPO_REAL/$f" "$MIRROR_REAL/$f"
      echo "  $(shasum -a 256 "$REPO_REAL/$f" | cut -d' ' -f1)  $f" >> "$MIRROR_REAL/NOT_A_CLEAN_COMMIT.txt"
    else
      rm -f "$MIRROR_REAL/$f"
      echo "  DELETED  $f" >> "$MIRROR_REAL/NOT_A_CLEAN_COMMIT.txt"
    fi
  done <<< "$DIRTY"
  echo "mirror_sync: WARNING: dirty build; see $MIRROR_REAL/NOT_A_CLEAN_COMMIT.txt" >&2
fi

{
  echo "repo:        $REPO_REAL"
  echo "origin:      ${ORIGIN:-none}"
  echo "requested:   $REV"
  echo "commit:      $SHA"
  echo "clean:       $([ -n "$DIRTY" ] && echo 'NO (see NOT_A_CLEAN_COMMIT.txt)' || echo yes)"
  echo "tt_tools:    $TT_VER"
  echo "synced_at:   $NOW"
  echo "protected_override: $([ "$PROTECTED" = 1 ] && echo yes || echo no)"
} > "$MIRROR_REAL/MIRROR_SYNC.txt"

echo "mirror_sync: $MIRROR_REAL at $SHA ($([ -n "$DIRTY" ] && echo DIRTY || echo clean)); tt tools $TT_VER"
echo "next: cd $MIRROR_REAL && python tt/tt_tool.py --create-user-config --pdk gf180mcuD && python tt/tt_tool.py --pdk gf180mcuD --harden"
