#!/bin/bash
# usage: runmine.sh <dir> <sbyfile> <summary> <task...>
export PATH="/Library/Frameworks/Python.framework/Versions/3.12/bin:$HOME/.local/bin:/opt/homebrew/bin:$PATH"
cd "$1"; f="$2"; sum="$3"; shift 3
for t in "$@"; do
  rm -rf "${f%.sby}_$t"; s=$(date +%s)
  timeout 1500 /usr/local/bin/python3 "$HOME/.local/bin/sby" -f "$f" "$t" > "${f%.sby}_$t.console.log" 2>&1; rc=$?
  echo "$(basename "$1") ${f%.sby} $t rc=$rc $(( $(date +%s)-s ))s: $(grep -hE 'summary:   (failed|reached)|unreached cover|successful proof|failed assertion|DONE|Unreached|Reached|induction' "${f%.sby}_$t.console.log" | grep -v 'engine_0: ' | sed -e 's/.*summary: *//' -e 's/SBY *[0-9:]* \[[A-Za-z0-9_]*\] //' | sort -u | tr '\n' ';')" >> "$sum"
done
