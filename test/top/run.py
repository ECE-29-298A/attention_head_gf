"""Run the QSPI Tiny Tapeout top integration test.

The build and the results live in a temporary directory.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from cocotb_tools.runner import get_runner

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
TEST_DIRECTORY = Path(__file__).resolve().parent
TOP_MODULE = "tt_um_attention_head_gf"
SOURCES = [
    "src/project.v", "src/attention_controller.sv", "src/mac_unit.v",
    "src/ripple_add.v", "src/max_reg.v",
    "src/exp_lut.v", "src/divider.v",
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--netlist", type=Path,
                        help="Mapped or routed top to simulate")
    parser.add_argument("--cell-models", type=Path,
                        help="Verilog models for netlist cells")
    parser.add_argument("--outputs", type=int, choices=(2, 4, 8), default=8,
                        help="the top's OUTPUTS parameter (RTL only; "
                             "a netlist is built with 8)")
    arguments = parser.parse_args()
    if bool(arguments.netlist) != bool(arguments.cell_models):
        parser.error("--netlist and --cell-models must be supplied together")
    if arguments.netlist:
        sources = [arguments.cell_models.resolve(strict=True),
                   arguments.netlist.resolve(strict=True)]
        parameters = {}
        outputs = 8
    else:
        sources = [REPOSITORY_ROOT / name for name in SOURCES]
        parameters = {"OUTPUTS": arguments.outputs}
        outputs = arguments.outputs
    python_path = os.pathsep.join(
        [str(TEST_DIRECTORY), str(REPOSITORY_ROOT / "python/src")])
    with tempfile.TemporaryDirectory(prefix="attention-top-") as directory:
        build_directory = Path(directory)
        runner = get_runner("icarus")
        runner.build(sources=sources, hdl_toplevel=TOP_MODULE,
                     build_dir=build_directory, always=True,
                     timescale=("1ns", "1ps"), build_args=["-g2012"],
                     parameters=parameters)
        runner.test(test_module="test_top_qspi", hdl_toplevel=TOP_MODULE,
                    build_dir=build_directory, test_dir=build_directory,
                    extra_env={"PYTHONPATH": python_path,
                               "OUTPUTS": str(outputs)})
        subprocess.run([sys.executable, "-m", "cocotb_tools.check_results",
                        str(build_directory / "results.xml")], check=True)


if __name__ == "__main__":
    main()
