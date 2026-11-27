#!/usr/bin/env python3
"""gl_verify: write a tb snippet that checks every flop of a gate-level netlist behaves as a D flop.

usage: gen_readback.py <netlist.pnl.v> <out.vh>
The snippet (paste before endmodule of a tb copy):
  - 0.1 ns before every rising clk edge records all flop D values (D_pre) and Q values;
  - 0.1 ns after the edge compares Q with D_pre bit by bit;
  - prints RB lines: X count in Q and D before the edge, mismatches (Q_after != D_pre), and the
    first few mismatching flop names, for the first RB_EDGES edges (+RB_EDGES=<n>, default 6),
    and afterwards only edges with a mismatch or an X in Q.
  - at +RB_AT=<ns> (default 5.9) prints the X count of Q/D and of the UDP IQ1 nets, and Q==!IQ1.
"""
import importlib.util
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("nltool", os.path.join(HERE, "nltool.py"))
nt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nt)


ESCAPED = set()


def esc(n):
    # escaped identifiers in the netlist (\core.state[0] ) vs plain nets / port bit-selects (ui_in[0])
    return f"\\{n} " if n in ESCAPED else n


nl, out = sys.argv[1], sys.argv[2]
ESCAPED.update(m.group(1) for m in re.finditer(r"\\(\S+)", open(nl).read()))
insts, _ = nt.parse(nl)
fl = [(n, p["D"], p["Q"], p["CLK"]) for c, n, p in insts if nt.is_seq(c)]
N = len(fl)
d = ", ".join(f"user_project.{esc(x[1])}" for x in fl)
q = ", ".join(f"user_project.{esc(x[2])}" for x in fl)
iq = ", ".join(f"user_project.{esc(x[0])}.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1" for x in fl)
# {a, b, c} puts the first flop at the MSB: bit i of the vectors is flop N-1-i
names = "\n".join(f"    rb_name[{N-1-i}] = \"{x[0]}:{x[2]}\";" for i, x in enumerate(fl))
s = f"""  // gl_verify readback: every flop must act as a D flop from the power-up state
  wire [{N-1}:0] rb_d = {{{d}}};
  wire [{N-1}:0] rb_q = {{{q}}};
  wire [{N-1}:0] rb_iq = {{{iq}}};
  reg [{N-1}:0] rb_dpre, rb_qpre;
  reg [8*64-1:0] rb_name [0:{N-1}];
  integer rb_edges = 6, rb_n = 0, rb_i, rb_mis, rb_xq, rb_xd, rb_shown, rb_tot_mis = 0;
  real rb_at = 5.9;
  initial begin
    if (!$value$plusargs("RB_EDGES=%d", rb_edges)) rb_edges = 6;
    if (!$value$plusargs("RB_AT=%f", rb_at)) rb_at = 5.9;
{names}
  end
  function integer rb_nx(input [{N-1}:0] v); integer k; begin rb_nx = 0;
    for (k = 0; k < {N}; k = k + 1) if (v[k] !== 1'b0 && v[k] !== 1'b1) rb_nx = rb_nx + 1; end endfunction
  initial begin #(rb_at);
    rb_mis = 0; for (rb_i = 0; rb_i < {N}; rb_i = rb_i + 1) if (rb_q[rb_i] !== ~rb_iq[rb_i]) rb_mis = rb_mis + 1;
    $display("RBAT %0t Qx=%0d Dx=%0d IQ1x=%0d Q!=~IQ1:%0d", $realtime, rb_nx(rb_q), rb_nx(rb_d), rb_nx(rb_iq), rb_mis);
  end
  always @(negedge clk) begin
    #4.9; rb_dpre = rb_d; rb_qpre = rb_q;
    @(posedge clk); #0.1;
    rb_n = rb_n + 1; rb_mis = 0; rb_shown = 0;
    rb_xq = rb_nx(rb_qpre); rb_xd = rb_nx(rb_dpre);
    for (rb_i = 0; rb_i < {N}; rb_i = rb_i + 1)
      if (rb_q[rb_i] !== rb_dpre[rb_i]) begin
        rb_mis = rb_mis + 1;
        if (rb_shown < 4 && (rb_n <= rb_edges || rb_xq == 0)) begin
          $display("RBMIS %0t edge %0d %0s D_pre=%b Q_after=%b", $realtime, rb_n, rb_name[rb_i], rb_dpre[rb_i], rb_q[rb_i]);
          rb_shown = rb_shown + 1;
        end
      end
    rb_tot_mis = rb_tot_mis + rb_mis;
    if (rb_n <= rb_edges || rb_mis != 0 || rb_xq != 0)
      if (rb_n <= rb_edges || rb_n % 1000 == 0 || rb_mis != 0)
        $display("RB %0t edge %0d Qx_pre=%0d Dx_pre=%0d mismatches=%0d rst_n=%b", $realtime, rb_n, rb_xq, rb_xd, rb_mis, rst_n);
  end
  final $display("RBFINAL edges=%0d total_mismatches=%0d", rb_n, rb_tot_mis);
"""
open(out, "w").write(s)
print(N, "flops")
