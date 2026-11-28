# Final full-chip equivalence (chip assembly, 2026-11-26)

**Updated 2026-11-27 for the shipped layout** (commit 7026faf, the slew fix; `REPORT.md` section 10). The RTL in
`src/` has not changed since assembly, so sections 1 to 3 stand as written; section 3 now also has a machine proof.
Section 4 names the results for the shipped netlist. The assembly-time results stay listed as history.

**Claim.** The shipped chip (`src/` at assembly, top `tt_um_attention_head_gf`, OUTPUTS = 8) behaves like the golden
top (`pd_flow/baseline/original_rtl/`, HEAD 03de4ac) at every pin from the first reset on, for every input sequence
and every power-up state. The exceptions are the ones the frozen contracts already define: they are listed under
"Caveats" below. The layout matches the shipped netlist (LVS).

The argument has four links:
1. each changed module is equivalent to its golden under its frozen contract;
2. every other source file is byte-identical to the golden;
3. so the composed RTL top is equivalent to the golden top;
4. the shipped netlist is proven equivalent to the composed RTL top, and LVS ties the layout to that netlist.

Evidence directory: `pd_flow/final_assembly/` (regression, contract reruns, the chip-level EQY).

## 1. Changed modules: proven under the frozen contracts

Each contract was rerun at assembly on the file in `src/`, which is byte-identical to the accepted `opt/best` file. Every
contract file was verified against its `CONTRACT.sha256` first (`shasum -c`, all OK,
`final_assembly/contracts/<m>.contract_check.txt`). Results: `final_assembly/contracts/<m>/results.json`.

| Module | Accepted file (sha256) | Contract hash | Command (lemmas) | Result | Equivalence items |
|---|---|---|---|---|---|
| divider (c06) | `9e6530df73bc40f0…` | `549f089fd92465c1` | `--rtl src/divider.v --lemmas opt/best/divider_lemmas.sv` (`20908a91b590ff0c…`) | **all_ok**, gating 23/23 | `seq_eq_00`, `seq_eq_11` **proven**; `equiv_00/11` proven. `eqy_rtl_*` fails (the state is re-encoded, non-gating); `fv_result_*` unsupported (non-gating). |
| mac_unit (c09) | `e94ddd1363b3e01b…` | `0ada467d86d5ee15` | `--rtl src/mac_unit.v` (none) | **all_ok**, gating 24/24 | `eqy_rtl_8/4/2` **proven** and `seq_eq_8/4/2` **proven**; `equiv_8/4/2` proven. |
| attention_controller (a11) | `5e1431f46f19692a…` | `94a164f7abf7d66f` | `--rtl src/attention_controller.sv --lemmas opt/best/attention_controller_lemmas.sv` (`bebeb389a5e4198b…`) | **all_ok**, gating 15/15 | `seq_eq_8/4/2` **proven**; `equiv_8/4/2` proven; `fv_top_8` proven; `e2e_8/4/2` pass. `eqy_rtl_*` fails (binary FSM re-encoding, non-gating). |

What each proof covers (from the frozen SPEC.md files):
- **mac_unit, `eqy_rtl_P`** (strategy sat, state matched by name): next-state and output functions are equal from
  **any common state**. c09 keeps every flop name, so this is unconditional and fixes power-up behaviour (mac_unit
  has no reset). `seq_eq_P` additionally proves it from free, independent start states after the flush (SPEC §5).
- **divider, `seq_eq_00/11`**: both instances start in **free, independent power-up states**; `rst_n` is low in cycle
  0 structurally (no assumption); all inputs are free afterwards; `busy`, `done` and `result` are equal at every cycle
  from cycle 1. No assume, restrict, anyconst or anyseq; init values are forbidden; the 28 candidate lemmas are proven
  as assertions, never assumed. c06 relies on **no** caller guarantee (A1–A4).
- **attention_controller, `seq_eq_P`**: golden and DUT (each with the frozen golden submodules) start in **free,
  independent states**; from the first reset edge, idle, CS#, SCK, IO0 enable, IO0 when enabled and `out_valid` are
  equal at every clock, and `out_bit` whenever the golden's divider result is fresh. No assumptions; it does **not**
  use the "same-named unreset flops share their power-up value" convention (PHASE2_GATE).

So every changed module is proven equivalent to its golden **unconditionally** (no input constraints, no assumptions,
no caller guarantee) and **independently of the power-up state** (free, independent start states, or any common state
for mac_unit), from the first reset on where the module has a reset.

The four unchanged modules' contracts were rerun too, on their (golden) `src/` files: ripple_add 68/68, max_reg 17/17,
exp_lut gating 16/16 (+ smoke), all `all_ok` (`final_assembly/contracts/SUMMARY`).

## 2. Every other source file is byte-identical to the golden

| File | `src/` sha256 | `baseline/original_rtl/` sha256 | |
|---|---|---|---|
| project.v | `f1b260e4f0935b4a91579a64519e11e849beae279bb3cc4486b70dfbf486a440` | same | identical |
| ripple_add.v | `5977cad965966530d8ef79ad2ace0b1a5558f53e2da17dddcfddfdbe9a90cf7a` | same | identical |
| max_reg.v | `d7cdf3813e57fab5812438c3535700d05812d8905623913a118d997d1027fd4c` | same | identical |
| exp_lut.v | `873546cc033491e1dac8eade86c1a2520b372aacdeb288f759ec119aeab90402` | same | identical |
| divider.v | `9e6530df73bc40f0e73a8a5586a8468c96add8ca3b3a6670cddcc18422ab9a9d` | `a494345813878f49…` | changed (c06, §1) |
| mac_unit.v | `e94ddd1363b3e01b9f809cba296d17cc732216b3075a914bc949c4d77e680352` | `221110a1de6968b5…` | changed (c09, §1) |
| attention_controller.sv | `5e1431f46f19692ab72c1c59ec69cf9b79582c26c64947dbf63d1af7d33483ad` | `0cb0268ffb5561f6…` | changed (a11, §1) |
| info.yaml | `4527249f645aa08cfaf1ced9b8c55da80dba6347ce6a680f3a87163884140f58` | `original_config/info.yaml`, same | identical (source list, pins, top) |

`src/config.json` and `src/pnr_exclude_md.cells` are flow configuration (F1, F2, F3 and the placement lines); they do
not enter the RTL. Since the slew fix the flow configuration also includes `src/w1_pnr.sdc` and `src/w1_signoff.sdc`.

## 3. Composition: the RTL top equals the golden top

The chip instantiates the modules exactly once each (`project.v` → `attention_controller` → `mac_unit` (→ 2×
`ripple_add`), `max_reg`, `exp_lut`, `divider`); `project.v`, `ripple_add`, `max_reg` and `exp_lut` are the golden
text. Substitute one changed module at a time:
- **controller a11**: its `seq_eq_8` was proven with the *golden* submodules around it, so golden top ≡ top(a11,
  golden mac, golden divider) at every compared pin from the first reset.
- **mac_unit c09**: `eqy_rtl_8` proves c09's next-state and output functions equal to the golden's from any common
  state, with the same flop names; replacing the golden mac by c09 in any context leaves every signal of the context
  unchanged for corresponding (identical) mac states, and every c09 power-up state is a golden power-up state.
- **divider c06**: equal `busy`, `done` and `result` from its first reset, for any inputs and any power-up states.
  Its `rst_n` is the controller's `rst_n` (= top `rst_n && ena`, `attention_controller.sv` line 113), so the
  divider's first reset is the controller's anchor. Before that, chip outputs are unspecified (controller P3; TT holds
  `rst_n` low at power-up).
Each substitution keeps the module's port behaviour, so by transitivity the composed top equals the golden top at
the pins from the first reset on, subject to the caveats below.

**Machine proof of the composition (added 2026-11-27; audit B, finding B1).** The substitution above is an argument
in prose: each contract proves one changed module with the golden versions of the others around it. One run now
proves the three together. `postsignoff/audit/compose/run_compose.sh` builds the core from the six module files of
`src/` (nothing from the frozen snapshot) and runs the controller contract on it against the golden snapshot:
`seq_eq_8`, `seq_eq_4` and `seq_eq_2` are proven by k-induction and `fv_top_8` is proven, gating 15 of 15
(`postsignoff/audit/compose/head/SUMMARY`). Seven single-line mutants, at least one in each of the six modules,
are not proven. The lemma file is the tracked controller lemma file with the divider relations of the tracked
divider lemma file. Every lemma is an assertion proven together with the port equality; nothing is assumed.

## 4. Shipped netlist ≡ composed RTL top; layout ≡ shipped netlist

**Chip-level EQY** (`pd_flow/final_assembly/eqy_chip/run_chip_equiv.sh`, new at assembly): the signoff run's
**post-route** netlist `final/nl/tt_um_attention_head_gf.nl.v` (with CTS buffers, repair buffers, resized cells and
ties; the portless filler, endcap and tap instances removed: 1,579 at assembly, 1,549 in the shipped layout),
against the 7 `src/` files.
- Recipe: the frozen contracts' `eqy_rtl` recipe at tile level: GF180 7-track Verilog models for combinational cells
  plus liberty models for the flops (the controller contract's `gate/extract_cells.py`, read-only), EQY strategy sat,
  depth 1, every port and register bit matched by name and merged into one partition. That proves the next-state and
  output functions equal **from any common state**, so it is unbounded and covers power-up.
- Fails closed: init attributes rejected on both sides; the script also checks that every netlist flop is matched
  (314 of 314, 0 unmatched; 326 matched entities with the ports).
- **Negative control:** the same netlist with `I0`/`I1` of one `mux2_1` (`_1074_`) swapped **FAILS** (EQY rc 2).
- Results:
  - **shipped layout** (commit 7026faf; clean builds on arm64 and on CI's amd64 image give the same netlist,
    `faee98438c14315d`): **PASS** (`postsignoff/integration/signoff_7026faf/eqy_chip/RESULT`: eqy_rc=0, 314 flops,
    0 unmatched, 326 matched entities); negative control FAIL as expected (`eqy_chip_negctl/`, eqy_rc=2). The
    verifier's own run agrees (`postsignoff/waived_verify/stage5/review.txt`, check A7);
  - assembly-time signoff run (the previous layout) `/Users/samuelzhang/ttharden/attention_head_gf/runs/wokwi`: **PASS**
    (`final_assembly/eqy_chip/final_signoff/RESULT`: eqy_rc=0, 314 flops, 0 unmatched); negative control FAIL as
    expected (`final_signoff_negctl/`, eqy_rc=2);
  - reference fa_ref (= wc_cap_f): PASS (`fa_ref/`); negative control FAIL (`fa_ref_negctl/`).
- This needs the netlist to keep the RTL register names. It does for this chip (a11's `fsm_encoding = "none"` keeps
  `core.state`); it would not for the golden netlist, where Yosys recodes the FSM one-hot.
- **What it does not cover: which net clocks a flop** (audit B, finding B2). The check compares next-state and
  output functions; a netlist with one flop's CLK pin moved to a data net still passes it. The structural check
  `postsignoff/integration/clk_cone_check.py` covers that part. On the shipped netlist every sequential cell is a
  plain rising-edge `dffq` (no latch, clock gate, scan or falling-edge flop, no asynchronous set or reset), all
  314 are clocked from port `clk` through 3 levels of non-inverting clock buffers (23 buffers), and the clock
  network feeds nothing else except two dummy loads that the clock tree step adds (`clkload0`, `clkload1`,
  outputs unconnected). It is a step of `postsignoff/integration/final_signoff.sh`.
  - The first version read the netlist line by line. The verifier showed six legal netlists it passed wrongly
    (`postsignoff/waived_verify/stage6/review.txt`, K1 to K6); the shipped netlist has none of those constructs.
    The check now reads the file token by token and accepts only the subset OpenROAD writes; anything else is a
    violation. The result on the shipped netlist is the same.
  - Its controls: 6 correct inputs pass, 33 mutated ones fail, among them the verifier's six, and a missing file
    is an error (`postsignoff/integration/controls_v4/`).

**LVS** (Netgen, in the signoff harden) compares the layout against the shipped power-aware netlist
(`final/pnl/*.pnl.v`): `design__lvs_error__count` 0 at the final signoff (all LVS difference counts 0,
`final_assembly/signoff/final_metrics.json`), and 0 again for the shipped layout (`final/metrics.json` of both
7026faf builds).

**The GDS** (audit B, finding X1). LVS extracts from the DEF (`MAGIC_EXT_USE_GDS` is off, the default), and the
flow's XOR of the Magic and KLayout streams is off in the Tiny Tapeout template (`RUN_KLAYOUT_XOR` 0). So no flow
step compares the final GDS, which is Magic's stream, with an independent stream of the same DEF. Run by hand
with LibreLane's own XOR script: the shipped GDS against KLayout's stream of a clean rebuild differs on 0 of
22 layers; against the previous layout it differs in 31,078 places (`postsignoff/audit/xor/`). The in-flow
KLayout DRC and the Tiny Tapeout precheck both read the final GDS.

## 5. Caveats

- **Unreset registers (PROGRESS.md, "Note for the final full-chip equivalence").** A whole-top miter from
  independent free power-up states fails even golden against golden: top `sck_sync`, `cs_sync` and `config_chain`;
  controller `pos`, `token`, `q`, `second_pass`, `output_index`, `nibble`; the divider datapath; max_reg `M`; mac
  ring, S and L are not reset. So the claim is per-module (§1) plus transitivity (§3), not one top-level miter from
  free states. Concretely:
  - `out_bit` (MISO) is compared only once the golden's divider result is reset-fresh (controller `seq_eq`,
    `f_res`); before the first completed division after a reset, MISO shows unreset divider data in both designs.
  - The top's `sck_sync`/`cs_sync`/`config_chain` are golden text (identical), so they are equal to the golden's
    under equal power-up values; the host protocol (CS# high during reset, config shifted in before a start)
    flushes them. The chip-level EQY in §4 does cover them for the shipped netlist against the RTL, from any common
    state.
- **Host rule H1.** A continue run is legal only directly after a completed run, with no reset in between. Outputs of
  a continue run after a reset are outside the controller contract (P4, `f_M`) and are not compared.
- **Tape assumption T1** (controller A2/A4): some token of every run has W ≥ 1. It affects only the divider's value
  (the divider is a don't care outside A1–A4), never timing. c06 uses no caller guarantee, so the substitution in §3
  holds without T1; T1 matters only for the golden's own functional spec.
- **Gate-level contracts** were run by the module agents on contract-recipe netlists, not on the shipped netlist;
  the shipped netlist is covered by §4 and LVS.
- **Testbench limits (not part of the argument; corrected 2026-11-27, `REPORT.md` section 3).** The TT GL test as
  it was at assembly failed at 31 ns, on the golden baseline netlist as well. The cause was the test, not the
  design: its reset gave 2 rising clock edges instead of the documented 3 (the clock starts high, and the PDK UDP
  flops ignore that first X-to-1 step), so the unreset CS# edge-detect flop kept its power-up value and a false
  start followed. The random-init failures this paragraph used to call "golden behaviour" were that false start.
  With the fixed test (3 real edges; a random 0 or 1, set once, for each flop the UDP leaves X) the gate-level
  test passes on the shipped netlist and on the baseline netlist: 3 pass, 1 skip (`postsignoff/gl_test/`,
  `postsignoff/gl_verify/`).
