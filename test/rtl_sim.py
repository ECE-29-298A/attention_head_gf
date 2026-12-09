"""Small Verilator helper.

Shared by the divider and controller regressions.
"""
from pathlib import Path
import shutil
import subprocess

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def build(work_directory, top_module, source_paths, *verilator_options):
    """Compile `top_module` with Verilator; return the binary path."""
    verilator = shutil.which("verilator")
    if not verilator:
        raise SystemExit("Verilator is required.")
    object_directory = work_directory / "obj"
    command = [
        verilator, "--binary", "--timing", "--assert", "-Wno-fatal",
        "--top-module", top_module, "--Mdir", str(object_directory),
        *verilator_options,
    ]
    command += [str(REPOSITORY_ROOT / source) for source in source_paths]
    result = subprocess.run(command, cwd=work_directory, capture_output=True,
                            text=True, timeout=120)
    if result.returncode:
        raise SystemExit(result.stdout + result.stderr)
    for line in result.stderr.splitlines():
        if line.startswith("%Warning"):
            print(line, flush=True)
    return object_directory / f"V{top_module}"


def simulate(binary_path, *plusargs):
    """Run a built simulation binary; exit if it fails."""
    result = subprocess.run([str(binary_path), *plusargs],
                            cwd=binary_path.parent, capture_output=True,
                            text=True, timeout=90)
    print(result.stdout, end="", flush=True)
    if result.returncode:
        raise SystemExit(result.stderr
                         or f"Simulation exited with {result.returncode}")
