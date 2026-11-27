# TT gate-level test failure at 31 ns (phase 1, agent B)

Written by the orchestrator from the agent's hand-back (the harness blocked the agent from writing this
file). The fix was then checked by an independent verifier (`../gl_verify/REPORT.md`), which approved it
with changes. **What landed is the verifier's `../gl_verify/gl_test_v2.patch`**, not `gl_test.patch` here; the
difference is one guard (`../gl_verify/gl_test_v2_delta.patch`). Where the verifier corrected a statement
below, the correction is marked.

## 1. Root cause
**The 31 ns failure is a test fault: the test breaks the documented reset.** The docs require `rst_n` low
with CS# high for 3 clk. HEAD's `start_harness` waited 3 falling edges, but the clock starts high, so the
flops got only 2 rising edges (10 and 20 ns).
- The PDK flop model (a UDP) ignores the X-to-1 step at t = 0. Behavioural RTL clocks on it, so RTL got 3
  edges in test 1 and passed.
- Later tests restart the clock while it is already high, so they also got 2 edges.
- With 2 edges, the oldest CS# synchronizer flop still holds its power-up value, and a 0 there fakes a CS#
  rise that starts a run at 30 ns. (Verifier: in test 1 that flop is X, so the start decision is X rather
  than a definite false start; tests 2 and 3 take a real one.)
- **Final netlist:** the binary state goes X, so `uio_oe[1]` is X at 31 ns (line 104 of the test).
- **Baseline, which is also the CI artifact (18497563):** the one-hot state keeps the CMD bit at 0, but the
  D input of SCK (`idle && start && cont`) is X, so `uio_out[3]` is X (line 112, as in CI run 45930433662).
- **Random-init "pre-reset SCK pulse"** (reported in `pd_flow/REPORT.md` as golden behaviour): it is the same
  false start, after reset. A random `cont` = 1 makes it a continue run, with SCK pulsing while CS0# is high.
  Not golden behaviour.
- **Zero-init passes by coincidence:** the all-zero config equals the first query (3,713 against 3,845
  cycles).

**With a compliant reset, what remains is a simulation artefact.** Four-state X pessimism on the 290 unreset
flops keeps the X-power-up PDK simulation failing under any stimulus.
- Example: the D input of `pos[0]` is `!(p | !(c | p))` (cells `_1522_`, `_1521_`): 0 at the start for any
  p, but X in simulation.
- The X then climbs the `pos` counter, and SCK, the IO0 enable, DRDY and MISO go X.

**It is not a chip defect: formal proof** (`formal/`, `formal/logs/SUMMARY`). Two copies of the `src/` top,
from free and independent power-up states, k-induction; the chip EQY carries the result to the shipped
netlist.
- With the 3-edge reset only: pins equal and idle until the host's first CS# rise.
- Plus at least 9 config bits before the first start: every pin except MISO equal at every cycle; MISO equal
  wherever the result is fresh.
- Plus "continue only after a run since reset": every pin equal at every cycle from 1.
- Counterexamples when a rule is broken: with 2 reset edges the pins differ at cycle 3, and with CS# held
  high a power-up state opens a flash read on its own; with no config frame the pins differ at cycle 7.
- A mutant with the divider result reset removed fails, the sanity check fails, and the covers are reached.

## 2. The fix (test only: `test/top/test_top_qspi.py`)
- The reset now gives 3 real rising clock edges with CS# high, the documented minimum.
- At gate level only, a random 0 or 1 goes into each flop's UDP output that is still X, then the test asserts
  that no flop has an X on D or Q. `COCOTB_RANDOM_SEED` reproduces the state.
- No check, test or sampled window is removed.
- Landed version (verifier's change): the random values are set once, at the first test. At later tests an X
  flop fails the test instead of being replaced.

Not done, by the owner's rule of no behaviour change: resetting the unreset flops in RTL. Resetting `pos`
alone would cost about 110 µm² and probably not be enough; all 290 would cost about 3,200 µm² (+7.4 %) plus
a new harden and signoff.

## 3. The author's verification
- CI replay with `sim/tools/glt_ci_gl.sh` (PDK UDP models, Icarus 13, cocotb 2.1.0): the final netlist and
  the baseline netlist (also the CI artifact) each give 3 pass, 1 skip. Seeds 1, 2 (cocotb 2.0.0) and 3 pass.
- `regress.sh` on HEAD plus the patch: all 6 suites pass, including the RTL `make`.
- Negative controls:
  - EQY's negative-control netlist (`_1074_` swapped): fails with wrong results.
  - 2-edge reset with `cs_sync[0]` = 0: fails at 31 ns with the random-init signature.
  - 2-edge reset with a random state (`cs_sync[0]` came up 1): passes. So the gate-level test catches a
    2-edge reset only for about half the power-up states; the formal counterexample covers all of them.
- `formal/run_formal.sh <scratch>` reproduces every formal result.

## 4. Not verified by the author
- No CI run of the fix (GitHub is read-only here, and HEAD is not pushed).
- Baseline power-up independence is not proven: its RTL differs and it has no chip EQY, so its pass is
  simulation only.
- The continue-run rule has no counterexample: the first division is about 1,100 clocks into a run, beyond
  BMC reach.

## Files
- `gl_test.patch`: the author's patch (superseded by `../gl_verify/gl_test_v2.patch`).
- `formal/`: `chip_proto.sv`, `chip_miter.sv`, `proto.sby`, `window.sby`, `run_formal.sh`, `logs/SUMMARY`,
  counterexample traces.
- `sim/`: reproduction, fixed, negative-control and seed logs, `regress/`, and tools (CI replay script,
  mutant generator).

## Orchestrator verification (2026-11-27)
- The author's patch and miters were read when they were delivered; nothing landed before the independent
  verdict.
- The verifier re-ran `formal/run_formal.sh` (same SUMMARY and input hashes), re-ran the chip EQY, added its
  own non-vacuity covers and mutants, and found one weakness in the patch (an X at a later test start was
  replaced instead of failing). Its `gl_test_v2.patch` fixes that and is what landed.
- The orchestrator's own runs on the landed version (shipped netlist passes; HEAD's test fails at 31 ns; an
  own netlist mutant fails; `regress.sh` 6 of 6; CI-like container steps all pass) are recorded in
  `../gl_verify/REPORT.md`, "Orchestrator verification", with logs in `../gl_verify/orchestrator/`.
