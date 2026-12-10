# Coverage

This folder measures **code coverage** and **functional coverage** of the RTL testbenches. The
tests themselves are not changed: the same test programs run on Verilator with `--coverage`,
and observer modules are bound into the RTL.

```
test/coverage/run_coverage.sh [outdir]     # default outdir: build/coverage (not in git)
```

It needs Verilator (5.036 or later), cocotb and Python 3, and takes about 5 minutes. It works in
a temporary copy of `src/`, `test/` and `python/`, so nothing in the repo changes. Results go to
`<outdir>/SUMMARY.txt`. The numbers below are from 2026-12-09, on branch `cleaned_up`.

| File | What it does |
|---|---|
| `run_coverage.sh` | runs every testbench with coverage, then prints both reports |
| `run_verilator_tb.py` | divider and controller: the unchanged `run.py` generators, with a `--coverage` build |
| `run_top.py` | `test_top_qspi.py` on Verilator, with a `--coverage` build |
| `code_coverage.py` | line, branch, expression and toggle coverage of `src/` from `coverage.dat` |
| `functional_coverage.py` | hit/total of the cover bins in `monitors/` |
| `python_line_coverage.py` | line coverage of `python/src/attention_model.py` under `pytest python/` |
| `monitors/*.sv` | one observer module per block, attached with `bind`; they only read signals |

## Why Verilator, when CI uses Icarus

Icarus has no coverage. The block tests and the top test are cocotb tests, so they run unchanged
on Verilator. The divider and controller testbenches already run on Verilator. The only build
change is in the temporary copy of `test/blocks/Makefile`: `-Pmac_unit.OUTPUTS=` (Icarus syntax)
becomes `-GOUTPUTS=`, and the monitor files are appended to `VERILOG_SOURCES`. Every test
passes in these runs, as it does in CI.

## Definitions

### Code coverage

Verilator counts these points in `src/` only (the testbench and monitors are excluded). A point is
counted once per instance, and a point is covered if any run hits it:

- **line**: each block of statements;
- **branch**: each arm of each `if`/`case`/`?:`;
- **expression**: each term of each condition (Verilator's `--coverage-expr`);
- **toggle**: each bit of each signal, rising and falling (a bit counts only when it does both).

### Functional coverage

A functional bin is a scenario from the spec that the test must reach. The bins are not new:
they are **the cover points of the formal contracts** (`pd_flow/modules/<block>/verif/formal/`,
branch `physical-design`), which were written from each block's `SPEC.md` and already
reviewed. Each monitor re-implements those covers as SystemVerilog `cover property` statements
on the DUT's ports or internal state, with the same conditions. A bin is hit if any run reaches
it at least once.

Left out on purpose:

- covers that need two DUT copies or a free power-up state (`c_pu_*` in `max_reg` and
  `divider`). A simulation has one copy and a fixed power-up state.
- `c_unspec` (divider, configuration 00). It is the case "a request outside the caller's
  guarantees A1-A4". The controller never makes one, which the controller proof shows.

`exp_lut` is combinational. Its contract has no cover points for the configuration in use, so
its bins come from `SPEC.md` R1-R4:

- each D' from 0 to 24;
- the zero region D' = 25..31;
- out of range (D' ≥ 32 with D < 2^20);
- D[20] set; D[21] set;
- each shift 0..15;
- a round-up; an exact tie; a round-up that carries D' from 31 to 32;
- a cross of shift × D' group, 16 × 26 = 416 bins.

### Formal coverage, for comparison

The formal contracts also report covers: a solver proves each one reachable from the reset
state with free inputs. This is coverage of the design, not of a test. It shows the
proven properties are not vacuous. It is listed beside each block below.

## Results

### Code coverage (all runs pass)

| Testbench | Line | Branch | Expression | Toggle |
|---|---|---|---|---|
| `blocks/test_max_reg.py` | 1/1 (100%) | 2/2 (100%) | 4/4 (100%) | 94/94 (100%) |
| `blocks/test_exp_lut.py` | 27/27 (100%) | 10/10 (100%) | none in the file | 206/210 (98.1%) |
| `blocks/test_mac_unit.py` (with `ripple_add`) | 2/2 (100%) | 20/20 (100%) | 10/10 (100%) | 1166/1178 (99.0%) |
| `divider/tb_divider.sv` | 5/5 (100%) | 24/26 (92.3%) | 16/16 (100%) | 444/444 (100%) |
| `controller/tb_controller.sv`, OUTPUTS = 8 | 42/43 (97.7%) | 83/86 (96.5%) | 55/58 (94.8%) | 2218/2240 (99.0%) |
| `controller/tb_controller.sv`, OUTPUTS = 4 | 42/43 (97.7%) | 83/86 (96.5%) | 53/56 (94.6%) | 2054/2076 (98.9%) |
| `controller/tb_controller.sv`, OUTPUTS = 2 | 42/43 (97.7%) | 83/86 (96.5%) | 51/54 (94.4%) | 1970/1992 (98.9%) |
| `top/test_top_qspi.py` (whole chip) | 43/44 (97.7%) | 85/88 (96.6%) | 59/62 (95.2%) | 2326/2378 (97.8%) |

The controller rows merge three seeds (298, 2026, 16). **Every uncovered code point was
checked by hand.** All of them are unreachable in the configuration the test runs, except
`exp_lut` `D[21]` at block level. The reasons are in each testbench's document. In short:

- tied-off parameters (divider `CHECK_INVALID` arms);
- the `default:` arm of a fully-encoded `case`;
- inputs held constant by the instantiating module, such as the upper bits of a zero-extended
  operand, a carry-in of 0, or the fixed `uio_oe` pins.

### Functional coverage (simulation)

| Testbench | Block | Bins hit | Not hit |
|---|---|---|---|
| `test_max_reg.py` | `max_reg` | 12/21 (57.1%) | 5 bins need the 22-bit extremes (outside the score range); 0 vs −1 pairs; `c_first_equal`; `c_preload_update` |
| `test_exp_lut.py` | `exp_lut` | 47/48 (97.9%); cross 416/416 (100%) | `c_d21` |
| `test_mac_unit.py` | `mac_unit` | 12/18 (66.7%) | control combinations the controller never drives; out-of-INT8-range S; `c_L_wrap` (L ≤ 16·255 = 4080) |
| | `ripple_add`, S adder | 11/16 (68.8%) | particular operand pairs |
| | `ripple_add`, L adder | 6/16 (37.5%) | most need `b[11:8] ≠ 0` or `cin = 1`, both tied off |
| `tb_divider.sv` | `divider` (config 11) | 12/13 (92.3%) | `c_shift_busy` (the test never shifts mid-division) |
| `tb_controller.sv` (OUTPUTS 8, 4, 2) | `attention_controller` | 28/30 (93.3%) | `c_rst_restart`, `c_rst_ds` |
| | chip-level covers | 2/2 (100%) | |
| | `divider` (config 00) | 6/11 (54.5%) | protocol bins the controller never makes; `c_max` out of range |
| | `mac_unit` | 12/18 (66.7%) | as at block level |
| | `max_reg` | 14/21 (66.7%) | extremes; `c_preload_update` |
| | `ripple_add` S / L | 13/16 / 3–4 of 16 | as above |
| | `exp_lut` | 46/48; cross 335–338/416 | shifts 1 and 2 not used by the vectors |
| `test_top_qspi.py` | `attention_controller` | 25/30 (83.3%) | resets in RESTART, VALUE, DIV_START, DIV_WAIT, OUTPUT |
| | chip-level covers | 2/2 (100%) | |
| | `divider` (config 00) | 5/11 (45.5%) | as in the controller test, plus `c_tie_neg` |
| | `mac_unit` / `max_reg` | 12/18 / 14/21 | as in the controller test |
| | `ripple_add` S / L | 13/16 / 5/16 | as above |
| | `exp_lut` | 48/48; cross 171/416 | |
| `pytest python/` | `attention_model.py` (line coverage) | 119/127 (93.7%) | `signed8` and `float_attention`, never called anywhere |

At controller and top level, the datapath bins are lower than at block level. This is expected:
the controller drives each block only in legal sequences, and some bins need an illegal one, such
as a start while the divider is busy or a load during accumulate mode. Others are outside the
value range a real run can produce. **Every contract cover that simulation misses is reached
by the formal cover runs, from free inputs.** The `exp_lut` bins are combinational and are
counted on every clock. At controller and top level that includes pass-1 cycles, where W is not
used, so for `exp_lut` the block-level figure is the one to rely on.

The Python line coverage is measured separately: `python3 test/coverage/python_line_coverage.py`
(standard library only).

### Formal cover coverage (contract runs on this branch's RTL)

| Block | Covers reached |
|---|---|
| `ripple_add` | 16/16 at each N = 1, 4, 8, 12, 22, 32 |
| `max_reg` | 23/23 |
| `mac_unit` | 18/18 at P = 2, 4, 8 |
| `divider` | 14/14 (config 00), 15/15 (config 11) |
| `attention_controller` | 30/30, run on the golden. This branch's file is proven sequentially equivalent to it (`seq_eq_P`), so the result carries over |
| chip (two-copy power-up) | `c_cmd`, `c_cont` reached |
| `exp_lut` | none defined for the combinational configuration |
