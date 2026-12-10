"""Coverage run of test/top/test_top_qspi.py on Verilator.

Same test module, unchanged. It mirrors test/top/run.py; only the
simulator (Verilator), the --coverage build flag and the monitor files
from the FCOV environment variable differ. PYTHONPATH must include
<repo copy>/test/top and <repo copy>/python/src.

Usage: run_top.py <repo copy> <outdir>
"""
import os
import subprocess
import sys
from pathlib import Path

from cocotb_tools.runner import get_runner

TOP_MODULE = "tt_um_attention_head_gf"
# RTL sources of the top, relative to the repository copy.
SOURCES = (
    "src/project.v", "src/attention_controller.sv", "src/mac_unit.v",
    "src/ripple_add.v", "src/max_reg.v", "src/exp_lut.v", "src/divider.v",
)


def main():
    """Build and test the top with coverage; save <outdir>/top.dat."""
    root, out = Path(sys.argv[1]), Path(sys.argv[2])
    # The RTL, plus the functional-coverage monitors listed in FCOV.
    sources = []
    for name in SOURCES:
        sources.append(root / name)
    for name in os.environ.get("FCOV", "").split():
        sources.append(Path(name))
    build = out / "top_build"
    build.mkdir(parents=True, exist_ok=True)
    runner = get_runner("verilator")
    runner.build(sources=sources, hdl_toplevel=TOP_MODULE, build_dir=build,
                 always=True, timescale=("1ns", "1ps"),
                 build_args=["--coverage", "-Wno-fatal"],
                 parameters={"OUTPUTS": 8})
    results = runner.test(test_module="test_top_qspi",
                          hdl_toplevel=TOP_MODULE, build_dir=build,
                          test_dir=build, extra_env={"OUTPUTS": "8"})
    # Exit with a non-zero status if any test failed.
    subprocess.run([sys.executable, "-m", "cocotb_tools.check_results",
                    str(results)], check=True)
    # The simulator writes coverage.dat into the build directory.
    (build / "coverage.dat").replace(out / "top.dat")


if __name__ == "__main__":
    main()
