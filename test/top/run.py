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
# test/top, which holds the cocotb test module test_top_qspi.py.
TEST_DIRECTORY = Path(__file__).resolve().parent
TOP_MODULE = "tt_um_attention_head_gf"
# RTL sources of the top, relative to the repository root.
SOURCES = [
    "src/project.v", "src/attention_controller.sv", "src/mac_unit.v",
    "src/ripple_add.v", "src/max_reg.v",
    "src/exp_lut.v", "src/divider.v",
]


def main():
    """Build the top with Icarus, run the cocotb test and check it.

    By default the RTL in src/ is simulated. With --netlist and
    --cell-models, the gate-level netlist is simulated instead.
    """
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
    # Pick the sources: a netlist with its cell models, or the RTL with
    # the requested OUTPUTS.
    if arguments.netlist:
        sources = [arguments.cell_models.resolve(strict=True),
                   arguments.netlist.resolve(strict=True)]
        parameters = {}
        outputs = 8
    else:
        sources = []
        for name in SOURCES:
            sources.append(REPOSITORY_ROOT / name)
        parameters = {"OUTPUTS": arguments.outputs}
        outputs = arguments.outputs
    # The test module imports the Python model from python/src.
    python_path = os.pathsep.join(
        [str(TEST_DIRECTORY), str(REPOSITORY_ROOT / "python/src")])
    with tempfile.TemporaryDirectory(prefix="attention-top-") as directory:
        build_directory = Path(directory)
        # Compile with Icarus (SystemVerilog 2012), then run the test
        # module against the compiled top.
        runner = get_runner("icarus")
        runner.build(sources=sources, hdl_toplevel=TOP_MODULE,
                     build_dir=build_directory, always=True,
                     timescale=("1ns", "1ps"), build_args=["-g2012"],
                     parameters=parameters)
        runner.test(test_module="test_top_qspi", hdl_toplevel=TOP_MODULE,
                    build_dir=build_directory, test_dir=build_directory,
                    extra_env={"PYTHONPATH": python_path,
                               "OUTPUTS": str(outputs)})
        # Exit with a non-zero status if any test in results.xml
        # failed.
        subprocess.run([sys.executable, "-m", "cocotb_tools.check_results",
                        str(build_directory / "results.xml")], check=True)


if __name__ == "__main__":
    main()
