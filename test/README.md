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

There are two formal suites in this folder. Both run against `src/` as it is.

### Per-module contracts: `formal/`

`formal/<block>/` holds each block's verification contract. These were copied from branch
`physical-design` (`pd_flow/modules/<block>/`) on 2026-12-09, without their old logs and
results:

- `verif/formal/` holds the property harness (`*_props.sv` or `*.vh`) and the SymbiYosys scripts (`*.sby`);
- `verif/SPEC.md` holds the requirements;
- `verif/RTM.md` maps each requirement to the items that check it;
- `verif/run_all.sh` reruns everything (lint, simulations, proofs, equivalence) and writes `results.json`;
- `snapshot/` holds the golden: the RTL the contract was written against. This is the
  pre-optimisation RTL, not `ca67175f`. A candidate must prove equivalent to it.

Run all six from the repo root:

```
test/formal/run_formal.sh                    # all blocks, about 2 min
test/formal/run_formal.sh divider mac_unit   # a subset
```

The script passes each `src/` file to that block's `run_all.sh` as the candidate (`--rtl`) and
writes the results to `test/formal/build/<block>/`, which git ignores. It ends with one line per
block and `== FORMAL PASS` or `== FORMAL FAIL`. A run fails if any gating item fails, and
`results.json` names the item. The candidate for `mac_unit` is `mac_unit.v` plus `ripple_add.v`.
The candidate for `attention_controller` is the controller plus the current `exp_lut.v`. The flow
adds the golden copies of the other blocks, as the final contract run did; each block has its own
contract.

`divider.v` and `attention_controller.sv` are optimised versions of their goldens, with renamed or
merged registers. So EQY (`eqy_rtl_*`) fails on them by design, and equivalence comes from the
sequential miter (`seq_eq_*`). It is strengthened by the lemma files in
`formal/<block>/lemmas/`, which come from `pd_flow/modules/<block>/opt/best/`. Every lemma is
proven together with the equivalence, never assumed. The gating item `equiv_*` passes if either
EQY or `seq_eq` is proven.

`exp_lut.v` no longer has the `REGISTERED` parameter or the `clk`, `rst_n`, `start` and `done`
ports. The chip always used REGISTERED = 0, where `done = start`. So `run_formal.sh` renames the
`src/` module to `exp_lut_core`, puts the test-only wrapper
[formal/exp_lut/verif/compat_wrapper.v](formal/exp_lut/verif/compat_wrapper.v) around it to add
back the old ports, and runs only the REGISTERED = 0 items (`--registered 0`). The
REGISTERED = 1 property proofs no longer apply.

The scripts expect the same tools as the original flow: `yosys`, SymbiYosys (`sby`) and EQY in
`~/.local/bin`, Python at `/usr/local/bin/python3`, `iverilog`, `verilator` and `z3`. Gate-level
mode (`--gate`) also needs the GF180 PDK path set in each `run_all.sh`.

Result on this branch's `src/`, 2026-12-09:

| Block | Gating items | Equivalence with the golden |
|---|---|---|
| `ripple_add` | 68/68 | (property proofs only) |
| `max_reg` | 17/17 | (property proofs only) |
| `exp_lut` | 6/6 (REGISTERED = 0 only) | EQY proven |
| `divider` | 23/23 | `seq_eq` proven at 00 and 11, with lemmas |
| `mac_unit` | 24/24 | EQY and `seq_eq` proven at P = 8, 4, 2 |
| `attention_controller` | 15/15 | `seq_eq` proven at P = 8, 4, 2, with lemmas |

The `divider` and `attention_controller` items match the final contract run on `physical-design`
(`pd_flow/final_assembly/contracts/`) one for one.

The chip-level power-up proof (`pd_flow/postsignoff/gl_test/formal/`) was not copied. It is
still on branch `physical-design`.

### Behavioural freeze: `freeze/`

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
