# attention_controller: Phase 1 gate (verification contract frozen)

Date: 2026-11-26. Verdict: **PASSED** (Agent 2: APPROVE). Contract hash `94a164f7abf7d66f`. Configurations: OUTPUTS 8, 4 and 2.
Built under D9/D9b.

- **Agent 1 contract** (`d9bdd50`): golden RTL 49/49 gating, gate 7/7. The orchestrator reran it: 49/49 in 36 s.
- **Agent 2 review** (`review/REVIEW.md`):
  - clean rerun from `git archive`: 49/49 and 7/7;
  - independent reference `ref/ctrl_ref.sv`: 45 assertions, no assumptions;
  - **34/34 must-kill mutants killed** (24 RTL, 3 attacks, 7 gate);
  - the equivalent mutants survive with proofs, and e02 is a safe false kill.
- **Divider caller assumptions:**
  - A1 is proven unconditionally.
  - A2 holds under tape assumption T1 (some token has W >= 1). It is minimal and non-vacuous: L = ΣW is proven.
  - A3 and A4 hold by composition; the review found the argument sound link by link.
- **`connect -set` question:** the mac_unit and divider seq_eq miters are identical with `-set` and `-nounset`, and
  no tap is undriven. **c06 and c09 stand**; the frozen contracts are unchanged (`review/connect_test/`).

**Documentation errata** from the review (N1–N4, non-blocking; the contract logic is unaffected):
- **N1:** SPEC calls `connect -set` "unsound". The precise statement: it gives false fails for assertions and false hits
  for covers, and only when a tap is read through an alias.
- **N2:** `synth_gf180.sh` and SPEC 9 claim that `-nofsm` "keeps the state encoding as LibreLane does by default".
  That is false, because LibreLane recodes the FSM. Gate mode does **not** cover the shipped LibreLane netlist; it is
  covered at assembly by full-chip LVS and equivalence.
- **N3:** the `eqy_rtl.eqy` header claims EQY "fixes the power-up behaviour". It does not; `x_pu` was accepted by EQY.
  The flop bound and `seq_eq` (free start states) are what pin power-up behaviour.
- **N4:** lemmas that state golden-only invariants must be guarded by `an`, the reset-anchor flag.

**Limitations:**
- A3 and A4 are not single end-to-end formal items.
- out_bit values are pinned by equivalence plus 3 sampled e2e cases per configuration.
- Covers are bounded.
- Gate mode was run at P = 8 only.

Constraints for optimizers: `review/REVIEW.md` §6.
