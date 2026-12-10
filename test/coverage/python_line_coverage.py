"""Measure the line coverage of the Python model under pytest.

The model is python/src/attention_model.py, and the tests are the
ones `pytest python/` runs. Uses only the standard library
(sys.settrace), so no coverage package is needed.

Run from the repo root: python3 test/coverage/python_line_coverage.py
"""
import ast
import sys
import threading
import trace
from pathlib import Path

import pytest

# The file whose lines are counted.
TARGET = str(Path("python/src/attention_model.py").resolve())
# Line numbers of TARGET that ran at least once.
hits = set()


def tracer(frame, event, arg):
    """Local trace function: record each line that runs in TARGET."""
    if frame.f_code.co_filename == TARGET:
        if event == "line":
            hits.add(frame.f_lineno)
        return tracer
    return None if event == "call" else tracer


def global_tracer(frame, event, arg):
    """Global trace function: trace only calls into TARGET."""
    return tracer if frame.f_code.co_filename == TARGET else None


def main():
    """Run pytest under the tracer and print the line coverage.

    Prints pytest's return code, the covered/executable line count,
    and then every executable line that never ran.
    """
    # Trace every thread, including this one, while pytest runs.
    threading.settrace(global_tracer)
    sys.settrace(global_tracer)
    return_code = pytest.main(["-q", "python/", "-p", "no:cacheprovider"])
    sys.settrace(None)

    # Lines that can run (line 0 is not a real line).
    executable = set(trace._find_executable_linenos(TARGET)) - {0}
    # def/class lines and module-level statements execute at import;
    # count them as hit.
    source_text = open(TARGET).read()
    tree = ast.parse(source_text)
    import_time_lines = set()
    for node in tree.body:
        import_time_lines.add(node.lineno)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            import_time_lines.add(node.lineno)
    covered = (hits | import_time_lines) & executable
    missed = sorted(executable - covered)

    source_lines = source_text.splitlines()
    print(f"rc={return_code} lines {len(covered)}/{len(executable)} = "
          f"{100 * len(covered) / len(executable):.1f}%")
    for line_number in missed:
        print(f"  {line_number}: {source_lines[line_number - 1].strip()}")


if __name__ == "__main__":
    main()
