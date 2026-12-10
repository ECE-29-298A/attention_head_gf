"""Coverage runs of the Verilator testbenches (divider, controller).

Uses each testbench's own run.py generator unchanged. The only
differences from test/<name>/run.py: the Verilator build adds
--coverage and the monitor files given in the FCOV environment
variable, and the build directory is kept so coverage.dat survives.

Usage: run_verilator_tb.py <repo copy> <outdir> divider|controller
"""
import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

# The repository copy must be known before rtl_sim can be imported
# from it.
root, out, which = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
sys.path.insert(0, str(root / "test"))
sys.path.insert(0, str(root / "python/src"))
import rtl_sim  # noqa: E402 (needs the path above)

# Functional-coverage monitor files, added to every build.
MONITORS = os.environ.get("FCOV", "").split()
# Verilator seeds for the controller runs, as in test/controller/run.py.
CONTROLLER_SEEDS = (298, 2026, 16)


def load(name):
    """Import test/<name>/run.py from the repo copy."""
    spec = importlib.util.spec_from_file_location(
        name, root / f"test/{name}/run.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def simulate(binary, *plusargs):
    """Run one simulation; stop if it fails.

    Prints the first line of the simulator's output and returns the
    path of the coverage.dat it wrote. The time limit is longer than
    in rtl_sim.simulate, because coverage slows the simulation down.
    """
    result = subprocess.run([str(binary), *plusargs], cwd=binary.parent,
                            capture_output=True, text=True, timeout=3600)
    output = result.stdout.strip()
    print(output.splitlines()[0] if output else "", flush=True)
    if result.returncode:
        raise SystemExit(result.stdout + result.stderr)
    return binary.parent / "coverage.dat"


def fresh_directory(path):
    """Create `path` as an empty directory, removing any old one."""
    shutil.rmtree(path, ignore_errors=True)
    path.mkdir()


def run_divider():
    """Run the divider vectors once; save <outdir>/divider.dat."""
    run = load("divider")
    vectors = list(run.cases())
    count, digest = run.digest(vectors)
    work = out / "divider_build"
    fresh_directory(work)
    run.write_vectors(work / "vectors.txt", vectors)
    binary = rtl_sim.build(
        work, "tb_divider",
        ["test/divider/tb_divider.sv", "src/divider.v", *MONITORS],
        "--coverage")
    dat = simulate(binary, f"+VECTORS={work / 'vectors.txt'}",
                   f"+COUNT={count}", f"+DIGEST={digest}")
    shutil.copy(dat, out / "divider.dat")


def run_controller():
    """Run the controller at OUTPUTS 8, 4 and 2, with three seeds each.

    Saves one <outdir>/controller<OUTPUTS>_<seed>.dat per run.
    """
    run = load("controller")
    sources = [
        "test/controller/tb_controller.sv", "src/attention_controller.sv",
        "src/mac_unit.v", "src/ripple_add.v", "src/max_reg.v",
        "src/exp_lut.v", "src/divider.v", *MONITORS,
    ]
    for outputs in (8, 4, 2):
        work = out / f"controller{outputs}_build"
        fresh_directory(work)
        lines = list(run.vectors(outputs))
        (work / "vectors.txt").write_text("\n".join(lines) + "\n")
        binary = rtl_sim.build(work, "tb_controller", sources,
                               f"-GOUTPUTS={outputs}", "--coverage")
        for seed in CONTROLLER_SEEDS:
            # Each run overwrites coverage.dat, so copy it out at once.
            dat = simulate(binary, f"+VECTORS={work / 'vectors.txt'}",
                           f"+CASES={len(lines)}", f"+verilator+seed+{seed}")
            shutil.copy(dat, out / f"controller{outputs}_{seed}.dat")


def main():
    """Run the testbench named on the command line."""
    out.mkdir(parents=True, exist_ok=True)
    if which == "divider":
        run_divider()
    elif which == "controller":
        run_controller()
    else:
        raise SystemExit("usage: run_verilator_tb.py <repo copy> <outdir> "
                         "divider|controller")


if __name__ == "__main__":
    main()
