"""Small Verilator helper.

Shared by the divider and controller regressions. `build` compiles a
SystemVerilog testbench into a simulation binary, and `simulate` runs
that binary with the plusargs the testbench expects.
"""
from pathlib import Path
import shutil
import subprocess

# Source paths passed to `build` are relative to the repository root.
REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def build(work_directory, top_module, source_paths, *verilator_options):
    """Compile `top_module` with Verilator; return the binary path.

    Arguments:
    work_directory -- directory for the build; Verilator's object files
        go in its `obj` subdirectory.
    top_module -- name of the top-level module, usually a testbench.
    source_paths -- source files, relative to the repository root.
    verilator_options -- extra command-line options, for example
        `-GOUTPUTS=4` or `--coverage`.

    Exits the program with Verilator's output if the build fails.
    """
    verilator = shutil.which("verilator")
    if not verilator:
        raise SystemExit("Verilator is required.")
    object_directory = work_directory / "obj"
    # --binary builds a standalone executable, --timing supports the
    # testbench's delays, and --assert enables its assertions.
    # -Wno-fatal keeps warnings from stopping the build; they are
    # printed below instead.
    command = [
        verilator, "--binary", "--timing", "--assert", "-Wno-fatal",
        "--top-module", top_module, "--Mdir", str(object_directory),
        *verilator_options,
    ]
    for source in source_paths:
        command.append(str(REPOSITORY_ROOT / source))
    result = subprocess.run(command, cwd=work_directory, capture_output=True,
                            text=True, timeout=120)
    if result.returncode:
        raise SystemExit(result.stdout + result.stderr)
    # Show the warnings so they are not lost in a passing build.
    for line in result.stderr.splitlines():
        if line.startswith("%Warning"):
            print(line, flush=True)
    # Verilator names the binary after the top module, with a V prefix.
    return object_directory / f"V{top_module}"


def simulate(binary_path, *plusargs):
    """Run a built simulation binary; exit if it fails.

    The binary runs in its own directory, and its standard output is
    passed through. A non-zero exit status (a failed check in the
    testbench) stops the program with the simulator's error output.
    """
    result = subprocess.run([str(binary_path), *plusargs],
                            cwd=binary_path.parent, capture_output=True,
                            text=True, timeout=90)
    print(result.stdout, end="", flush=True)
    if result.returncode:
        raise SystemExit(result.stderr
                         or f"Simulation exited with {result.returncode}")
