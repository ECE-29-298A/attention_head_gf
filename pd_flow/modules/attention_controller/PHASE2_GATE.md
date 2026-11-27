# attention_controller: Phase 2 gate (area optimization)

Date: 2026-11-26. Verdict: **a11 ACCEPTED.**
- RTL: `opt/best/attention_controller.sv`, sha256 `5e1431f46f19692a…`.
- Lemmas: `opt/best/attention_controller_lemmas.sv`, sha256 `bebeb389a5e4198b…`, 28 assertion-only lemmas.
- `project.v` is unchanged.

**What a11 changes:**
- **Binary FSM state.** `(* fsm_encoding = "none" *)` gives 3 flops instead of the 8 one-hot flops Yosys recoded the
  golden into. New codes: IDLE 0, RESTART 2, CMD 6, SCORE 7, VALUE 3, DIV_START 1, DIV_WAIT 5, OUTPUT 4.
- **`output_index` merged into `token[P-1:0]`.** A read-only alias is kept for `test/controller`.
- **Net:** −8 flops.
- **Unchanged:** the same four registers are reset, the CDC synchronisers, and the TT configuration.
- Divider inputs are cycle-identical, so A1–A4 still hold. `first` differs only where mac_unit and max_reg ignore it.

**Frozen contract** (orchestrator runs):
- **RTL with lemmas: all_ok, 15/15 gating.** `seq_eq_8/4/2` are proven: a reset-anchored base case from free,
  independent power-up states, then k-induction. `equiv_8/4/2` are proven. `fv_top_8` is proven, and e2e passes.
  - This does **not** use the "same-named unreset flops share a power-up value" convention.
- **Gate (P = 8, contract recipe):** the lemma file cannot name the flattened hierarchy, so `seq_eq` is rejected there
  for naming reasons only. Closed by transitivity instead:
  - gate(a11) ≡ a11 RTL: proven by the contract's own `eqy_rtl`, run with the a11 RTL as reference in a scratch copy
    of the contract (35 names matched, PASS);
  - a11 RTL ≡ golden: proven by `seq_eq` above.
- The shipped LibreLane netlist is covered at assembly by full-chip equivalence and LVS.
- Tests (`test/` controller 8/4/2, top, divider, blocks, TT make) pass unmodified (Agent 3).

**Area:**
- Synthesis (wc_ref2 context): −829.8 µm².
- **Signoff: wc_ref4 (c06 + c09 + a11) = 43,151.0 µm², −278.8 against wc_ref2.** Slew/cap/fanout 148/2/0, timing
  and DRC/LVS clean.
- With the zero-cap config F3 (D13): wc_cap_f = 43,295.9 µm², 124/0/0.
