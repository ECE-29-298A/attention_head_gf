# Workflow progress (MASTER_WORKFLOW.md)

- Module work: closed. The chip integrates attention_controller a11, mac_unit c09 and divider c06; `project.v`,
  ripple_add, max_reg and exp_lut keep the golden text (`FINAL_EQUIVALENCE.md` sections 1 and 2). The ripple_add
  standalone block was not integrated (D3; `modules/ripple_add/REPORT.md`).
- Previous layout (superseded by the next line): final assembly done (3dbdad1). Signoff 43,295.9 um2 (-7.53%), cap 0, KLayout DRC clean on final GDS, TT precheck 12/12, chip EQY PASS. Review page: https://claude.ai/artifact/9RzCmkTox6NV165Q66Xpje. D15 (zero slew) was open at that point; the next line's layout meets it.
- **Current layout (2026-11-27, commit 7026faf): 43,544.0 um2 (-7.00% against the baseline; +248.1 for the slew fix). Slew, cap and fanout violations 0 at all 9 corners (D15 met), setup +41.29 ns, hold +0.116 ns, DRC/LVS/antenna 0, TT precheck 12/12, chip EQY PASS.** Timestamp-free GDS hash `2b6f65fe...`. It replaces the layout of the line above. `REPORT.md` section 10; review page https://claude.ai/artifact/Rk7eWafJ4TnfLiz5T7PAkd.
- Post-signoff work (2026-11-27): plan and live status in `POSTSIGNOFF_PLAN.md`; evidence in `postsignoff/`. Phase 1 (fix what the log review found) is applied in full: the gate-level test fix landed after its independent verification. Phase 2 (waived items) is complete: slew and the `RSZ-0065` warning are fixed (F7), density stays waived. Phase 3 is complete (F8): two audits without a blocker (`postsignoff/audit/TRIAGE.md`) and the clean local branch `submission` (ca67175f), which rebuilds to the identical layout on both architectures (`postsignoff/submission/REPORT.md`).
- Golden RTL: `pd_flow/baseline/original_rtl` (hashes in `pd_flow/baseline/SHA256SUMS`, HEAD 03de4ac)
- Baseline: `PHASE0_AUDIT.md` (synthesis, harden, regression all recorded)

## Decisions (user, 2026-11-26) on the Phase 0 blockers
- D1: install ngspice: done (`brew install ngspice`, ngspice-47; GF180 inverter smoke test tPHL 90 ps, tPLH 102 ps).
- D2: the baseline slew/cap/fanout violations are an accepted pre-existing waiver. A change must not increase them.
- D3: integrate a custom macro only where it measurably reduces area. Otherwise keep the flat flow and report the macro as evidence.

- D4 (user, 2026-11-26): tetrising custom-places standard cells only. Connections between cell ports
  are routed automatically by the tool (OpenROAD global and detailed routing, placement fixed)
  as far as possible. No transistor-level custom cells and no hand-drawn routing. Phase 3 plans a
  coordinate-level cell placement. Phase 4 generates it from a script, fixes it, and routes it automatically.

- D5 (user, 2026-11-26): stick with standard cells as far as possible. Tetris module by module,
  then tetris the entire chip together as one placement (the final integration step). Each
  module's placement is a reusable placement recipe or sub-placement that composes into the
  whole-chip placement, not necessarily a hard macro. Benchmark from the user's earlier work:
  about 80% power, 20 to 50% area, about 20% timing-closure improvement. Measure against the
  Phase 0 baseline: 3.05 mW (tt), 46,819.2 µm² std-cell area at 90.09% utilization, setup WNS
  +41.79 ns at ss_125C_3v00 on 100 ns (critical path about 58.2 ns). Report the measured
  improvement per metric honestly, whether or not the targets are met.

- D6 (user, 2026-11-26): "dont worry too much about timing, focus on MINIMIZING AREA with physical
  design". Area is now the primary objective. Timing only has to stay legal: setup and hold WNS
  >= 0 at every corner on the 100 ns clock, so the chip still works. Lost slack is no longer a
  reason to reject an option. Still required: signoff (DRC, LVS, antenna), hold, the verification
  contracts, no new slew/cap/fanout beyond the D2 noise band, and the TT tile and pins.

- D7 (user, 2026-11-26): "Placement always should generate area savings, since automatic place and
  route sucks. The physical design of a module should account for the physical design of its
  dependencies. Without shared stuff, things like the SPI modules should be their own fully custom
  designed layouts in their own isolated blocks, but shared items like max-reg should be physically
  designed in mind with other modules. ... Physical design will work BEST when all modules have
  physical design and then can be grouped/placed as one."

  Consequences:
  - Do not run a per-module chip harden as an accept/reject gate.
  - Partition the chip into **isolated blocks** (no shared logic, e.g. the SPI/config interface)
    and **coupled clusters** (e.g. mac_unit + max_reg + ripple_add). Each cluster is synthesized
    and placed together, with its neighbours' port locations as constraints.
  - Assemble the whole chip with every cell custom placed (routing stays automatic, D4), and
    evaluate it at chip level.
  - Per-module Phase 1 (verification contract) and Phase 2 (RTL optimization) continue, because
    every netlist still needs a verified contract.
  - Per-module Phase 3/4 are replaced by cluster- and chip-level physical design.
  - ripple_add's and max_reg's standalone blocks are kept as building blocks and references only.

- S1 (user, 2026-11-26): parallel-execution supplement. Agents 1, 2 and 3 run concurrently per module,
  each in an isolated workspace with an immutable snapshot; the acceptance gates are unchanged. Still one
  module at a time. See AGENT_CONTEXT "Parallel execution".

- F1 (orchestrator, 2026-11-26): accepted chip flow-config delta `pd_flow/chip_flow_area/recommended_config.patch`
  (h2). Verified against the raw metrics.json:
  - std-cell 46,819.2 -> 45,475.8 µm² (-1,343.4, -2.87%); the synthesized netlist is bit-identical;
  - setup WNS >= 41.79 ns and hold WNS >= +0.058 ns (ff) at all corners;
  - slew/cap/fanout 281/2/6; DRC/LVS/antenna 0; power 2.934 mW.

  **Not yet applied to src/**, because applying it mid-module would shift the ll_synth noise band of
  running comparisons (EXTRA_EXCLUDED_CELLS also restricts ABC). It is applied at chip assembly,
  and h2 (`/Users/samuelzhang/ttharden/fx_h2_k6`) is the reference for cluster and chip
  evaluation. Risk: the ff hold margin falls to +0.058 ns; the fallback is `alt_holdsafe_config.patch`
  (h3, +0.076 ns, -1,185.4 µm²).

- D8 (user, 2026-11-26): "make sure tetrising agents work at MAX effort. i expect up to 90% packing density on
  physically designed modules". Every tetrising, placement or floorplan agent is spawned with effort=max.
  Each custom-placed block or cluster targets about 90% packing: cell area over placement-region area,
  taps included, with the region a rectangle or a union of row segments. A block below 85% needs a measured
  reason (pin access, routability, a DRC hazard).

- D9 (user, 2026-11-26): "do NOT do exhaustive testing. you MUST use formal verification techniques."
  - Acceptance evidence is formal: equivalence or property proofs (SBY k-induction/pdr, EQY), covers and
    negative controls.
  - Exhaustive simulation is not run.
  - X-propagation is checked formally, not with 4-state exhaustive simulation.
  - Mutants must be killed by a formal item.
  - Cheap sampled simulation may stay as non-gating smoke only.
  - Frozen contracts (ripple_add, max_reg) already rest on unbounded proofs. Their exhaustive items are
    dropped from reruns through a reviewed amendment the next time those contracts are touched.

- D9b (user, 2026-11-26): "you also dont need to do full formal for everything. Combination circuits only need
  edge cases and spot checks."
  - **Combinational logic:** directed edge cases plus random spot checks (seconds, not exhaustive), with
    no full formal proof required.
  - **Sequential behaviour** (state, reset, latency, power-up): formal (SBY k-induction or pdr), with
    covers and negative controls.
  - **Optimized candidate vs golden:** EQY equivalence stays mandatory, as the workflow's equivalence
    gate (it costs about 1 s).
  - Exhaustive simulation stays banned (D9).

- F2 (orchestrator, 2026-11-26): accepted `pd_flow/chip_flow_area/min_drive/recommended_config.patch` (x0) on top of F1:
  a project-level `PNR_EXCLUDED_CELL_FILE` that allows `mux2_1`. The PDK has excluded it since 2022 because of a Magic
  CO.6 false positive (gf180mcu std-cell issue #23; Magic tech fixed 2022-11-30). It is DRC-clean on Magic, the PDK
  KLayout deck and the TT precheck KLayout and antenna decks, alone, abutted in every orientation, in a routed
  block and in the chip.
  - Result (orchestrator-checked metrics): 45,475.8 -> 44,911.6 µm² (-564.2); slew/cap/fanout 242/1/0; setup >= +43.16 ns.
  - **Hold margin is only +0.007 ns at ff, -40 °C.** The final choice between x0 and the hold-safer x3 (clkbuf_16 root,
    -406.1 µm², +0.036 ns, screened only to step 55) is made at chip assembly with a signoff harden.
  - Forcing minimum drive on logic does not save area: banning upsizes adds buffers (+17 to +1,809 µm²).
  - Cumulative against the original baseline: 46,819.2 -> 44,911.6 µm² (-1,907.6, -4.07%).

- D10 (user, 2026-11-26): the Tetris method's objective is swapped from energy to **area**. The project override is
  `pd_flow/TETRIS_AREA_OBJECTIVE.md`; it wins over the reference where the two conflict. Every placement agent must
  read the reference files by their real names (`tetris_layout_*.md`) and document each method step and gate in
  its PLAN.md. Audit of earlier work: only the ripple_add plan cited the method explicitly. The max_reg and
  architect plans used parts of it (generator plus validator, bounds, fixed-placement routing) without following
  its 12 steps. The orchestrator's briefs had also given the wrong file names (`SKILL.md`/`method.md`).

- D8b (user, 2026-11-26): "when you restart, please reduce the agents effort from max to high". Tetrising, placement
  and floorplan agents now run at effort=high, not max. The ~90% packing target is unchanged.

- D8c (user, 2026-11-26): "the 90% packing target, dont start as a target, just note as a potentially achievavle bound.
  stop when packing density seems to converge." ~90% is an upper bound to note, not a goal. Agents pack only while
  dry-run area keeps improving, and stop once packing density converges (successive tighter trials give no
  further area gain, or stop compacting). The earlier "below 85% needs a measured reason" rule is withdrawn.

- D11 (user, 2026-11-26): "lets try to place the whole chip at once since individual module optimizaiton doesnt seem
  to be buying much in area, given our chip already has very high density as is". Per-region placement (divider,
  ctrl, SPI) is dropped. One whole-chip tetris runs on the netlist with c06 (`pd_flow/chip_tetris/`, reference
  `~/ttharden/wc_ref`). mac_unit Phase 1+2 keeps running, because its result changes the netlist the placement
  must be redone on.

- Signoff with divider c06 (wc_ref, 2026-11-26, orchestrator-checked): 44,777.7 um2 (-133.9 vs x0 44,911.6; the
  synthesis estimate was -367). Slew/cap/fanout 195/1/7 (fanout 0 -> 7, inside the D2 band of 13). Setup +45.2,
  hold +0.105 ns (x0 +0.007). DRC/LVS 0. Power 2.939 mW (+5.6%, diagnostic).
- mac_unit c09 (provisional; contract 037dffd RTL 24/24, gate 13/13, EQY by name): synthesis -727 um2 with c06.
  The whole-chip tetris reference moves to wc_ref2 = c06 + c09.

- D12 (user, 2026-11-26): "i dont care about clock gating, i dont want power optimizatoion, only area". The mac_unit
  clock-gating proposals g1 (-204 um2) and g2 (-795 um2) are dropped, and no gated-clock contract extension will be
  built. Power is never an objective, not even a tiebreak; it stays a diagnostic only.

- D12b (user, 2026-11-26): "ok you can implement g2 since it saves area, but id really prefer no behaviour changes".
  g2 (clock-gated S, L and ring; mac_unit's O0 freezes during SCORE) is allowed for area only if (1) its signoff
  harden wc_ref3 is smaller than wc_ref2, and (2) a chip-level reset-anchored formal proof (BMC plus unbounded
  induction, ICG modelled faithfully, no assumes) shows identical chip pins for every input sequence. Otherwise
  fall back to g1 (port-identical at mac_unit), measured the same way. Power is still not an objective.

- Signoff (orchestrator-checked, 2026-11-26):
  - wc_ref2 = c06 + c09: 43,429.8 um2 (-1,481.8 vs x0 44,911.6; -3,389.4 / -7.2% vs the 46,819.2 baseline).
    Slew/cap/fanout 146/1/0, setup +39.42, hold +0.081, clean.
  - wc_ref3 = + g2: 44,446.2 (+1,016.4; CTS +1,660 from 4 clock trees and dummy loads). **g2 REJECTED.** g1 is being
    measured. The whole-chip tetris reference is wc_ref2. Fixing placement after step 32 (r32) has zero FIRM penalty.

- g1 signoff (wc_ref3g1, 2026-11-26, orchestrator-checked): 44,327.7 um2 (+897.9 vs wc_ref2). Clock buffers and
  inverters +610, ICGs +123. **g1 REJECTED.** Clock gating loses at signoff for both proposals, consistent with D12.
  The netlist for placement is final: wc_ref2 (c06 + c09).
- Note for the final full-chip equivalence: a whole-top miter from independent free power-up states fails even
  golden against golden. Unreset registers include top `sck_sync`/`cs_sync`/`config_chain`; controller `pos`, `token`,
  `q`, `second_pass`, `output_index`, `nibble`; the divider datapath; max_reg `M`. Use per-module proofs plus
  transitivity (each changed module equivalent under its frozen contract, all else byte-identical), or a reviewed
  equal-start-state antecedent. Decide at assembly.

- Whole-chip tetris (D11; orchestrator-checked 2026-11-26): the winner ga1 signs off at 43,394.7 um2 (-35.1 vs
  wc_ref2, all CTS dummy loads). Slew/cap/fanout 115/1/0, setup +40.03, hold +0.065, DRC/LVS/antenna 0, netlist
  identical. The r32 handoff (fix after step 32, LibreLane meta.substituting_steps) has zero FIRM penalty.
  Compaction gives no area (density converges at 84.0-84.1%). Replay: `pd_flow/chip_tetris/scripts/replay.py
  <ref run> <prefix> [--signoff]`; rerun it on the final netlist. Review: https://claude.ai/artifact/YTPEjCrPkbpH8oKAsBnvRH.

- Controller a11 (provisional; opt/best sha 5e1431f4; contract and review pending), signoff wc_ref4 = c06 + c09 + a11,
  tool placement: 43,151.0 um2 (-278.8 vs wc_ref2; synthesis estimate -829.8). Slew/cap/fanout 148/2/0 (cap 2 is at
  the D2 limit). Setup +39.36, hold +0.094, DRC/LVS 0. Open question: a11's own bridge proof relies on same-named
  unreset flops sharing their power-up value; the controller contract must settle this.

- D13 (user, 2026-11-26): "uh I dont want any capacitance violations ngl...". **Max-cap violations must be 0 at
  signoff, a hard constraint** that replaces the D2 waiver for cap. Every build so far had 1-2 cap violations, on
  post-GPL fanout-split buffers 1-19% over 0.2 pF. Fixes being measured on wc_ref4 (c06+c09+a11): A =
  RUN_POST_GRT_DESIGN_REPAIR true, B = DESIGN_REPAIR_MAX_CAP_PCT 25. Slew and fanout stay under the D2 waiver unless
  the user says otherwise.

- F3 (D13, 2026-11-26): zero cap needs MAX_FANOUT_CONSTRAINT 16 + DESIGN_REPAIR_MAX_WIRE_LENGTH 300. wc_cap_f =
  43,295.9 um2 (+144.9 vs wc_ref4), slew/cap/fanout 124/0/0, timing and signoff clean. Upsizing cannot fix cap: the
  limit is the design-wide 0.2 pF, and the drivers are buf_3 rated 1.06 pF. Post-GRT repair, cap-pct 25, fanout 16
  or 18 alone, and wire length alone all still leave 1-2 violations (`pd_flow/chip_flow_area/cap_zero/RESULTS.md`).

- D14 (user, 2026-11-26): "We need to run KLayout, thats for sure." Full KLayout DRC with TT-precheck decks must be
  clean on the final GDS. An audit agent (effort medium) is running on wc_cap_f; it is rerun on the final GDS.
- D15 (user, 2026-11-26): "We also want to fix slew vilations." The target is **0 max-slew violations at signoff**
  (replaces the D2 waiver for slew), at the least area. Cap = 0 (D13) and timing >= 0 still hold.
  **DEFERRED** (user: "dont worry about the slew placement right now. We will handle that later"). The final
  assembly ships with slew under the D2 band; the slew fix is a later task.
  **MET on 2026-11-27 (F7):** 0 max-slew violations at all 9 corners, for +248.1 um2.

- P1 (user, 2026-11-26, after the two-agent log review of the final run): "I need you to create subagents, with
  models of opus 5.5, efforts varying from high to max, to address each of these problems. Use as many agents as
  you deem necessary per problem. Do not address anything that has been waivered." On 2026-11-27: "also
  please fix the klayout DRC to be enabled and match tiny tapeout", and the queue for phases 2 and 3 (exact words
  in `POSTSIGNOFF_PLAN.md`), ending "In all cases do not change the behaviour".
- F4 (D13, D6; 2026-11-27): the harden itself now fails on a max-cap violation or a setup violation at any of the
  9 corners: `MAX_CAP_VIOLATION_CORNERS` and `SETUP_VIOLATION_CORNERS` are `["*"]` in `src/config.json`. Hold
  already failed at every corner. Max slew stays warn-only (D15 waiver; a slew violation fails the harden since
  F7). Acceptance gate for every run:
  `pd_flow/scripts/signoff_gate.py <run> --precheck <tt_precheck out_dir>` (exit 0 required). Layout unchanged
  (`postsignoff/flow_gate/`).
- F5 (D14 and the user's request above; 2026-11-27): KLayout DRC runs inside the flow and matches TT's precheck.
  `RUN_KLAYOUT_DRC` is 1 (below the template's do-not-change line, changed at the user's request), and
  `KLAYOUT_DRC_RUNSET` points at `src/klayout_drc/tt_precheck_drc.rb`, which runs TT's two precheck commands on
  TT's deck (open_pdks e8daeda, vendored unmodified in `src/klayout_drc/deck`, checked against `deck.sha256` on
  every run). Density stays excluded, as in TT's precheck. Any violation fails the harden. Drift check:
  `postsignoff/klayout_drc/verify_deck.sh --online`. `RUN_KLAYOUT_XOR` stays 0. Layout unchanged.
- F6 (2026-11-27): harden mirrors are prepared with `pd_flow/scripts/mirror_sync.sh` (exact commit, real commit
  id in `commit_id.json`), followed by `tt_tool.py --create-user-config` and `--harden`, as CI does.
- CI (2026-11-27, `postsignoff/ci_parity/`): CI's amd64 image under emulation reproduces CI's baseline build bit
  for bit and builds this design to the shipped layout (timestamp-free GDS hash `8bfc0042...`), also with F4 and
  F5 applied. No real CI run exists for any commit after 4d749b0: pushing is the user's call.
- CI `test` workflow (2026-11-27, `postsignoff/ci_test/`): the divider step failed because `$fscanf` returns 0 at
  end of file in Verilator 5.020 and -1 in 5.046. `test/divider/` now checks the exact vector count and a hash of
  every field instead. The divider RTL was never at fault.
- Datasheet (2026-11-27, `postsignoff/docs/`): `docs/info.md` is written from the RTL and passes TT's docs check.
- Gate-level test (2026-11-27, `postsignoff/gl_test/`, `postsignoff/gl_verify/`): the TT gate-level test failed at
  31 ns because the test's reset gave the flops 2 rising clock edges, not the documented 3; with a compliant
  reset the X power-up of the PDK flop models still fails on 4-state pessimism. Not a chip defect: two copies of
  `src/` from any power-up states give equal pins under the documented protocol (formal), and the chip EQY carries
  that to the shipped netlist. `test/top/test_top_qspi.py` now resets for 3 real edges and, at gate level, gives
  each X flop a random 0 or 1 once. An independent verifier approved with one change (an X at a later test start
  fails instead of being replaced), and that version landed. RTL and layout untouched.

- P2 (user, 2026-11-27, queued while phase 1 ran): "when this task is done, spawn 2 agents at opus 5.5 max to
  attempt to fix every waviered issue. For the slew issue, use the agentic flow specified in the PD workdlow.md
  guide." The waived items: slew at the slow corners (D15), the density markers TT's precheck excludes, and the
  `RSZ-0065` wire-length warning from F3.
- F7 (D15 and P2; 2026-11-27, commit 7026faf; `postsignoff/waived/`, `postsignoff/waived_verify/`): **zero
  max-slew violations at signoff for +248.1 um2 (43,544.0 um2), and `RSZ-0065` removed.** Cap and fanout
  stay 0. Worst slew 2.915 ns of 3.0, worst cap 0.1955 of 0.2 pF, setup +41.29 ns, hold +0.116 ns.
  - `src/w1_pnr.sdc` (LibreLane's `base.sdc` plus `set_load` on 33 nets) is read by the P&R steps only;
    `src/w1_signoff.sdc` is a byte copy of `base.sdc`, so signoff constraints are unchanged.
  - `MANUAL_GLOBAL_PLACEMENTS` hands the previous layout's placement back to the flow through the stock step
    `Odb.ManualGlobalPlacement` (all 1,351 cells; three moved toward their drivers). No step is added,
    removed or substituted.
  - `MAX_SLEW_VIOLATION_CORNERS` is `["*"]`: a slew violation at any corner fails the harden.
  - `DESIGN_REPAIR_MAX_WIRE_LENGTH` 300 -> 0. This reverses the wire-length half of F3; the fanout limit of
    16 stays.
  - `signoff_gate.py` defaults to zero slew and zero fanout violations (`postsignoff/integration/gate_zero_bands/`).
  - Creator and independent verifier, three planning rounds, planning gate and physical gate. The margins
    are thin (cap 4.5 fF, slew 85 ps), so acceptance rests on an identical build: arm64 and CI's amd64
    image give the same layout. Both files belong to this netlist and must be regenerated after any change
    that reaches synthesis (`AGENT_CONTEXT.md`, "Post-signoff rules").
  - **Open condition:** the first real TT CI build must give the timestamp-free GDS hash `2b6f65fe...`
    (`REPORT.md` section 10). It needs a push, which is the user's call.
  - Density markers: still waived; nothing in the tile was changed for them.
- F8 (P2, phase 3; 2026-11-27; `postsignoff/audit/`, `postsignoff/submission/`): **audits and clean branch.**
  - Two Fable 5.2 audits of the repository at 25c9e22f: no blocker. Every hash and metric quoted for the
    shipped layout reproduced from the two clean builds.
  - Closed from the audits: the composition of the three changed modules is now one machine proof
    (`postsignoff/audit/compose/`); clock connectivity of the netlist is checked (`clk_cone_check.py`); the
    acceptance script no longer has a fail-open path (commit 8429e61c); stale text corrected.
  - Not changed, known: the pinned gate scripts keep the gaps the audit lists (an unfinished run passes
    `signoff_gate.py` alone; `tt_precheck.sh` can leave stale results in a reused directory). The acceptance
    script covers both.
  - Clean branch `submission` (local, ca67175f): 88 files; no `pd_flow/`, no documents except `docs/info.md`
    (Tiny Tapeout requires it), comment-only edits, the signed-off GDS and LEF in `gds/` and `lef/`.
    `FINAL_SIGNOFF: PASS` against the signed-off build: 20 of 20 items identical on arm64 and amd64.
  - Verifier, stage 6 (`postsignoff/waived_verify/stage6/review.txt`): **the branch is accepted, no change
    required.** Its seven required changes are all on the acceptance tools: 1 to 6 are in commit cdf05165 with
    controls (`postsignoff/integration/controls_v4/`), not re-reviewed by it; 7 is the rule for the CI build
    (`postsignoff/submission/ci_accept_check.sh`).
  - Second acceptance with the hardened tools, fresh builds: `FINAL_SIGNOFF: PASS`, 22 of 22 items, LEF included
    (`postsignoff/submission/signoff_ca67175_v4/`).
  - Not pushed. Open, as before: the first real TT CI build (F7).

## Blockers as raised at Phase 0 (resolved by D1 to D3)
1. No SPICE simulator (ngspice/Xyce) on host or in the LibreLane container. Phase 4 requires
   post-layout SPICE verification and characterization. Proposed fix: `brew install ngspice`.
2. Baseline harden has 381 max-slew, 1 max-cap and 11 max-fanout violations, caused by the
   preserved `src/config.json` repair settings. The final physical gate cannot be "clean"
   unless those settings change or the violations are accepted as a pre-existing waiver.
3. Per-module hard-macro integration into a 90%-full 1×1 tile, with nested macros
   (ripple_add in mac_unit in controller), is likely to raise area or fail placement. That
   conflicts with the area objective. Proposed: integrate a macro only where it measurably
   reduces area, and otherwise keep the flat flow and report the macro as evidence.

## Exact next action
Nothing is queued. Phases 1 to 3 of `POSTSIGNOFF_PLAN.md` are done and committed locally; nothing is pushed.
What remains is the owner's:
- push (the clean branch `submission`, or a merge into `main`), after re-checking Tiny Tapeout's moving
  references (`postsignoff/audit/TRIAGE.md`, F2);
- then the first real CI build: `gds`, `docs` and `test` green, and the artifact's timestamp-free GDS hash equal
  to `2b6f65fe97a2d3d605ad4be2b0fad8c562ce16c7e7589f6fba4c4ea06cb043bf`. If it is not, the fallback of F7 applies.
  For the clean branch, the full check is `postsignoff/submission/ci_accept_check.sh <CI's run directory> <clean
  clone of the pushed commit>`: `CI_ACCEPT: PASS` accepts, anything else means the fallback
  (`postsignoff/submission/REPORT.md`, "Accepting the first real CI build").

## Completed modules
- ripple_add: golden retained; standalone tetris block signed off (DRC/LVS clean, SPICE characterized); not integrated (D3).
- max_reg, exp_lut: golden retained (contracts 17/17 and 16/16 on the shipped files).
- mac_unit: c09 integrated (contract 24/24). divider: c06 integrated (23/23). attention_controller: a11 integrated
  (15/15). The three together are proven against the golden core in one run (`postsignoff/audit/compose/`).

## Environment workarounds in place
- sby/eqy: run with `/usr/local/bin/python3 ~/.local/bin/{sby,eqy}`
- Harden: space-free mirror under `/Users/samuelzhang/ttharden/` made by `pd_flow/scripts/mirror_sync.sh <dir>`
  (F6; it refuses to overwrite the evidence mirrors), then `tt/tt_tool.py --pdk gf180mcuD --create-user-config`
  and `--harden`; `tt/` copied into the project (untracked)
- Regression: `pd_flow/scripts/regress.sh <logdir>`; area: `pd_flow/scripts/synth_area.py`
