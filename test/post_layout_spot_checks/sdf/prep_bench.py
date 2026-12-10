"""Make one SDF gate-level bench from test/tb.v and test/top/test_top_qspi.py (the repo's copies are not changed).

usage: prep_bench.py <repo> <bench_dir> <sdf> <period_ns> <cell_models...>

The test is written for a 10 ns clock and zero delay. The copy gets:
  - clk period <period_ns> (the SDC says 100 ns), with the host's fixed 103.7 ns slow-profile level scaled;
  - output pins sampled at 0.4 periods after the rising edge instead of 1-2 ns (outputs settle 2-13 ns
    after the edge with real delays), still before the falling edge where the flash model drives uio_in;
  - 60 ns instead of 1 ns for the random power-up deposits to settle before the X check.
tb.v gets $sdf_annotate on the user project and a pulse monitor on the three decoded pins (DRDY uo_out[1],
IO0 uio_out[1], IO0 enable uio_oe[1]) that reports every level shorter than 5 ns.
"""
import os
import sys

repo, bench, sdf, period = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
models = sys.argv[5:]
sample_ps = period * 400
os.makedirs(os.path.join(bench, 'top'), exist_ok=True)
open(os.path.join(bench, 'top', '__init__.py'), 'w').close()

test = open(os.path.join(repo, 'test', 'top', 'test_top_qspi.py')).read()
edits = [
    ('CLOCK_PERIOD_PS = 10_000', f'CLOCK_PERIOD_PS = {period * 1000}'),
    ('Clock(dut.clk, 10, unit="ns")', f'Clock(dut.clk, {period}, unit="ns")'),
    ('return 103_700', f'return {103_700 * period // 10}'),
    ('            await RisingEdge(dut.clk)\n            await Timer(1, unit="ns")\n            output_enables',
     f'            await RisingEdge(dut.clk)\n            await Timer({sample_ps}, unit="ps")\n            output_enables'),
    ('            await RisingEdge(self.dut.clk)\n            await Timer(2, unit="ns")',
     f'            await RisingEdge(self.dut.clk)\n            await Timer({sample_ps}, unit="ps")'),
    ('    # Let the deposits propagate, then require 0/1 on every D and Q.\n    await Timer(1, unit="ns")',
     '    # Let the deposits propagate, then require 0/1 on every D and Q.\n    await Timer(60, unit="ns")'),
]
for old, new in edits:
    assert test.count(old) == 1, f'test_top_qspi.py changed; cannot patch: {old!r}'
    test = test.replace(old, new)
open(os.path.join(bench, 'top', 'test_top_qspi.py'), 'w').write(test)

tb = open(os.path.join(repo, 'test', 'tb.v')).read()
assert tb.count('\n  );\n') == 1 and tb.count('endmodule') == 1, 'tb.v changed; cannot patch'
tb = tb.replace('\n  );\n', f'\n  );\n`ifdef GL_TEST\n  initial $sdf_annotate("{sdf}", user_project);\n`endif\n')
monitor = '''`ifdef GL_TEST
  // Pulse monitor: a level on a decoded pin that lasts < 5 ns is a glitch.
  realtime t_drdy = 0, t_oe = 0, t_io0 = 0;
  integer n_drdy = 0, n_oe = 0, n_io0 = 0, g_drdy = 0, g_oe = 0, g_io0 = 0;
  always @(uo_out[1]) begin
    if ($realtime - t_drdy < 5.0 && $realtime > 1000) begin g_drdy = g_drdy + 1;
      if (g_drdy <= 20) $display("GLITCH DRDY %0t ps-wide level ending at %t", ($realtime - t_drdy) * 1000, $realtime); end
    t_drdy = $realtime; n_drdy = n_drdy + 1;
  end
  always @(uio_oe[1]) begin
    if ($realtime - t_oe < 5.0 && $realtime > 1000) begin g_oe = g_oe + 1;
      if (g_oe <= 20) $display("GLITCH IO0_OE %0t ps-wide level ending at %t", ($realtime - t_oe) * 1000, $realtime); end
    t_oe = $realtime; n_oe = n_oe + 1;
  end
  always @(uio_out[1]) begin
    if ($realtime - t_io0 < 5.0 && $realtime > 1000) begin g_io0 = g_io0 + 1;
      if (g_io0 <= 5) $display("GLITCH IO0 %0t ps-wide level ending at %t", ($realtime - t_io0) * 1000, $realtime); end
    t_io0 = $realtime; n_io0 = n_io0 + 1;
  end
  final $display("PULSE SUMMARY edges drdy=%0d oe=%0d io0=%0d glitches drdy=%0d oe=%0d io0=%0d",
                 n_drdy, n_oe, n_io0, g_drdy, g_oe, g_io0);
`endif
endmodule'''
tb = tb.replace('endmodule', monitor)
open(os.path.join(bench, 'tb.v'), 'w').write(tb)

open(os.path.join(bench, 'Makefile'), 'w').write(f'''SIM = icarus
TOPLEVEL_LANG = verilog
SIM_BUILD = sim_build
# no -DFUNCTIONAL: the cell models keep their specify blocks; -gspecify and -ginterconnect take the SDF
COMPILE_ARGS += -DGL_TEST -DUSE_POWER_PINS -DSIM -gspecify -ginterconnect -g2012 -I{repo}/src
VERILOG_SOURCES = {' '.join(models)} gate_level_netlist.v tb.v
TOPLEVEL = tb
COCOTB_TEST_MODULES = top.test_top_qspi
export PYTHONPATH := {bench}:{repo}/python/src:$(PYTHONPATH)
include $(shell cocotb-config --makefiles)/Makefile.sim
''')
