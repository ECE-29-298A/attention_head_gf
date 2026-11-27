# Independent verification of the gate-level test fix (phase 1, verifier of agent B)

Written by the orchestrator from the verifier's hand-back (the harness blocks agents from writing report
files). The verifier worked in its own context: it wrote stage 1 (`stage1.txt`) before reading the author's
patch. The orchestrator's own checks are in the last section.

Labels: **[PROVED]** a solver result the verifier ran, **[OBSERVED]** a simulation sample, **[INFERRED]** its
reasoning.

## Verdict: APPROVE WITH CHANGES
1. **Land `gl_test_v2.patch` instead of `../gl_test/gl_test.patch`.** The difference is `gl_test_v2_delta.patch`:
   - A module flag `POWERED_UP` makes `power_up()` set random values only on its first call (the first
     test). Later calls add no values, so any X flop fails the existing `assert not unknown`.
   - Why: the author's `power_up` replaced any X flop at every test start, not only at power-up. With an X put
     on `core.mac.M[5]` before test 2, the author's patch logged "power-up: 1 of 314 … set at random" and
     passed 3/3, so the X was hidden. With v2, test 2 fails with "X left in 1 flops … ['_2041_']". HEAD's test
     would have carried that X to the pins, so the author's version was a small weakening. The author's
     docstring already said "Later tests keep the state the previous one left"; v2 makes the code do that.
   - Docstring: "carried to the netlist" becomes "carried to the shipped netlist".
   - Passing runs do not change: tests 2 and 3 find no X flop in any passing run.
2. **Use the corrected report wording** in `proposed_report_wording.txt` (reasons in section C).

## Stage 1: the verifier's own analysis, before reading the patch
- **The X.** CI reproduced exactly: 3 fails and 1 skip at 31, 62 and 93 ns on both netlists.
  - Baseline/CI netlist: line 112 fails on `uio_out[3]`. Final netlist: line 104 fails on `uio_oe[1]`.
  - Cause: the clock starts high, and the UDP flop does not capture on the X-to-1 step at t = 0. So
    `cs_sync[2]` gets only 2 captures. At 25 ns reset is released and the first frame drops CS# in the same
    step. At 30 ns, start = 1 & ~x = x, so state, `spi_sck` and `pos` go X.
  - This is a real power-up dependence: a power-up 0 in `cs_sync[2]` gives a false start, a 1 does not.
  - Tests 2 and 3 inherit `cs_sync[2]` = 0 from the CS# low the aborted test left: a real false CS# rise.
- **Edge counts.** The documented reset is 3 clk with CS# high.

  | Run | Real 0-to-1 edges in reset | Notes |
  |---|---|---|
  | GL test 1 | 2 | plus the non-capturing X-to-1 step |
  | GL tests 2, 3 | 2 | |
  | RTL test 1 | 3 captures | behavioural flops do capture on the X-to-1 step |
  | RTL tests 2, 3 | 2 | passes only because `cs_sync` is already 111 |
  | `abort()` | 3 | |

  With a behavioural power-up model and HEAD's reset: all Q = 0 passes through a false start into RESTART with
  config 0; all Q = 1 passes; random seed 1 fails on the baseline at 248 µs, from a false start with config
  001111010.
- **A 3-edge reset with the stock UDP still fails**, on 4-state artefacts **[PROVED]** (Yosys SAT check that
  leaves every X bit free; `logs/stage1/cone_proof/`):
  - Final, 41 ns: the D input of `spi_sck` is constant 0 over 272 X bits.
  - Baseline, 1361 ns: the D input of `pos[0]` is constant 0 over 262 X bits.
  - Control: the D input of `pos[3]` gives DEPENDS, so the check does find real dependences.
  - `uio_out[1]` really depends on power-up, but only while undriven, so it is a don't-care.
- **Options.** Legitimate: the documented 3-edge reset (necessary); 0/1 power-up values (a sample only); a
  two-copy formal proof plus EQY (complete within its assumptions); Verilator. Not legitimate: tolerating X, a
  longer reset, netlist or RTL edits, presenting zero-init as a power-up proof.

## A. The patch (`stage2_patch_and_wording.txt`)
- **Behaviour diff.** Only `start_harness` changes; `power_up` and `gate_flops` are added; the pin checks are
  unchanged. RTL run: 3 pass, 1 skip, every test end time +10 ns (708180, 931760, 1644800 ns).
- **The deposit acts as a power-up state [OBSERVED].**
  - At 5.9 ns, after the 5 ns deposit: 0 X in Q, D and IQ1, and Q == !IQ1 for all 314 (final) and 329
    (baseline) flops.
  - At edges 1 to 8 (seed 1) and edges 1 to 4 (all 38 seeds), every flop's Q after the edge equals its D
    before it: 0 mismatches. 126 flops (final) and 135 (baseline) have a D that depends on their own Q; these
    capture correctly too.
  - Every CLK pin comes from `clk` through non-inverting clock buffers only: no clock gating, every flop
    clocked every cycle.
  - The only flop cells are dffq_1/2 (final) and dffq_1/2/4 (baseline). `gate_flops` fails closed on
    dff/sdff/lat/icg names.
  - 2788 later mismatches per run, the same in every seed, all on `sck_sync[0]`/`cs_sync[0]`: the host's
    edge-aligned profile changes the pin in the same time step as the clock edge. An input race on the
    synchronizers by design, not a deposit problem.
- **Injected X** (`logs/inject/`): skipping the deposit on `cs_sync[2]` fires the assertion at 6 ns; an X put
  on `spi_sck` mid-run fails the next pin check at 50011 ns; an X left at a later test start is masked by the
  author's patch and caught by v2 (the finding above).
- **Reset edges.** Every reset (start and abort, 8 per run) in RTL, all GL seeds and the v2 runs has exactly
  3 0-to-1 edges with `rst_n` low and CS# high.
- **Seeds** (`logs/seeds/seeds_table.txt`): final seeds 1 to 30 and baseline seeds 101 to 108: 38 of 38 give
  3 pass, 0 fail, 1 skip. The protocol monitor shows no violation of the formal assumptions A1, A2, H1 in any
  run (35 accepted starts, 11 of them continue starts, 0 X samples).
- **Mutants** (`logs/mutants/`): 20 single-cell edits of the shipped netlist: 18 at random sites, 3 per block
  (SPI target, controller, MAC, max register, exp table, divider), plus 2 targeted (the start decode; the
  `spi_sck` reset removed).
  - The chip EQY fails on all 20, so none is equivalent to the shipped netlist.
  - The patched test with seed 1 kills 20 of 20, each by a protocol or result assertion.
  - The no-reset `spi_sck` mutant (m19) is killed only by seeds 1 and 5, and passes seeds 2, 3, 4 and 6. A
    power-up fault is caught by this test only for some power-up samples.
- **CI replay** (cocotb 2.1.0, Icarus 13.0, CI's steps; `logs/ci_replay/`):

  | Test | Netlist | Result |
  |---|---|---|
  | HEAD | CI (18497563) | 3 fails at 31 ns, line 112, matching CI |
  | author's patch | CI | 3 pass, 1 skip |
  | author's patch | final | 3 pass, 1 skip |
  | v2 | CI | 3 pass, 1 skip |

## B. The formal argument (`stage2_formal_eqy.txt`)
- **Re-run.** `../gl_test/formal/run_formal.sh` took 26 s; its SUMMARY and `inputs.sha256` are identical to
  the author's (`logs/formal_rerun/`).
- **Hashes.** The proven RTL equals HEAD's `src/` and the EQY inputs.
- **Independence of the two copies.** No init and no formal cells in either copy; no `setundef`.
  **[PROVED]** the model has 668 flop bits = 2 × 314 + 40 harness bits, so no flop is shared. The verifier's
  cover `c_indep` is reached at step 0 with every tapped state bit different between the copies.
- **Assumptions.** Only three `assume` statements; all lemmas are `assert`.
  - A1: the first 3 edges have `rst_n` low and CS# high (documented; constrains only the power-up reset).
  - A2: a start comes only after 9 config shifts (documented).
  - H1 (task m only): a continue start needs a run since the last reset (derived from two doc sentences).
  - The simulation monitor found the test's stimulus satisfies all three in every run.
- **The verifier's own checks.**
  - **[PROVED]** Non-vacuity: cover `c_diff` is reached at step 22. At an accepted start the ring, M, L, q and
    dq registers differ in every bit and `pos` differs, so equal pins do not come from equal states.
  - Without A1 the proof fails at step 1; with A1 for only 2 edges it fails at step 3.
  - Without H1 the induction fails (UNKNOWN). A depth-44 BMC without H1 passes, which is uninformative.
  - RTL mutants:

    | Mutant | Result |
    |---|---|
    | `spi_sck` not reset | killed at step 1 |
    | synchronizers frozen during reset | killed at step 3 to 4 |
    | 4th CS# stage | killed (BMC step 4) |
    | token not cleared at start | not proven (UNKNOWN), no counterexample in a depth-44 BMC (463 s) |

- **Chip EQY** (re-run with the work directory kept; same result).
  - Matching is by name, one to one, with all 314 netlist flops matched; the gold RTL has exactly 314 flop
    bits. So the name map is a bijection between the two state spaces.
  - One partition: its inputs are only the chip inputs, and all flops are inside it.
  - The real proof is the depth-1 induction step ("Induction step proven: SUCCESS!"): from any common,
    name-matched state, next state and outputs are equal. The RTL has no X source, so this is exact equality.
  - **[INFERRED]** composition: the shipped netlist's pins under A1, A2, H1 do not depend on the power-up
    state.
  - Limits: this holds for the shipped netlist only (`nl.v`, logic-identical to `pnl.v` 224cfa67). It uses
    the PDK combinational models with liberty flops, not the UDPs.

## C. The author's proposed report wording, sentence by sentence

| Sentence | Verdict |
|---|---|
| "fails at 31 ns (final `uio_oe[1]`; baseline/CI `uio_out[3]`)" | Correct |
| "2 rising clock edges, not the documented 3" | Correct |
| "a stale CS# synchronizer fakes a start" | Imprecise: in test 1 the edge-detect flop is X, so the start decision is X (a false start only for power-up 0); tests 2 and 3 do take a real false start |
| "random-init failures are the same false start" | Consistent with the verifier's one sample; the author's `wc_ref2` runs were not re-run |
| "zero-init passes only because that start equals the first query" | Confirmed on the final netlist |
| "3 pass, 1 skip on final, baseline and CI netlists" | Correct as samples, but baseline and CI are the same file (18497563) |
| "mutants fail" | Overstated: the author's own 2-edge control passes with a random power-up, and m19 passes 4 of 6 seeds |
| "two src/ copies … equal pins under the documented protocol" | Correct |
| "chip EQY carries it to the netlist" | Correct only for the shipped netlist, not baseline/CI (older RTL) |
| "passes (test/top carries the GL fix)" | Fine for the top test; the verifier did not re-run the other project tests |

## Not verified by the verifier
- A real GitHub CI run (no push allowed), and the netlist CI will rebuild from HEAD on x86-64. The replay ran
  on macOS arm64 with Python 3.12; CI uses 3.11.
- The author's `wc_ref2` failures (one random-init failure sample of its own only).
- That H1 is actually needed (no counterexample within reach of BMC), and whether the token-not-cleared RTL
  mutant really changes the pins (none within 44 steps).
- The other project regressions (only the top test was re-run).
- `real_smollm_head`, which is skipped everywhere.
- Timing and metastability, and the gap between the UDP and liberty flop models, which no check here covers.

## Disagreements with the author (all small)
- The patch's re-randomization at later tests contradicted its own docstring and masked X. Fixed by v2.
- The docstring and report text implied formal coverage of whatever netlist the test runs on; it covers only
  the shipped netlist.
- "mutants fail" overstated the evidence; "baseline and CI" read as two netlists; "fakes a start" was
  imprecise for test 1.
- H1 is a reading of two doc sentences, not a literal protocol rule (it is justified).
- The author's 3-edge, no-init diagnostic runs end in DRDY timeouts at 2 ms; the verifier's end in X at 41 ns
  (final) and 1361 ns (baseline). Not investigated; it does not affect the patch.

## Files
`gl_test_v2.patch`, `gl_test_v2_delta.patch`, `proposed_report_wording.txt`, `stage1.txt`,
`stage2_patch_and_wording.txt`, `stage2_formal_eqy.txt`, `logs/` (`stage1`, `seeds`, `mutants`, `inject`,
`readback`, `ci_replay`, `v2`, `formal_rerun`, `formal_own`, `eqy`) and `tools/`. Scratch: `~/ttharden/glv_*`.

## Orchestrator verification (2026-11-27)
Checked by the orchestrator before the fix landed. Logs in `orchestrator/`.
- **The patch.** `gl_test_v2.patch` passes `git apply --check` on HEAD 70bf335. Applying the author's patch and
  then `gl_test_v2_delta.patch` gives a file byte-identical to applying `gl_test_v2.patch` alone. Against
  HEAD's test it removes two lines (the old docstring line and the `await FallingEdge` of the reset loop) and
  adds 61; no pin check is touched. Patched file: sha256 9db6f7d0….
- **The verifier's evidence, spot-checked.** `logs/seeds/seeds_table.txt` has 38 runs, all 3 pass, 0 fail,
  1 skip. `logs/mutants/RESULTS.txt` has the 20 mutants, all failing with seed 1, and m19 passing seeds 2, 3,
  4 and 6. `logs/inject/patched_carry.log` shows the author's patch setting "1 of 314" flops at test 2 and
  passing; `logs/inject/v2_carry.log` shows v2 failing with "X left in 1 flops".
- **Own gate-level runs** (`run_all.sh`; CI's gl_test steps, PDK UDP models, cocotb 2.1.0, Icarus 13.0,
  `COCOTB_RANDOM_SEED=20261127`, a seed no agent used). Netlist: the powered netlist of the clean rebuild of
  17808ff (224cfa67…, the shipped layout).

  | Test | Netlist | Result |
  |---|---|---|
  | v2 | shipped | 3 pass, 1 skip; "314 of 314 gate-level flops set at random (153 ones)" |
  | HEAD (unpatched) | shipped | 3 fail at 31, 62 and 93 ns (X), as in CI |
  | v2 | own mutant: `_1386_` (mux2_1) with I0 and I1 swapped (`mutant_1386.diff`), not one of the verifier's 20 | 3 fail with wrong results, first at 141,430 ns |

- **Regression** (`run_regress.sh`, `regress/SUMMARY`): `scripts/regress.sh` on the working tree with v2
  applied: 6 of 6 suites pass.
- **CI-like container** (`ci_container/`; `cidiv-ci:2404`: Ubuntu 24.04, Python 3.11.18, iverilog 12.0,
  Verilator 5.020, cocotb 2.1.0): steps 3 to 7 of `test.yaml` on the patched tree all pass; the RTL top test
  gives 3 pass, 1 skip.
- **CI's simulator.** The gate-level job (`tt-gds-action/gl_test@ttgf26c`, `action.yml`) installs Tiny
  Tapeout's iverilog 13.0 build and `test/requirements.txt` (cocotb 2.1.0): the versions of the runs above.
- **Datasheet.** `docs/info.md` already asks for "at least 3 rising `clk` edges with CS# high", so the fixed
  test and the datasheet agree; no doc change is needed.
- **Not verified:** a real CI run (it needs a push, which is the owner's call), and x86-64.
- **Decision.** v2 landed with the verifier's report wording (`pd_flow/REPORT.md`, section 3). The RTL and the
  layout are untouched.
