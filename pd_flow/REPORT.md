# MASTER_WORKFLOW: consolidated report (`tt_um_attention_head_gf`, GF180)

Date: 2026-11-26. Branch: `physical-design`.
- **Objective:** area only.
- **Constraints:**
  - cap = 0 (D13);
  - KLayout DRC clean (D14);
  - slew and fanout inside the D2 band. D15 (zero slew) is deferred by the user.
  - setup and hold >= 0 at all 9 corners.

Run roots are under `/Users/samuelzhang/ttharden/`. The final assembly lead wrote this report. The orchestrator checked
it against the raw run and saved it.

## 1. Result

| | Std-cell µm² | vs baseline | slew/cap/fanout | setup / hold min (ns) | DRC/LVS/antenna |
|---|---:|---:|---|---|---|
| Baseline (`baseline_h0`) | 46,819.2 | | 381/1/11 | +41.79 / +0.109 | 0/0/0 |
| **Final** (`attention_head_gf/runs/wokwi`) | **43,295.9** | **−3,523.3 (−7.53%)** | **124/0/0** | **+39.53 / +0.099** | 0/0/0 |

- **Final run = wc_cap_f = fa_ref:** the metrics, netlists and DEF are identical, and so is the GDS geometry
  (KLayout LayoutDiff).
- **GDS sha256:** `12ee642719401622a3daf7366aacb57ec87ca87741cfa9854143be55b2788682`.

**Area by class, baseline → final:**

| Class | Baseline µm² | Final µm² |
|---|---:|---:|
| Flops | 21,001.5 (329) | 20,002.7 (314) |
| Logic | 20,237.5 | 18,639.4 |
| Inverters | 763.9 | 663.0 |
| Synthesis buffers | 105.4 | 131.7 |
| Repair buffers | 1,154.7 (49) | 1,005.4 (43) |
| Clock buffers | 1,352.2 | 785.9 |
| Clock inverters | 175.6 | 39.5 |
| Taps / endcaps / ties | 1,527.9 / 342.5 / 158.1 | unchanged |

Utilization: 90.09% → 83.31%.

**Per corner** (cap and fanout are 0 at every corner):

| Corner | Setup (ns) | Hold (ns) | Slew count |
|---|---:|---:|---:|
| nom_tt | 70.642 | 0.407 | 0 |
| nom_ss | 40.754 | 1.122 | 111 |
| nom_ff | 75.887 | 0.107 | 0 |
| min_tt | 71.151 | 0.418 | 0 |
| min_ss | 41.745 | 1.144 | 87 |
| min_ff | 76.020 | 0.113 | 0 |
| max_tt | 70.022 | 0.394 | 0 |
| max_ss | 39.532 | 1.097 | 124 |
| max_ff | 75.728 | 0.099 | 0 |

- **Worst slew:** 4.63 ns at `_1029_/ZN`, against a 3.0 ns limit. Mid-PnR STA shows 0 slew violations; the violations
  appear only with the signoff RCX parasitics.

**Physical checks:**
- Route DRC 0, Magic DRC 0, illegal overlap 0.
- LVS: all counts 0.
- Antenna: 0 nets and 0 pins.
- Power-grid violations 0. Disconnected pins 9, none critical; the baseline also has 9.
- **KLayout DRC (D14) on the final GDS**, TT e8daeda deck, orchestrator rerun: main 0, antenna 0; the main run executed 743 rules (734 distinct names) in 163 decks.
  The full audit is in `drc_klayout/REPORT.md`; it covers the TT and PDK decks and the negative control on the
  geometry-identical wc_cap_f GDS.
- **TT precheck:** 12/12 pass (`final_assembly/signoff/tt_precheck/`).
- **`tt_tool`:**
  - Pass: print-stats, print-warnings, print-top-module, create-tt-submission.
  - Fail: check-docs, because `docs/info.md` lacks "How it works" and "How to test". This failure was already present.

**Power** (diagnostic only): 2.918 mW against 3.050 mW at baseline. IR drop 47.8 µV.

## 2. Contribution of each step (signoff hardens)

| Step | What changed | Run | µm² | Δ | slew/cap/fanout | setup / hold |
|---|---|---|---:|---:|---|---|
| Baseline | original | `baseline_h0` | 46,819.2 | | 381/1/11 | 41.79 / 0.109 |
| F1 | repair/CTS dont-use, slew pct 0, clkbuf_4 sinks | `fx_h2_k6` | 45,475.8 | −1,343.4 | 281/2/6 | 41.79 / 0.058 |
| F2 | mux2_1 allowed | `md_x0_full` | 44,911.6 | −564.2 | 242/1/0 | 43.16 / 0.007 |
| c06 | divider: 57 → 50 flops | `wc_ref` | 44,777.7 | −133.9 | 195/1/7 | 45.20 / 0.105 |
| c09 | mac_unit | `wc_ref2` | 43,429.8 | −1,347.9 | 146/1/0 | 39.42 / 0.081 |
| a11 | controller: binary FSM, −8 flops | `wc_ref4` | 43,151.0 | −278.8 | 148/2/0 | 39.36 / 0.094 |
| F3 | fanout 16, max wire length 300 (cap → 0) | `wc_cap_f` | 43,295.9 | +144.9 | 124/0/0 | 39.53 / 0.099 |
| Placement | whole-chip replay on fa_ref | `wc_work/fin_*` | 43,295.9 | 0 | – | – |
| Final | repo `src/` | `attention_head_gf` | 43,295.9 | 0 | 124/0/0 | 39.53 / 0.099 |

- **Totals:** the flow config (F1 + F2) saves −1,907.6 and the RTL changes save −1,760.6. F3 adds +144.9.
- The earlier tetris winner ga1 (`wc_ga1`, 43,394.7) was built on wc_ref2 and is superseded.

## 3. Verification

**Contracts on the shipped `src/` files.** Every contract file was checked against its `CONTRACT.sha256` first, and
all six report all_ok (`final_assembly/contracts/SUMMARY`):

| Module | Contract hash | Result |
|---|---|---|
| divider c06 | `549f089fd92465c1`, lemmas `20908a91` | seq_eq_00/11 proven, gating 23/23 |
| mac_unit c09 | `0ada467d86d5ee15` | eqy_rtl and seq_eq at 8/4/2 proven, gating 24/24 |
| controller a11 | `94a164f7abf7d66f`, lemmas `bebeb389` | seq_eq_8/4/2 and fv_top_8 proven, gating 15/15 |
| ripple_add | `b879560878477abf` | 68/68 |
| max_reg | `6d7f5b5ff9a94fc9` | 17/17 |
| exp_lut | `d01fc4b8eb4f0492` | gating 16/16 |

- **ripple_add contract:** it still has its frozen exhaustive items (N ≤ 12). That module was not changed, so D9's
  amendment was never applied to it.
- **Full-chip equivalence:** see `FINAL_EQUIVALENCE.md`.
  - Chip EQY (`final_assembly/eqy_chip/`) proves the shipped post-route netlist equivalent to the `src/` RTL top:
    **PASS**, 314/314 flops matched.
  - Negative control: one mux2_1 has its inputs swapped, and the check **FAILS** as it should.
  - LVS 0.
- **Regression:** every project test passes. Two tests changed after signoff: `test/divider` (its end-of-file
  check; section 9) and `test/top` (the gate-level fix below). Verilator lint is clean; `-Wall` shows the same
  3 style warnings as the golden.
- **Gate-level smoke (TT GL test, PDK UDP models)** (corrected 2026-11-27; `postsignoff/gl_test/`,
  `postsignoff/gl_verify/`):
  - The test as it was at signoff fails at 31 ns (final: `uio_oe[1]`; baseline, which is also the CI artifact:
    `uio_out[3]`). Its reset gave 2 rising clock edges, not the documented 3: the clock starts high, and the UDP
    flops ignore that first X-to-1 step. The CS# edge-detect flop keeps its power-up value, so the start
    decision is X; a 0 there is a false start. Tests 2 and 3 take a real false start from the CS# low that
    test 1 left.
  - The random-init failures reported here before ("a pre-reset SCK pulse, which is golden behaviour") are this
    false start after reset, not golden behaviour. Zero-init passes only because its false start (config 0)
    equals the first query.
  - Fixed test (3 real edges; a random 0 or 1, set once, for each flop the UDP leaves X): 3 pass, 1 skip on the
    final netlist and on the baseline netlist. Each run samples one power-up state (`COCOTB_RANDOM_SEED`).
  - Single-gate netlist mutants fail. A power-up fault fails only for some power-up states (the 2-edge reset; a
    missing `spi_sck` reset), so power-up is covered by the formal check, not by this test.
  - Formal: two copies of `src/` from any power-up states give equal pins when three conditions hold (the
    documented protocol): the first 3 edges have `rst_n` low with CS# high, every start follows a config frame,
    and a continue run follows a run since the last reset. The chip EQY carries this to the shipped netlist. It
    does not cover the baseline netlist, which is built from older RTL.

## 4. Placement: not accepted
- **Reference:** `fa_ref`, equal to wc_cap_f. Records: `chip_tetris/PLAN.md` and `logs/replay_fin*`.
- **Results:**
  - The r32 reproduction gives 43,295.9.
  - The tool's final flop set gives +4.4.
  - The CTS search's best clock tree is 825.4 µm², the reference's own.
  - The 12 anneals give 43,295.9 or 43,300.3. All have cap 0, timing >= 0, DRC and antenna 0, and slew 77 to 115.
  - **None is smaller, so the tool placement ships.**
- **Why:** with F3's fanout of 16, 314 flops need at least 20 clock-tree leaves, and the reference tree is already
  at that bound. Repair and sizing are fixed after step 32 (r32).
- **Packing:** 82.0% to 83.1% with constant area, so it has converged (D8c).

## 5. Rejected, and why
- **Clock gating:**
  - g2: `wc_ref3`, 44,446.2 (+1,016.4).
  - g1: `wc_ref3g1`, 44,327.7 (+897.9).
  - The loss comes from the extra CTS trees, and D12 rules clock gating out anyway.
- **Per-region placement:**
  - A P2: 45,467.0, with slew 386, which is over the band.
  - B p1: 45,467.0.
  - B p2: 45,585.5.
  - D11 replaced them with whole-chip placement.
- **Datapath cluster `xpk20_s1`:** −4.4 on x0. It is netlist-specific and superseded.
- **Placement structures:** bit slices +59, ring array +17.6, hinge targets +40 and +70.
- **FIRM handoff at step 17:** +61.5 to +74.7.
- **exp_lut:** best −8.7 in context, which is noise. **max_reg c10:** +254.7.
- **ripple_add:**
  - c01: +1,192 in the shipped flow.
  - The custom block costs slack with no area gain.
- **Kept synthesis boundaries:** +463 to +1,019 each.
- **x3 hold alternative:** not needed.
- **Other zero-cap configs:** each still had 1 or 2 cap violations.
- **Upsizing for cap:** ineffective, because the 0.2 pF limit is design-wide.

## 6. Waivers and assumptions
- **Slew:** 124 violations at ss, inside the D2 band. D15 is deferred.
- **Cap and fanout:** 0; no waiver.
- **T1:** every run has some token with W >= 1. A2 and A4 for the divider depend on it.
- **H1:** a continue run is legal only right after a completed run, with no reset in between.
- **Unreset registers:** equivalence holds from the first reset on. MISO is compared only once a fresh divider
  result exists.

## 7. Open risks and housekeeping
- **Slew at ss:** worst 4.63 ns against the 3.0 ns limit. The D15 fix will cost area and requires re-running the
  placement replay.
- **Hold margin:** +0.099 ns at max_ff.
- **Pre-existing failures:** the TT GL test and `--check-docs` failed at signoff, as they did before. Both are
  fixed since (section 9).
- **Mirror provenance:** the mirror's `commit_id.json` is stale (03de4ac); its content is the repo's `src/`.
- **Commit history:** the accepted `src/` RTL and `config.json` changes landed in commit 2488a75, which is labelled
  as a docs commit. That commit used `git commit -a` by mistake. Its content is the verified final content; only
  its message is wrong. `src/pnr_exclude_md.cells` is committed together with this report.
- **Replay tooling:**
  - `replay.py` needs `baseline/<ref>_area_classes.json` to exist before it runs.
  - The `compare.py` gate still allows cap up to 2. Cap = 0 was checked separately for every candidate.

## 8. Review page
`review_artifacts/final_chip.html`, from spec `review_artifacts/specs/final_chip.json`. Baseline
`~/ttharden/baseline_h0`; run: the final signoff.

## 9. Post-signoff addendum (2026-11-27)
A two-agent review of every log of the final run found no layout defect. It found the items below, outside the
layout. Each has its own report under `postsignoff/`. Sections 1 to 8 are left as written on 2026-11-26; where
this section differs, this section is current. The layout is the one signed off above: every build named here
has the same netlist, DEF and GDS geometry (timestamp-free GDS hash `8bfc0042...`).

- **Checkers that could not fail** (`postsignoff/flow_gate/`): the flow warned, but did not fail, on max-cap
  violations and on setup violations at the slow corners. `src/config.json` now sets
  `MAX_CAP_VIOLATION_CORNERS` and `SETUP_VIOLATION_CORNERS` to every corner. `scripts/signoff_gate.py` is the
  acceptance gate for a run; it also binds a TT precheck result to the run's GDS.
- **KLayout DRC in the flow** (`postsignoff/klayout_drc/`, user request): the harden now runs TT's precheck
  DRC (TT's deck, vendored in `src/klayout_drc/`, and TT's two commands) and fails on any violation. Its
  result on this layout is the precheck's: 0 violations in 739 + 24 rule categories.
- **CI build of this design** (`postsignoff/ci_parity/`): CI's amd64 image, run under emulation, reproduces
  CI's baseline build bit for bit and builds this design to the signed-off layout. A real CI run needs a push.
- **Recorded commit** (`postsignoff/provenance/`): section 7's "mirror provenance" item is fixed by
  `scripts/mirror_sync.sh`; a build made with it records the commit it was built from.
- **CI `test` workflow** (`postsignoff/ci_test/`): the divider step failed in CI on a Verilator version
  difference in `$fscanf`, after every vector had passed. The test now checks the exact vector count and a
  hash of every field.
- **Datasheet** (`postsignoff/docs/`): `docs/info.md` is written from the RTL; `--check-docs` passes, so the
  failure listed in section 1 is gone.
- **Gate-level test** (`postsignoff/gl_test/`, `postsignoff/gl_verify/`): the 31 ns failure was a fault of the
  test (a 2-edge reset) plus X pessimism of the 4-state simulation, not a chip defect. The test is fixed and
  the fix independently verified; section 3's gate-level bullets are rewritten accordingly. The chip is
  unchanged.
- **Still open:** slew at the slow corners (D15), now being worked as phase 2 of `POSTSIGNOFF_PLAN.md`.
