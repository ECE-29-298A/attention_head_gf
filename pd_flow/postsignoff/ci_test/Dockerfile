# CI-like image for .github/workflows/test.yaml (runs-on: ubuntu-24.04).
# Build (from the repo root; the context is test/ so that requirements.txt is visible):
#         docker build -t cidiv-ci:2404 -f pd_flow/postsignoff/ci_test/Dockerfile test
# Run:    copy ci_steps.sh into a copy of the repo, then
#         docker run --rm -v <copy of repo>:/work -w /work cidiv-ci:2404 bash ci_steps.sh /work/_logs
# Differences from the GitHub runner, stated in REPORT.md: the host is arm64 (the
# runner is x86-64); Python 3.11 comes from uv's python-build-standalone build
# rather than actions/setup-python (both are prebuilt CPython 3.11 binaries).
FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive
# Step 1 of the workflow, verbatim package list. make/g++/git are preinstalled on
# the GitHub runner image, so they are added here explicitly.
RUN apt-get update && apt-get install -y iverilog verilator \
 && apt-get install -y make g++ git ca-certificates curl python3 python3-venv \
 && rm -rf /var/lib/apt/lists/*
# Step 2: Python 3.11 + pip install -r test/requirements.txt
RUN python3 -m venv /opt/uvenv && /opt/uvenv/bin/pip install -q uv \
 && /opt/uvenv/bin/uv python install 3.11 \
 && /opt/uvenv/bin/uv venv --seed -p 3.11 /opt/py311
ENV PATH=/opt/py311/bin:$PATH VIRTUAL_ENV=/opt/py311
COPY requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt
