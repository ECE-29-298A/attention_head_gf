#!/usr/bin/env python3
"""Tier C (diagnostic only): per-module equivalence, golden vs candidate.

For every module (with the parameter values) used in the golden's shipped
hierarchy, find the candidate module with the same base name and the same
parameter values and prove sequential equivalence of the two modules (all
ports, every cycle) from an all-zero initial state on both sides, using
`miter -equiv` + SBY `abc scorr; dc2; scorr; pdr`. Submodules are
flattened into the module under test, so a change inside a child shows up
in its parents too.

Verdicts: PASS, FAIL (counterexample), UNKNOWN (no proof in time), SKIP
(module renamed/removed, parameters or ports changed). This tier never
gates: it only helps localise a Tier A/B failure. Note the weaker
semantics (shared zero initial state, no reset assumption, ports instead
of pins).

usage: tier_c.py WORKDIR GOLD_FILES CAND_FILES GOLD_TOP CAND_TOP
"""
import os
import re
import subprocess
import sys
import time

YOSYS = os.environ.get("YOSYS", "yosys")
PYTHON = os.environ.get("PYTHON", sys.executable)
SBY = os.environ.get("SBY", "sby")
TIMEOUT = int(os.environ.get("FREEZE_C_TIMEOUT", "60"))
SOLVER = os.environ.get("FREEZE_SMT_SOLVER", "z3")


def sby_command():
    """Return the command that runs SBY (through Python if a script)."""
    try:
        with open(SBY) as sby_file:
            if "python" in sby_file.readline():
                return [PYTHON, SBY]
    except OSError:
        pass
    return [SBY]


def run(command, **options):
    """Run a command, capturing its output as text."""
    return subprocess.run(command, capture_output=True, text=True, **options)


def yosys_quote(path):
    """Quote a path for a Yosys script."""
    return '"' + path.replace('"', '\\"') + '"'


def elaborate(work_directory, tag, source_files, top, include_directory):
    """Elaborate one design to <tag>_hier.il; return its module names.

    Returns None if Yosys fails.
    """
    script_path = os.path.join(work_directory, f"{tag}_hier.ys")
    quoted_files = []
    for path in source_files:
        quoted_files.append(yosys_quote(path))
    with open(script_path, "w") as script:
        script.write(f"read_verilog -sv -I {yosys_quote(include_directory)} "
                     + " ".join(quoted_files) + "\n")
        script.write(f"hierarchy -check -top {top}\nproc\n"
                     f"setattr -unset init w:*\nmemory\n"
                     f"async2sync\ndffunmap\nopt_clean\n"
                     f"write_rtlil {tag}_hier.il\n"
                     f"tee -q -o {tag}_mods.txt ls\n")
    result = run([YOSYS, "-q", "-s", os.path.basename(script_path)],
                 cwd=work_directory)
    if result.returncode:
        return None
    module_names = []
    for line in open(os.path.join(work_directory, f"{tag}_mods.txt")):
        line = line.strip()
        if line and not line.endswith("modules:"):
            module_names.append(line)
    return module_names


def normalise_module_name(name):
    """Split a Yosys module name into (base name, sorted parameters).

    '$paramod\\ripple_add\\N=s32'0..010110' -> ('ripple_add', (('N', 22),))
    """
    if not name.startswith("$paramod"):
        return name, ()
    parts = name.split("\\")[1:]
    base_name, parameters = parts[0], []
    for part in parts[1:]:
        key, _, value = part.partition("=")
        constant = re.match(r"s?(\d+)'([01xz]+)$", value)
        if constant and set(constant.group(2)) <= {"0", "1"}:
            parameters.append((key, int(constant.group(2), 2)))
        else:
            parameters.append((key, value))
    return base_name, tuple(sorted(parameters))


def read_file_list(path):
    """Return the non-blank lines of a file list, stripped."""
    files = []
    for line in open(path):
        if line.strip():
            files.append(line.strip())
    return files


def main():
    """Prove each golden module equivalent to its candidate counterpart."""
    (work_directory, golden_list_path, candidate_list_path, golden_top,
     candidate_top) = sys.argv[1:6]
    os.makedirs(work_directory, exist_ok=True)
    golden_files = read_file_list(golden_list_path)
    candidate_files = read_file_list(candidate_list_path)
    golden_modules = elaborate(work_directory, "gold", golden_files,
                               golden_top,
                               os.environ.get("FREEZE_GOLD_INC", "."))
    candidate_modules = elaborate(work_directory, "cand", candidate_files,
                                  candidate_top,
                                  os.environ.get("FREEZE_SRC", "."))
    if golden_modules is None:
        print("[tier C] golden elaboration failed")
        return
    if candidate_modules is None:
        print("[tier C] candidate elaboration failed: all modules SKIP")
        candidate_modules = []
    # (base name, parameters) -> the first candidate module with them.
    candidate_by_key = {}
    for module_name in candidate_modules:
        candidate_by_key.setdefault(normalise_module_name(module_name),
                                    module_name)
    results = []
    for golden_module in golden_modules:
        key = normalise_module_name(golden_module)
        if key[1]:
            parameter_texts = []
            for parameter_name, value in key[1]:
                parameter_texts.append(f"{parameter_name}={value}")
            label = key[0] + "(" + ",".join(parameter_texts) + ")"
        else:
            label = key[0]
        # The tops are paired by name from the command line.
        if golden_module == golden_top:
            if candidate_top in candidate_modules:
                candidate_module = candidate_top
            else:
                candidate_module = None
        else:
            candidate_module = candidate_by_key.get(key)
        if candidate_module is None:
            results.append((label, "SKIP",
                            "no candidate module with this name/parameters",
                            0))
            continue
        module_directory = os.path.join(work_directory, f"m{len(results)}")
        os.makedirs(module_directory, exist_ok=True)
        build_script = os.path.join(module_directory, "build.ys")
        with open(build_script, "w") as script:
            script.write(
                f"read_rtlil ../gold_hier.il\nhierarchy -top {golden_module}"
                f"\nflatten\n"
                f"setundef -undriven -anyseq\nsetundef -anyseq\n"
                f"setundef -init -zero\n"
                f"rename {golden_module} freeze_gold_m\n"
                f"write_rtlil gold_m.il\ndesign -reset\n"
                f"read_rtlil ../cand_hier.il\n"
                f"hierarchy -top {candidate_module}\nflatten\n"
                f"setundef -undriven -anyseq\nsetundef -anyseq\n"
                f"setundef -init -zero\n"
                f"rename {candidate_module} freeze_cand_m\n"
                f"write_rtlil cand_m.il\ndesign -reset\n"
                f"read_rtlil gold_m.il\nread_rtlil cand_m.il\n"
                f"miter -equiv -flatten -make_assert freeze_gold_m "
                f"freeze_cand_m freeze_miter_m\n"
                f"hierarchy -top freeze_miter_m\nwrite_rtlil miter_m.il\n")
        result = run([YOSYS, "-q", "-s", "build.ys"], cwd=module_directory)
        if result.returncode:
            if "miter" in (result.stderr + result.stdout):
                reason = "ports differ"
            else:
                reason = "build failed"
            results.append((label, "SKIP", reason, 0))
            continue
        with open(os.path.join(module_directory, "m.sby"), "w") as sby_file:
            sby_file.write(f"[options]\nmode prove\ntimeout {TIMEOUT}\n"
                           f"aigsmt {SOLVER}\n\n[engines]\n"
                           f"abc scorr; dc2; scorr; pdr\n\n[script]\n"
                           f"read_rtlil miter_m.il\n"
                           f"prep -top freeze_miter_m\n\n"
                           f"[files]\nmiter_m.il\n")
        start_time = time.time()
        result = run(sby_command() + ["-f", "m.sby"], cwd=module_directory)
        elapsed = time.time() - start_time
        if "DONE (PASS" in result.stdout:
            verdict = "PASS"
        elif "DONE (FAIL" in result.stdout:
            verdict = "FAIL"
        else:
            verdict = "UNKNOWN"
        if verdict == "FAIL":
            detail = f"trace in {module_directory}/m/engine_*"
        else:
            detail = ""
        results.append((label, verdict, detail, elapsed))
    print("[tier C] per-module equivalence (diagnostic, does not gate):")
    for label, verdict, detail, elapsed in results:
        print(f"[tier C]   {verdict:7s} {label:40s} {elapsed:5.1f} s  "
              f"{detail}")


if __name__ == "__main__":
    main()
