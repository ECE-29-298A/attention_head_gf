#!/bin/bash
# run_ci_steps.sh <repo> <commit> <work dir under $HOME, space-free, must not exist> <evidence dir>
# Rehearsal of .github/workflows/test.yaml of <commit>: every `run:` step of the job after the two install
# steps, taken from the commit's own workflow file (not retyped), run in order on a `git archive` export of the
# commit, in the Ubuntu 24.04 image of pd_flow/postsignoff/ci_test/Dockerfile (cidiv-ci:2404: iverilog and
# verilator from apt, Python 3.11, test/requirements.txt). Unlike GitHub, a failing step does not stop the
# later ones. Differences from the GitHub runner: the host is arm64, and Python 3.11 is a standalone build.
# Prints one line per step and 'CI_TEST_STEPS: PASS (<n> steps)' or 'CI_TEST_STEPS: FAIL (...)'. Exit 0/1/2.
set -uo pipefail
REPO="${1:?}"; REV="${2:?}"; W="${3:?}"; EV="${4:?}"; IMAGE=cidiv-ci:2404
case "$W" in *[[:space:]]*) echo "the work dir must be space-free" >&2; exit 2;; esac
[ -e "$W" ] && { echo "the work dir exists: $W" >&2; exit 2; }
export PATH="/Applications/Docker.app/Contents/Resources/bin:$PATH"
SHA=$(git -C "$REPO" rev-parse --verify "$REV^{commit}") || exit 2
mkdir -p "$W/tree" "$EV" && EV="$(cd "$EV" && pwd)" || exit 2
git -C "$REPO" archive "$SHA" | tar -x -C "$W/tree" || exit 2
/usr/local/bin/python3 -I - "$W/tree/.github/workflows/test.yaml" "$W/steps" <<'PY' || { echo "cannot read the workflow" >&2; exit 2; }
import sys, os, yaml
wf = yaml.safe_load(open(sys.argv[1])); out = sys.argv[2]; os.makedirs(out)
(job,) = wf["jobs"].values()
runs = [(s.get("name", "?"), s["run"]) for s in job["steps"] if "run" in s]
# the first two run steps install apt packages and requirements.txt; the image already holds both
assert "apt-get" in runs[0][1] and "pip install -r test/requirements.txt" in runs[1][1], runs[:2]
with open(os.path.join(out, "LIST"), "w") as lst:
    for i, (name, text) in enumerate(runs[2:], 1):
        open(os.path.join(out, f"step{i}.sh"), "w").write(text)
        lst.write(f"step{i}\t{name}\n")
PY
cat > "$W/tree/_drive.sh" <<'DRV'
set -u
{ . /etc/os-release; echo "os: $PRETTY_NAME ($(uname -m))"; echo "python: $(python --version 2>&1)"
  echo "iverilog: $(iverilog -V 2>&1 | head -1)"; echo "verilator: $(verilator --version)"
  pip list 2>/dev/null | grep -iE '^(cocotb|pytest|numpy) ' | tr -s ' ' | tr '\n' ';'; echo
  echo "requirements.txt equals the image's: $(cmp -s test/requirements.txt /tmp/requirements.txt && echo yes || echo NO)"; } > /steps/versions.txt 2>&1
while IFS="$(printf '\t')" read -r id name; do
  t0=$SECONDS; ( bash -e /steps/$id.sh ) > /steps/$id.log 2>&1; rc=$?
  printf '%s rc=%s %ss :: %s\n' "$id" "$rc" "$((SECONDS - t0))" "$name" >> /steps/RESULT
done < /steps/LIST
DRV
docker run --rm -v "$W/tree":/work -v "$W/steps":/steps -w /work $IMAGE bash _drive.sh > "$W/console.log" 2>&1; drc=$?
n=$(grep -c . "$W/steps/LIST"); ran=$(grep -c . "$W/steps/RESULT" 2>/dev/null || echo 0); ok=$(grep -c ' rc=0 ' "$W/steps/RESULT" 2>/dev/null || echo 0)
{ echo "commit $SHA; workflow .github/workflows/test.yaml of that commit; image $IMAGE $(docker images -q $IMAGE | head -1); container rc=$drc"
  cat "$W/steps/versions.txt" 2>/dev/null; cat "$W/steps/RESULT" 2>/dev/null; } > "$EV/SUMMARY"
for f in "$W"/steps/step*.sh "$W"/steps/step*.log; do cp "$f" "$EV/"; done
v="FAIL ($ok of $n steps rc=0, $ran ran, container rc=$drc)"
[ "$drc" = 0 ] && [ "$n" -ge 1 ] && [ "$ran" = "$n" ] && [ "$ok" = "$n" ] && grep -q "equals the image's: yes" "$W/steps/versions.txt" && v="PASS ($n steps)"
echo "CI_TEST_STEPS: $v" | tee -a "$EV/SUMMARY"
case "$v" in PASS*) exit 0;; *) exit 1;; esac
