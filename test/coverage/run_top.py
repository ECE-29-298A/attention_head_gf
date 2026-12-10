"""Coverage run of test/top/test_top_qspi.py on Verilator.

Same test module, unchanged. It mirrors test/top/run.py; only the simulator (Verilator), the
--coverage build flag and the monitor files from the FCOV environment variable differ.
PYTHONPATH must include <repo copy>/test/top and <repo copy>/python/src.

Usage: run_top.py <repo copy> <outdir>
"""
import os
import subprocess
import sys
from pathlib import Path

from cocotb_tools.runner import get_runner

root, out = Path(sys.argv[1]), Path(sys.argv[2])
sources = [root / name for name in (
    "src/project.v", "src/attention_controller.sv", "src/mac_unit.v", "src/ripple_add.v",
    "src/max_reg.v", "src/exp_lut.v", "src/divider.v")]
sources += [Path(name) for name in os.environ.get("FCOV", "").split()]
build = out / "top_build"
build.mkdir(parents=True, exist_ok=True)
runner = get_runner("verilator")
runner.build(sources=sources, hdl_toplevel="tt_um_attention_head_gf", build_dir=build,
             always=True, timescale=("1ns", "1ps"), build_args=["--coverage", "-Wno-fatal"],
             parameters={"OUTPUTS": 8})
results = runner.test(test_module="test_top_qspi", hdl_toplevel="tt_um_attention_head_gf",
                      build_dir=build, test_dir=build, extra_env={"OUTPUTS": "8"})
subprocess.run([sys.executable, "-m", "cocotb_tools.check_results", str(results)], check=True)
(build / "coverage.dat").replace(out / "top.dat")
