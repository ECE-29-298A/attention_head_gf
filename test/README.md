# Tests

This folder holds every testbench for the chip. Each testbench has its own document next to
it. The document says what the testbench checks, how it is built, and every test case it runs.
Where a block was also verified formally, the document gives the proven invariants as
mathematics, with every assertion, cover and negative control.

| Testbench | Design under test | Simulator | Run | In CI (`test.yaml`) | Document |
|---|---|---|---|---|---|
| `blocks/test_max_reg.py` | `src/max_reg.v` | cocotb + Icarus | `cd test/blocks && make max_reg` | yes | [test_max_reg.md](blocks/test_max_reg.md) |
| `blocks/test_exp_lut.py` | `src/exp_lut.v` | cocotb + Icarus | `cd test/blocks && make exp_lut` | yes | [test_exp_lut.md](blocks/test_exp_lut.md) |
| `blocks/test_mac_unit.py` | `src/mac_unit.v`, `src/ripple_add.v` | cocotb + Icarus | `cd test/blocks && make mac_unit` (`OUTPUTS=4 make mac_unit` for another ring size) | yes, OUTPUTS = 8 only | [test_mac_unit.md](blocks/test_mac_unit.md) |
| `divider/tb_divider.sv` + `divider/run.py` | `src/divider.v` | Verilator | `python test/divider/run.py` | yes | [tb_divider.md](divider/tb_divider.md) |
| `controller/tb_controller.sv` + `controller/run.py` | `src/attention_controller.sv` and all datapath blocks | Verilator | `python test/controller/run.py [--outputs 8 4 2]` | yes | [tb_controller.md](controller/tb_controller.md) |
| `top/test_top_qspi.py` (with `tb.v` or `top/run.py`) | `src/project.v`, the whole chip | cocotb + Icarus | `cd test && make` (RTL), `make GATES=yes` (gate level), or `python test/top/run.py` | yes (`make`); gate level in `gds.yaml` | [test_top_qspi.md](top/test_top_qspi.md) |
| `../python/test_attention_model.py` | `python/src/attention_model.py` (the reference model itself) | pytest | `pytest python/` | **no** | [test_attention_model.md](../python/test_attention_model.md) |

`rtl_sim.py` is a small Verilator helper (build, then run) shared by the divider and controller
runners. `requirements.txt` lists the Python packages for CI.

## tb.v

`tb.v` is not a test by itself. It is the Tiny Tapeout wrapper that `make` in this folder
compiles around the top: module `tb` instantiates `tt_um_attention_head_gf` as `user_project`,
declares `clk`, `rst_n`, `ena`, `ui_in`, `uio_in` as `reg` and the outputs as `wire` so cocotb can
drive and read them, and dumps every signal to `tb.fst`. With `GL_TEST` defined (gate-level
runs) it also ties `VPWR = 1` and `VGND = 0` and connects them to the netlist's power pins. The
cocotb module it runs is `top.test_top_qspi`; see [test_top_qspi.md](top/test_top_qspi.md).
`top/run.py` runs the same test module without this wrapper.

## How verification is split

Following the project rule for verification:

- **Sequential behaviour** (registers, state machines, protocols) is proven with SymbiYosys:
  k-induction on smtbmc/Z3, plus abc pdr as an independent second engine where noted. No
  property harness uses `assume` unless its document says so.
- **Combinational arithmetic** gets directed edge cases plus random spot checks, not a
  property proof. (`ripple_add` was proven before this rule was set, and the proof is kept.)
- **Equivalence** of any changed design against the frozen golden RTL is mandatory (EQY, or a
  sequential miter).
- **Every proof has negative controls**: deliberately wrong properties that must fail. Covers
  show that the proven properties are not vacuous.

The testbenches in this folder are simulations. They are not formal proofs. The formal
harnesses are separate programs, described in the "Formal verification" section of each
document.

## Behavioural freeze: `freeze/`

[freeze/README.md](freeze/README.md) explains this suite. It fails if the pin-level behaviour of
`src/` differs from the submission (`ca67175f`), with a formal equivalence proof (Tier A), a
4-state simulation (Tier B) and per-module checks (Tier C). Run it after every RTL edit:

```
test/freeze/run_freeze.sh      # about 45 s
```

It was copied from branch `code-refactor` on 2026-12-09 and passes on this branch's `src/`.

## Coverage

Code and functional coverage of every testbench are measured by
[coverage/run_coverage.sh](coverage/README.md). The method, the bin definitions and all results
are in [coverage/README.md](coverage/README.md). Each testbench's document has its own numbers
and explains every miss.
