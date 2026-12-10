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

## Where the formal proofs live, and which RTL they cover

The formal harnesses are **not on this branch**. They are on branch `physical-design`, under
`pd_flow/modules/<block>/verif/`:

- `formal/` holds the property harness (`*_props.sv` or `*.vh`) and the SymbiYosys scripts (`*.sby`);
- `SPEC.md` holds the requirements;
- `RTM.md` maps each requirement to the items that check it;
- `run_all.sh` reruns everything.

The final full run is `pd_flow/final_assembly/contracts/SUMMARY`, and every contract passed.
It ran against `src/` as it was then, which is the RTL of the submission (`ca67175f`) apart from
comment lines. The chip-level power-up proof is in `pd_flow/postsignoff/gl_test/formal/`.

This branch has changed `src/` since `ca67175f`. **On 2026-12-09 every contract was rerun on
this branch's RTL, together with the chip-level proof.** The runs used a worktree of
`physical-design` with this branch's `src/` copied in. Every gating item passes:

| File | Change since `ca67175f` | Rerun result |
|---|---|---|
| `ripple_add.v` | the final carry `c[N]` is no longer declared or computed (it was never used) | 68 items, all ok |
| `max_reg.v` | comments only | 17 items, all ok |
| `mac_unit.v` | comments, a reformatted `if`/`else` for S, and one unused-signal wire removed | 30 items, all ok. Also passes with this branch's `ripple_add.v` linked in. |
| `divider.v` | none | same result as the submission run. The result proof `a_comp` is on the golden, and this file is proven equivalent to it (`seq_eq`); see [divider/tb_divider.md](divider/tb_divider.md). |
| `exp_lut.v` | `REGISTERED` parameter removed, with ports `clk`, `rst_n`, `start` and `done`; the block is now combinational only | run through a test-only wrapper that adds back the old ports: EQY against the golden (REGISTERED = 0) **proven**, edge/spot pass. The REGISTERED = 1 items no longer apply. |
| `attention_controller.sv` | the `exp_lut` instance uses the new ports, and the dead `exp_done` wire is removed | same result as the submission run. Sequential equivalence with the golden (`seq_eq`) is proven at P = 8, 4 and 2, so the internal proofs and covers carry over. |
| `project.v` | none | chip-level power-up proof: `w3k`, `proto c` and `proto m` proven, every negative control failing as expected |

Two small `src/` edits were needed for the rerun, because the contracts' lint is strict. Neither
one changes behaviour:

- `max_reg.v`: a newline at the end of the file. Without it, Verilator reports EOFNEWLINE.
- `attention_controller.sv`: the wire `exp_done` was removed. It was undriven and unused after
  the `exp_lut` ports were removed, and Verilator reported it as UNDRIVEN.

After these edits the CI tests were rerun as CI runs them, with Icarus: the top test, the three
block tests, the divider and the controller all pass, as does `pytest python/`.

## Coverage

Code and functional coverage of every testbench are measured by
[coverage/run_coverage.sh](coverage/README.md). The method, the bin definitions and all results
are in [coverage/README.md](coverage/README.md). Each testbench's document has its own numbers
and explains every miss.

The behavioural freeze suite (`test/freeze/`, formal pin-level equivalence with `ca67175f`)
lives on branch `code-refactor` and is not on this branch.
