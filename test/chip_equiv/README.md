# Chip equivalence: gate-level netlist vs RTL

This folder checks that a post-route netlist of the whole tile does exactly what the RTL in `src/` does. It
compares the netlist that LibreLane writes (`runs/wokwi/final/nl/tt_um_attention_head_gf.nl.v`), not a
simulation of it.

It was copied from branch `physical-design` on 2026-12-09. The signoffs ran these same checks there:

| File here | Came from (`physical-design`) |
|---|---|
| `run_chip_equiv.sh` | `pd_flow/final_assembly/eqy_chip/run_chip_equiv.sh` (method unchanged; paths changed, tools and PDK path can be overridden) |
| `extract_cells.py` | `pd_flow/modules/attention_controller/verif/gate/extract_cells.py` (unchanged) |
| `clk_cone_check.py` | `pd_flow/postsignoff/integration/clk_cone_check.py` (unchanged) |
| `run_all.sh` | new: the equivalence, negative-control and clock steps of `pd_flow/postsignoff/integration/final_signoff.sh` |
| `evidence/signoff_7026faf/` | `pd_flow/postsignoff/integration/signoff_7026faf/eqy_chip*` (unchanged) |

## Run

```
test/chip_equiv/run_all.sh [run_dir] [rtl_dir]     # about 35 s
```

- `run_dir` is the harden's run directory, the folder that contains `final/nl/`. The default is `$CHIP_RUN`, or
  else `~/ttharden/orch_7026faf_arm64/runs/wokwi`, the accepted final harden (netlist sha256 `faee9843…`).
- `rtl_dir` defaults to `src/`.
- Results go to `test/chip_equiv/build/`, which git ignores. The run ends with `== CHIP EQUIV PASS` or
  `== CHIP EQUIV FAIL`, and the exit code is 0 only on PASS.
- Tools: `yosys`, `eqy`, `verilator` (for `verilator -E` on the cell models) and Python 3. The GF180
  standard-cell library is taken from `$PDKSC`. The default is the ciel install under `~/ttsetup/pdk`.

## What it checks

1. **Equivalence** (`run_chip_equiv.sh`).
   - The gate side is the netlist without its filler, endcap and tap cells. The combinational cells come from the
     GF180 Verilog models, and the flops from the liberty file.
   - The gold side is the RTL top built from the seven `src/` files.
   - EQY matches every port and every register bit by name, then proves with SAT (depth 1) that every
     next-state function and every output is equal from **any** common state. That makes it an unbounded proof
     that needs no reset and covers power-up.
   - It fails closed: any init value fails the run, and so does any netlist flop that is not matched.
2. **Negative control.** The same run with the inputs of one `mux2_1` swapped in the netlist. It must end as an
   equivalence failure (`eqy_rc=2`), not as a crash.
3. **Clock connectivity** (`clk_cone_check.py`). The equivalence does not check which net clocks each flop.
   This check covers that: every flop is a plain rising-edge `dffq` clocked from `clk` through buffers only. The
   flop count must equal the count the equivalence matched.

This is not part of CI. CI's `gds.yaml` only simulates the gate-level netlist (`gl_test`).

## Results

| Run | RTL | Netlist | Equivalence | Negative control | Clock check |
|---|---|---|---|---|---|
| `evidence/signoff_7026faf/` (2026-11-27, final signoff) | `src/` at 7026faf (the submitted RTL) | `faee9843…` | PASS, 314 of 314 flops matched | FAIL, as required | not run at that commit (added in phase 3) |
| `evidence/cleaned_up_72399a39/` (2026-12-09) | `src/` on `cleaned_up` at 72399a39 (refactored; every file except `divider.v` differs) | `faee9843…` | PASS, 314 of 314 flops matched | FAIL, as required | PASS, 314 flops, 3 buffer levels |

The run on `cleaned_up` matched exactly the same names as the signoff run: `chip.eqy`, `matched.ids` and
`netlist_flops.txt` are byte-identical. So the shipped netlist is proven equivalent to this branch's RTL
directly, not only through the freeze suite's RTL-to-RTL proof.

Rerun `run_all.sh` after every RTL edit. If a refactor renames a register, the netlist name no longer matches
and the run fails with unmatched flops. That is a failure of the check, not proof that the behaviour changed.
In that case, use the freeze suite (`test/freeze/`) to show that behaviour is unchanged.
