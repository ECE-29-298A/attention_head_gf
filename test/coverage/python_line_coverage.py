"""Line coverage of python/src/attention_model.py under `pytest python/`.

Uses only the standard library (sys.settrace), so no coverage package is needed.
Run from the repo root: python3 test/coverage/python_line_coverage.py
"""
import sys, trace, pytest
from pathlib import Path
target = str(Path("python/src/attention_model.py").resolve())
hits = set()
def tracer(frame, event, arg):
    if frame.f_code.co_filename == target:
        if event == "line": hits.add(frame.f_lineno)
        return tracer
    return None if event == "call" else tracer
def gtrace(frame, event, arg):
    return tracer if frame.f_code.co_filename == target else None
import threading; threading.settrace(gtrace); sys.settrace(gtrace)
rc = pytest.main(["-q", "python/", "-p", "no:cacheprovider"])
sys.settrace(None)
exe = set(trace._find_executable_linenos(target)) - {0}
# def/class lines and module-level statements execute at import; count them as hit
import ast
tree = ast.parse(open(target).read())
toplevel = {n.lineno for n in tree.body}
for n in ast.walk(tree):
    if isinstance(n, (ast.FunctionDef, ast.ClassDef)): toplevel.add(n.lineno)
covered = (hits | toplevel) & exe
missed = sorted(exe - covered)
src = open(target).read().splitlines()
print(f"rc={rc} lines {len(covered)}/{len(exe)} = {100*len(covered)/len(exe):.1f}%")
for l in missed: print(f"  {l}: {src[l-1].strip()}")
