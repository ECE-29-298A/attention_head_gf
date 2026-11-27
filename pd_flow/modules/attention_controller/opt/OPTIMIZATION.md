# attention_controller (+ TT top): architectural area optimization (Agent 3, provisional)

Date: 2026-11-26. **Recommendation: a11 (`opt/best/attention_controller.sv`, SHA-256 `5e1431f4…`); `project.v` unchanged.**

- **Shipped-flow chip synthesis in the wc_ref2 context:** 38,802.4 µm², which is **−829.8 µm²** against the golden 39,632.1 (1,311 vs 1,347 cells).
- **Controller and front-end cone:** 5,674.6 µm², −882.5 (−8 flops, −509 µm² of dffq_1; −374 µm² of logic).
- It is proven equivalent to the golden at the controller ports, for every input sequence after reset, at OUTPUTS = 8, 4 and 2. The proof is an observer bridge in two forms: Yosys `equiv_induct` plus a reset base case, and a single-partition EQY with SAT depth 1. It uses no assumptions; the lemmas are proven.
- Lint and every `test/` suite pass.

Everything here is provisional: `verif/` and `review/` were not read, and no contract is frozen.

## Changes in a11 (three, all inside `attention_controller.sv`)
1. **Binary state, no Yosys one-hot recode.** The state register gets `(* fsm_encoding = "none" *)`. In the golden, Yosys' `fsm` pass recodes the 3-bit state to one-hot (8 flops: `state[3:0]`, `idle`, `out_valid`, `cmd`, `mac.accum_en`). a11 keeps it at 3 flops.
2. **New state codes:** IDLE 0, RESTART 2, CMD 6, SCORE 7, VALUE 3, DIV_START 1, DIV_WAIT 5, OUTPUT 4. These are p3 from a 5-way comparison. The plain RTL codes (a05) give a ctrl cone of 5,929 and the best codes give 5,675.
3. **`output_index` merged into `token[P-1:0]`.** This removes 3 flops.
   - **Why token is free:** it is read only in VALUE (`first`, `token == last`) and at `score_done` in pass 1. From `run_end` until the next accepted start it is dead.
   - **What a11 does:** `run_end` clears token, OUTPUT steps it with the existing `token + 1` incrementer, DIV_START compares `pos[P-1:0] == token[P-1:0]`, and the last component is `&token[P-1:0]`.
   - **Test-bench alias:** `wire output_index = token[P-1:0]` is a read-only alias. It exists only because `test/controller/tb_controller.sv` reads `dut.output_index` (only while out_valid) and the tests must run unmodified. It sits on the deleted register's line, and its netlist is the a06p3 netlist up to net names.

Resets are unchanged: the same four flops are reset (state, flash_open, spi_sck, score_done). None was added or removed.

## Changes to sequences seen by other modules (stated precisely)
- **divider:** every input (`start`, `sum_in`, `denominator`, `shift`, `rst_n`) is cycle-identical to the golden. These nets are matched and proven in the bridge, so the divider's caller assumptions A1–A4 hold exactly as before.
- **mac_unit:** every input except `first` is cycle-identical (proven).
  - `first = (token == 0)` differs from the golden only in DIV_START, DIV_WAIT, OUTPUT and IDLE, after a completed run.
  - In all of those cycles `accum_en = 0`, and mac_unit reads `first` only under `accum_en` (`load_o`, the L update).
  - mac ring, S and L are proven equal.
- **max_reg:** `first` differs only in cycles with `en = 0`. The lemma `obs_lg` (score_done implies SCORE or VALUE) is proven, and M is proven equal.
- **exp_lut:** its inputs are identical.
- **Chip pins:** `project.v` is unchanged and the controller ports are proven equivalent after controller reset (`rst_n && ena`), so every chip pin is identical. That covers SPI timing, CS#, SCK, IO0 and its OE, DRDY and MISO, and it includes `uio_out[1]` while its OE is 0.

## Measurement
- **Synthesis script:** `ll_synth_x0.sh` is a copy of the mac_unit and divider script, using the wc_ref2 config (identical to md_x0_full).
- **Ship script:** `ship.sh <cand_dir>` copies `/Users/samuelzhang/ttharden/wc_ref2/src` (x0 + divider c06 + mac_unit c09) and replaces only the files present in the candidate directory. It runs one job at a time and waits while 2 or more containers are up.
- **Golden reproduces wc_ref2 06-yosys-synthesis bit for bit:** 39,632.1408 µm², 1,347 cells, netlist `f2e8ad43`.
- **Cone split (`cone.py`):**
  - CTRL flops: state and its one-hot aliases, pos/`mac.sel`, token, output_index, nibble/`mac.ki`, q/`mac.qi`, second_pass/`mac.subtract`, score_done, flash_open, spi_sck.
  - FE flops: sck_sync, cs_sync, config_chain.
  - ctrl = those flops plus combinational cells whose DEST is within {CTRL, PO}.
  - Golden: 222 cells, 6,557.1 µm² (56 flops, 3,565.0).

## Noise band (cosmetic rewrites, same flops and behaviour; `make_variants.py` t1–t16)
Yosys/ABC is very sensitive to controller text. Every cosmetic rewrite moves "rest" (the datapath) between about 32,950 and about 34,090, and the controller is only a small part of it. The golden's shipped text sits at the bottom of its own band.

| family | distinct netlists | chip min | chip max | chip median | ctrl cone range |
|---|---:|---:|---:|---:|---|
| g00 golden | 8 | 39,632.1 | 40,815.4 | 40,595.8 | 6,486.8–6,611.9 |
| a01 enc none | 10 | 39,199.7 | 40,251.2 | 39,482.9 | 6,091.7–6,208.0 |
| a03 merge (one-hot) | 7 | 39,392.9 | 40,512.4 | 39,687.0 | 6,232.2–6,295.8 |
| a04 merge + enc none | 11 | 38,890.2 | 40,075.6 | 39,210.7 | 5,788.7–5,938.0 |
| **a06p3 = a11 (same netlist)** | 11 | **38,701.4** | **39,469.7** | **38,991.1** | **5,674.6–5,782.2** |

Paired comparisons use the same rewrite applied to both texts: 17 texts, including the rewrites that collapse to the base netlist.

| candidate | chip Δ median | chip Δ worst | chip Δ best | ctrl Δ median | negative texts |
|---|---:|---:|---:|---:|---|
| a01 | −399.5 | +65.9 | −1,378.6 | −443.4 | — |
| a03 | +94.4 | +114.2 | −1,354.4 | −300.7 | — |
| a04 | −695.9 | +443.4 | −1,723.2 | −667.3 | — |
| **a06p3** | **−829.8** | **−485.1** | **−1,984.5** | **−849.5** | **17 of 17** |

The whole a06p3 band lies below the golden's minimum, so the gain is outside the noise. The shipped a11 text is the a06p3 base text, not the best variant (t14, 38,701): picking the luckiest text would be mining noise.

**Signoff was not measured** (no harden, by brief). Signoff can differ a lot from synthesis: mac c09 went −727 → −1,348, divider c06 went −367 → −134. The flop part of the gain (−8 dffq_1, about −509 µm², plus their clock-tree and hold share) is the robust part. The combinational part is subject to the same ABC noise at signoff. Re-measure a11 after any other module changes, and keep the shipped text byte-exact.

## Attempts (all in `attempts.json`, 95 rows; Δ vs golden 39,632.1, same context)
| # | change | chip Δ | ctrl Δ | flops | decision |
|---|---|---:|---:|---:|---|
| a01 | fsm_encoding none (3-bit binary, RTL codes) | −164.6 | −454.4 | 51 | component |
| a02 | fsm_encoding binary (Yosys' own codes) | +81.2 | −254.7 | 51 | rejected |
| a03 | output_index merged into token (one-hot kept) | +114.2 | −300.8 | 53 | component |
| a04 | a03 + enc none | +443.4 (base text; median −696) | −667.4 | 48 | superseded |
| a05 | a04 + shared token incrementer | −551.0 | −627.9 | 48 | component |
| a06p1/p2/p4 | a05 + other hand-picked codes | −256.8 / +101.0 / −142.7 | −777 / −806 / −718 | 48 | rejected (a06p3 better) |
| **a06p3** | **a05 + codes p3** | **−829.8** | **−882.5** | **48** | **= a11** |
| a07 | a05 + q shifts whenever !pos[3] | +248.1 | −774.9 | 48 | rejected (no gain over a05 beyond noise) |
| a08 / a09 / a10 | merge+p3 without inc / +qen / inc+p3+qen | −151.5 / −456.6 / −59.3 | −729 / −602 / −874 | 48 | rejected |
| **a11** | **a06p3 + output_index alias wire for the test bench** | **−829.8** | **−882.5** | **48** | **recommended** |

## Ideas evaluated and not pursued
- **Narrower counters: none possible.**
  - pos needs 10 bits: a 1,024-clock score row, with ring phase in `pos[P-1:0]`.
  - token needs 4 bits (last ≤ 15).
  - nibble (4) and q (8) are the serial path.
- **The pos reset at VALUE → DIV_START looks redundant but is not.** `pos + 1` already has the low P+3 bits at 0, but `spi_mosi = f(pos[6:2])` drives the `uio_out[1]` port at all times. Dropping the reset is legal only if `uio_out[1]` is a don't-care while `uio_oe[1] = 0`. That is a pin-observability relaxation, not adopted, and the gain is a few gates.
- **score_done, flash_open, second_pass and spi_sck are irreducible.**
  - score_done cannot be told apart from SCORE entry at pos 0 without a flop.
  - flash_open holds "has been opened" across IDLE.
  - spi_sck must be a flop: it is the flash's clock, so it must be glitch-free.
- **Merging RESTART into CMD (CMD with !flash_open):** it saves one one-hot flop but no binary flop, and it needs an extra OE mask. Not run; the expected gain is below the noise.
- **Merging DIV_START and DIV_WAIT through div_busy/div_done:** it needs divider-internal lemmas and saves no binary flop. Not run.
- **Top (`project.v`):** the CDC synchronisers (sck_sync, cs_sync, 3+3) are kept exactly, per the hard rule.
  - config_chain (9) is fully observable.
  - The enables `sck_rise && cs_low && core_idle` and `sck_fall && cs_low` are minimal.
  - `rst_n && ena` is kept.
  - The TT configuration is untouched. No candidate was found worth running.

## Verification of a11 (labels per AGENT_CONTEXT)
- **Equivalence: proven (unbounded, after reset) at OUTPUTS = 8, 4 and 2.** Files: `bridge/` (copies in `best/lemmas/`).
  - **The bridge models:** `B_gold.sv` is the golden with observer output ports; `C_best.sv` is a11 with the same ports. The observers are pure read-only taps.
  - **`obs_st`:** the golden state mapped to the a11 codes, against a11's state.
  - **`obs_tk`:** 0 in IDLE; `output_index` (golden) against `token[P-1:0]` (a11) in DIV_START, DIV_WAIT and OUTPUT; token otherwise.
  - **`obs_lg`:** score_done implies SCORE or VALUE (golden), against 1.
  - **Matching:** every other same-named net and flop is matched by name, including mac ring/S/L, M, the divider registers, pos, q, nibble and every port. Excluded from matching: state, token, output_index, `mac.first`, `max_unit.first`, run_end and `mac.L_next`.
  - **Step, Yosys form (`run_bridge.sh`):** `equiv_make` + `equiv_simple -seq 2` + `equiv_induct -seq 1` + `equiv_status -assert` prove all 1,093 (O8), 1,012 (O4) and 971 (O2) equivalences. The induction hypothesis is their conjunction, observers included, so the lemmas are proven, not assumed.
  - **Step, EQY form (`run_eqy_bridge.sh`, `eqy_bridge.eqy.in`):** one partition, SAT depth 1. PASS at 8, 4 and 2.
  - **Base case:** on each side, `sat -seq 2 -set-init-undef -enable_undef` with rst_n = 0 in step 1 proves `obs_tk = 0`, `obs_lg = 1` and `obs_st` = the IDLE code in step 2. So the relation holds after every reset, from any prior state.
  - **The one convention used:** unreset flops with the same name (pos, q, nibble, second_pass, the datapath) share their power-up value. This is the standard EQY name-matching convention.
- **The name-matched chip-top EQY (`eqy_top.eqy.in`) cannot apply to a11**, because a11 re-encodes state. It passes for a01 (attribute only) and for the golden against itself: PASS, 727/726/725 partitions at 8, 4 and 2 (`runs/verify_main.txt`).
- **Negative controls (`negctl/`, `runs/negctl.txt`): all FAIL.**
  - n01: token not cleared at run_end;
  - n02: divider start index inverted;
  - n03: token cleared to 1;
  - n04: RESTART goes to SCORE.
- **Lint: pass-static.** Verilator -Wall on the chip top and on the controller at 8, 4 and 2. Warnings are identical to the golden's (divider `difference[12]`, ripple_add `c[22]`, plus the top's existing one).
- **Tests: pass-sampled**, unmodified, with `src/` = wc_ref2 + a11: `test/controller/run.py` (8, 4, 2), `test/top/run.py`, `test/divider/run.py`, `test/blocks` (mac_unit, max_reg, exp_lut) and `test/` `make -B` (TT cocotb). See `runs/a11_p3_alias/tests/`.
  - The first a06p3 run failed `test/controller` to compile, because the test bench reads `dut.output_index`. That failure is the reason for the a11 alias.
- **Timing: not measured.** The binary decode adds about one gate level ahead of `accum_mode` and `accum_en`. The baseline ss slack is +41.8 ns at 100 ns.

## Contract check (after the controller contract was committed)
Signoff (coordinator): a11 in context = wc_ref4, 43,151.0 µm², which is −278.8 against wc_ref2.

**Lemma file: `best/attention_controller_lemmas.sv`.** It holds 28 statements, all in `lemma_prep.py` format (pure `assert property`). They translate the bridge invariants and add the golden self-lemmas for the unchanged registers:
- `l_rst`: cand.state = the code map of gold.state, plus the other reset registers.
- `l_sdone`: score_done implies SCORE or VALUE.
- `l_tok`: token equal in RESTART, CMD, SCORE and VALUE from f_ctl.
- `l_oi8`, `l_oi4`, `l_oi2`: `cand.token[P-1:0]` = gold.output_index in DIV_START, DIV_WAIT and OUTPUT from f_oi.

Only these parts of `verif/` were read, as permitted: `formal/ctrl_miter.sv`, `formal/lemma_prep.py`, `formal/golden_self_lemmas.sv`, and the `run_all.sh` argument handling.

**Command:** `verif/run_all.sh --rtl opt/best/attention_controller.sv --lemmas opt/best/attention_controller_lemmas.sv`. Evidence: `runs/contract_run_all_a11/`.

The DUT is a11 plus the frozen snapshot submodules.

**Result: all_ok = True, 15/15 gating.**

| item | status |
|---|---|
| lemma_lint | pass (28 statements, 0 errors) |
| seq_eq_8 / seq_eq_4 / seq_eq_2 | proven (a_eq + a_obs + 26 / 22 / 20 lemmas) |
| equiv_8 / equiv_4 / equiv_2 | proven, through seq_eq (eqy_rtl fails as expected, because state is re-encoded; non-gating) |
| fv_top_8 | proven (k-induction) |
| e2e_8 / e2e_4 / e2e_2 | pass-sampled |
| lint_8 / lint_4 / lint_2 | pass-with-waiver |
| fv_sanity_seq_* | failed-as-expected |

The seq_eq base case starts from free, independent power-up states on both sides, anchored at the first reset. So a11 is proven **without** the "same-named unreset flops share a power-up value" convention of the opt bridge.

## Files
- **Scripts:** `make_cands.py` and `make_variants.py` (exact, asserted substitutions), `ship.sh`, `ll_synth_x0.sh`, `cone.py`, `verify.sh`, `eqy_top.eqy.in` (name-matched chip-top EQY for non-re-encoded candidates), `bridge/`, `collect.py` + `descriptions.json` → `attempts.json`.
- **Outputs:** `candidates/`, `negctl/`, `shipped_flow/` (stat, netlist, cone per run), `runs/` (RTL copies, bridge and EQY logs, lint, tests, `verify_main.txt`).
