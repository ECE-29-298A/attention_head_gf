"""Negative controls for test/divider: corrupt the vector file (or the model's
expected values) and check that the testbench fails.

Usage: python negctl.py <repo copy root>
Runs the testbench found in <root>/test/divider/tb_divider.sv (old or patched)
with the Verilator on PATH. The +COUNT/+DIGEST plusargs are always passed; the
unpatched testbench ignores them. Count and digest are computed from the vectors
Python generated, before the file is corrupted (file corruption) or from the
modified list (model bug: wrong expected value).
"""
from pathlib import Path
import importlib.util
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
ROOT = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(ROOT / "test"))
sys.path.insert(0, str(ROOT / "python/src"))
spec = importlib.util.spec_from_file_location("divider_run", ROOT / "test/divider/run.py")
divider_run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(divider_run)
from rtl_sim import build


def digest(vectors):  # same definition as the patched run.py
    count, value = 0, 0
    for vector in vectors:
        for field in vector:
            value = (value * 31 + field) & 0xFFFFFFFF
        count += 1
    return count, value


def lines(vectors):
    return [f"{o} {l} {y}\n" for o, l, y in vectors]


def main():
    vectors = list(divider_run.cases())
    if hasattr(divider_run, "digest"):
        assert divider_run.digest(vectors) == digest(vectors)
    good = lines(vectors)
    n, mid = len(good), len(good) // 2
    # name -> (file lines, vectors that count/digest are computed from)
    wrong = list(vectors)
    o, l, y = wrong[mid]
    wrong[mid] = (o, l, y + 1)
    scenarios = {
        "control_unmodified": (good, vectors),
        "truncated_1000_lines": (good[:-1000], vectors),
        "truncated_mid_last_line": (good[:-1] + [" ".join(good[-1].split()[:2])], vectors),
        "corrupt_mid_line_token": (good[:mid] + ["12 abc 3\n"] + good[mid + 1:], vectors),
        "dropped_mid_line": (good[:mid] + good[mid + 1:], vectors),
        "dropped_line_plus_duplicate": (good[:mid] + good[mid + 1:] + [good[0]], vectors),
        "extra_vector_appended": (good + [good[0]], vectors),
        "trailing_junk": (good + ["abc\n"], vectors),
        "wrong_expected_model_bug": (lines(wrong), wrong),
    }
    with tempfile.TemporaryDirectory(prefix="divider-negctl-") as directory:
        work = Path(directory)
        binary = build(work, "tb_divider", ["test/divider/tb_divider.sv", "src/divider.v"])
        for name, (file_lines, reference) in scenarios.items():
            path = work / f"{name}.txt"
            path.write_text("".join(file_lines))
            count, value = digest(reference)
            result = subprocess.run([str(binary), f"+VECTORS={path}", f"+COUNT={count}",
                                     f"+DIGEST={value}"], cwd=binary.parent,
                                    capture_output=True, text=True, timeout=300)
            text = (result.stdout + result.stderr).splitlines()
            key = [t for t in text if "Fatal" in t or t.startswith("PASS")]
            verdict = "PASS" if result.returncode == 0 else "FAIL"
            print(f"{name:30s} lines={len(file_lines)} (generated {n}) -> {verdict} "
                  f"rc={result.returncode} :: {key[0] if key else text[-1:]}", flush=True)


if __name__ == "__main__":
    main()
