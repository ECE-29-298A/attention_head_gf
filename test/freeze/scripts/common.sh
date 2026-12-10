# Shared helpers for the behavioural-freeze suite (sourced, not executed).
# Tool overrides: YOSYS, YOSYS_ABC, IVERILOG, VVP, PYTHON (runs sby/eqy), SBY, EQY,
# FREEZE_SMT_SOLVER (smtbmc solver, default: yices if present else z3).
FREEZE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO_DIR="$(cd "$FREEZE_DIR/../.." && pwd)"
GOLDEN_DIR="$FREEZE_DIR/golden"
YOSYS="${YOSYS:-yosys}"
YOSYS_ABC="${YOSYS_ABC:-yosys-abc}"
IVERILOG="${IVERILOG:-iverilog}"
VVP="${VVP:-vvp}"
if [ -z "${PYTHON:-}" ]; then
  if [ -x /usr/local/bin/python3 ] && [ "$(uname)" = Darwin ]; then PYTHON=/usr/local/bin/python3; else PYTHON=python3; fi
fi
_find_tool() { # name -> command (respects $HOME/.local/bin installs)
  if command -v "$1" >/dev/null 2>&1; then command -v "$1"; elif [ -x "$HOME/.local/bin/$1" ]; then echo "$HOME/.local/bin/$1"; else echo "$1"; fi
}
SBY="${SBY:-$(_find_tool sby)}"
EQY="${EQY:-$(_find_tool eqy)}"
if [ -z "${FREEZE_SMT_SOLVER:-}" ]; then
  if command -v yices-smt2 >/dev/null 2>&1; then FREEZE_SMT_SOLVER=yices
  elif command -v bitwuzla >/dev/null 2>&1; then FREEZE_SMT_SOLVER=bitwuzla
  else FREEZE_SMT_SOLVER=z3; fi
fi
# sby/eqy may be python scripts (pip/local installs: run with $PYTHON) or the
# shell wrappers shipped in oss-cad-suite (run directly).
_is_py() { head -n 1 "$1" 2>/dev/null | grep -q python; }
run_sby() { if _is_py "$SBY"; then "$PYTHON" "$SBY" "$@"; else "$SBY" "$@"; fi; }
run_eqy() { if _is_py "$EQY"; then "$PYTHON" "$EQY" "$@"; else "$EQY" "$@"; fi; }

# Candidate source directory and file list. FREEZE_SRC overrides the directory
# (default: <repo>/src). FREEZE_INFO overrides the info.yaml used for the list
# (default: <FREEZE_SRC>/../info.yaml, falling back to <repo>/info.yaml).
FREEZE_SRC="${FREEZE_SRC:-$REPO_DIR/src}"
[ -d "$FREEZE_SRC" ] || { echo "freeze: candidate source directory not found: $FREEZE_SRC" >&2; exit 2; }
FREEZE_SRC="$(cd "$FREEZE_SRC" && pwd)"
if [ -z "${FREEZE_INFO:-}" ]; then
  if [ -f "$FREEZE_SRC/../info.yaml" ]; then FREEZE_INFO="$FREEZE_SRC/../info.yaml"; else FREEZE_INFO="$REPO_DIR/info.yaml"; fi
fi
FREEZE_BUILD="${FREEZE_BUILD:-$FREEZE_DIR/build}"

# info.yaml -> source file list (one absolute path per line) and top module.
# The list ends at the first line that is not an item, a blank line or a comment
# (blank/comment lines inside the list are skipped, as in YAML).
yaml_sources() { # info.yaml srcdir
  awk '/^  source_files:/{f=1;next} f&&/^[ \t]*(#.*)?$/{next} f&&/^    - /{sub(/^    - /,""); sub(/[ \t]*#.*/,""); gsub(/["'"'"']/,""); print; next} f{f=0}' "$1" |
    while IFS= read -r p; do [ -n "$p" ] && printf '%s/%s\n' "$2" "$p"; done
}
yaml_top() { awk '/^  top_module:/{sub(/^  top_module:[ \t]*/,""); sub(/[ \t]*#.*/,""); gsub(/["'"'"']/,""); print; exit}' "$1"; }

sha256() { if command -v sha256sum >/dev/null 2>&1; then sha256sum "$@"; else shasum -a 256 "$@"; fi; }
verify_manifest() {
  (cd "$GOLDEN_DIR" && sha256 -c MANIFEST.sha256 >/dev/null) || { (cd "$GOLDEN_DIR" && sha256 -c MANIFEST.sha256 | grep -v ': OK$'); return 1; }
  # no extra/untracked files may sneak into golden/
  local listed actual
  listed=$(awk '{print $2}' "$GOLDEN_DIR/MANIFEST.sha256" | sed 's|^\./||' | sort)
  actual=$(cd "$GOLDEN_DIR" && find . -type f ! -name MANIFEST.sha256 ! -name .DS_Store | sed 's|^\./||' | sort)
  [ "$listed" = "$actual" ] || { echo "golden/ file set differs from MANIFEST.sha256"; return 1; }
}

# Golden anchor: golden/ must equal `git show ca67175f:<path>` whenever that
# commit is reachable (FREEZE_REQUIRE_GIT_ANCHOR=1, as in CI, makes it mandatory).
# The manifest alone can be edited together with the golden files.
GOLDEN_COMMIT=ca67175f
verify_git_anchor() {
  if ! git -C "$REPO_DIR" cat-file -e "$GOLDEN_COMMIT^{commit}" 2>/dev/null; then
    if [ "${FREEZE_REQUIRE_GIT_ANCHOR:-0}" = 1 ]; then
      echo "git commit $GOLDEN_COMMIT not available (shallow clone? run 'git fetch --unshallow', or check out with fetch-depth: 0)"; return 1; fi
    echo "(git commit $GOLDEN_COMMIT not available: golden checked against the manifest only)"; return 0
  fi
  local f g bad=0
  while IFS= read -r f; do
    case "$f" in info.yaml) g=info.yaml ;; src/*) g="$f" ;; *) echo "unexpected golden file $f"; bad=1; continue ;; esac
    git -C "$REPO_DIR" show "$GOLDEN_COMMIT:$g" 2>/dev/null | cmp -s - "$GOLDEN_DIR/$f" || { echo "golden/$f differs from git $GOLDEN_COMMIT:$g"; bad=1; }
  done < <(awk '{print $2}' "$GOLDEN_DIR/MANIFEST.sha256" | sed 's|^\./||')
  return $bad
}

# with_timeout SECONDS cmd...  (portable: perl alarm; exit 142 on timeout)
with_timeout() { local t=$1; shift; perl -e 'alarm shift; exec @ARGV or die "exec: $!"' "$t" "$@"; }
