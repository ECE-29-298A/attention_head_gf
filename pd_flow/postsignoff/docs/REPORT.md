# Datasheet page `docs/info.md` (phase 1, agent C)

Written by the orchestrator from the agent's hand-back (the harness blocked the agent from writing this
file). Items marked "checked" were re-verified by the orchestrator on 2026-11-27.

## Result
- `docs/info.md` is rewritten (151 lines) with the three sections Tiny Tapeout expects. Every factual claim
  is mapped to a source file and line in `SOURCES.md`.
- `tt/tt_tool.py --check-docs --pdk gf180mcuD` in `~/ttharden/doc_check`: "Documentation check passed
  successfully.", exit 0 (checked; the checked file is byte-identical to the repo's). It also passes with
  `--pdk sky130A`, which is what CI's docs action passes.
- Negative control: the template from HEAD gives both "Missing" errors, exit 1, as CI does.
- CI's "Build docs" step also builds a PDF. `--create-pdf` reproduces it locally: exit 0, 4 pages
  (`datasheet.pdf`). Limits: pandoc 3.9 and typst-py 0.15.2, not CI's versions; that `--create-pdf` is the
  command CI runs is inferred from `tt_tool.py`, because the CI log does not show it.

## Orchestrator's fact check (all hold)
- Pins: SCK `ui[0]`, MOSI `ui[1]` (`project.v:61`), CS# `ui[2]`, MISO `uo[0]`, DRDY `uo[1]`; `ui[7:3]` unused;
  the `uio` mapping and the always-driven CS0#, SCK, CS1#, CS2# (`uio_oe` constants).
- Reset: `rst_n && ena` gates the core (`project.v:43`); CS# high for at least 3 clocks in reset
  (`project.v:24-27`).
- Flash: one `0x6B` quad read, command and address on IO0, 8 dummy clocks, SCK = clk/4, high nibble first
  (`attention_controller.sv:4-23`).
- `EXP_TABLE`: all 25 entries equal `exp_lut.v:81-105` and `round(255 * e^(-d/4))`; 0 for d >= 25.
- Worked example, recomputed by hand: W = (199, 255), L = 454, R = (244, 9, -260, -2), frames `0F40 0090
  EFC0 FFE0`; the V bit-plane bytes; the tape addresses; 528 bytes; 19,456 bytes for a full head at N = 16;
  33,792 clocks for a fresh run at N = 16.

## Left for the authors to review
- The flash part (W25Q128JV) and its Quad Enable setting come only from the test model and
  `docs/pin-protocol.md`.
- Nothing in the repo explains how to program the flash or drive SPI from the demo board.
- "About 34,000 clk" and "25 to 32 clk between results" are derived from the RTL, not measured.
- The page is about 3 pages of body text, longer than the 1 to 2 asked for.
- The reset sentence should be revisited after the gate-level test verdict (agent B).
- Optional `info.yaml` change, not applied: `language: "Verilog"` could be `"Verilog, SystemVerilog"`,
  since `attention_controller.sv` is SystemVerilog. `discord` is empty (optional).

## Existing documents that disagree with the RTL (input for the phase-3 audit)
- `docs/controller.md`: `0x03` read, `token_count`, two outputs of two bytes, INT4, `score_mac`/`accum`,
  a `mem_req` memory map. None of it is in the RTL.
- `docs/divider.md`: 23-bit dividend register (RTL: 19-bit `dq`); "out-of-range returns 0" (the chip uses
  `CHECK_INVALID(0)`); 16-bit sum, 8-bit result, 20-cycle latency.
- `docs/blocks.md`: `max_reg` "reset to -1040384" (it has no reset); `score_mac`/`accum` modules; `exp_lut`
  with `M`/`S` ports (RTL takes `D`).
- `docs/integration-report.md`: parallel host bus, `0x03` adapter, 4 components, 11 source files (7).
- `docs/spi-target-plan.md`: status "not implemented"; MOSI synchronised (it is not); about 66k clocks
  (about 34k).
- `docs/pin-protocol.md`: matches the RTL. It suggests rewriting the flash after reset, but the chip keeps
  driving CS0# and SCK during reset, so an in-circuit programmer would fight it.
- `README.md`: still the Tiny Tapeout template.
- Stale source comments: `src/exp_lut.v:32-35`, `src/divider.v:7`, `src/ripple_add.v:2`,
  `python/src/attention_model.py:245-252`.
- `docs/info.md`'s own header comment points at `pd_flow/postsignoff/docs/SOURCES.md`; adjust it on any
  branch that drops `pd_flow/`.
