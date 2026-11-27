#!/bin/bash
# usage: run.sh <outdir>; builds tb_eof with the verilator on PATH and runs it on each file
set -e
cd "$(dirname "$0")"; out=$1; rm -rf "$out"; verilator --binary --timing --assert -Wno-fatal --top-module tb_eof --Mdir "$out" tb_eof.sv >/dev/null
verilator --version
for f in nl nonl mid trunc junk; do echo "== $f.txt"; "$out/Vtb_eof" +F=$f.txt | grep call; done
