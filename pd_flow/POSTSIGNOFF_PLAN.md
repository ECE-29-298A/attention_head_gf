# Post-signoff fixes: scoping and agent plan (2026-11-26)

**Status (2026-11-27 22:45 EST): phases 1, 2 and 3 complete, the verifier's stage 6 included. Open: the first
real TT CI build, which waits for the owner's push.**
- **Phase 1:** all seven agents reported and were checked (table "Phase 1 results"). The patches of D, F and G
  are applied and committed with the evidence. B's gate-level test fix landed in the version its independent
  verifier approved (`postsignoff/gl_verify/gl_test_v2.patch`).
- **Phase 2:** slew and the `RSZ-0065` warning are fixed in commit 7026faf (43,544.0 µm², +248.1; zero slew,
  cap and fanout violations at all 9 corners). The verifier passed the physical gate on both architectures.
  Density stays waived. Open condition: the first real TT CI build (section "Phase 2, implementation and
  physical gate").
- **Phase 3:** done. Two audits found no blocker (`postsignoff/audit/`). The clean local branch `submission`
  (ca67175f) rebuilds to the identical layout on both architectures (`postsignoff/submission/REPORT.md`).
  Section "Phase 3" at the end.

## Queued phases (user, 2026-11-27, while phase 1 was running)
> "when this task is done, spawn 2 agents at opus 5.5 max to attempt to fix every waviered issue. For the slew
> issue, use the agentic flow specified in the PD workdlow.md guide. When this is done, have 2 fable agents audit
> the entire repo, then create a branch which is cleaned up, so remove every doc and leabe only the final cleaned
> version of the code and gds for submission. In all cases do not change the behaviour"

> (later, same night) "also please fix the klayout DRC to be enabled and match tiny tapeout"

- **In-flow KLayout DRC (started with phase 1, agent G below).** The switch is `"RUN_KLAYOUT_DRC": 0` in
  `src/config.json` below the do-not-change line, and the flow has no deck configured
  (`KLAYOUT_DRC_RUNSET` is null). The user explicitly allowed changing that flag. "Match Tiny Tapeout" means
  the same deck version (e8daeda), deck selection and switches as TT's precheck, antenna deck included,
  density excluded exactly as TT excludes it.
- **Phase 2: waived items.** Two Opus 5.5 agents at max effort attempt every waived item:
  - max-slew violations at the slow corners (D15 target: 0, at least area, with cap 0 and timing legal);
  - the density markers TT's precheck excludes (the rest of D14; in-flow KLayout DRC is agent G's job);
  - the `[RSZ-0065]` wire-length warning from F3.
  The slew fix follows the physical-design flow in `~/Documents/MASTER_WORKFLOW.md`: an architect and an
  independent verifier agree a plan (planning gate), then implementation is checked at the physical gate.
  One agent is the creator (plan, then implement); the other is the verifier in a separate context.
- **Phase 3: audit and submission branch.** Two Fable agents audit the entire repo. Then a cleaned-up branch
  is created locally with every doc removed, leaving only the final cleaned code and the GDS for submission.
- **Constraint on everything:** no behaviour change. Any RTL text cleanup must be proven equivalent, and the
  submitted GDS must be the signed-off one.
- **Order of work:** phase 1 results are verified, applied and committed locally first, because phase 2 builds
  on them (flow gate, CI parity result, mirror-sync script). The final re-signoff runs after phase 2, since
  phase 2 changes the layout.

Source of the problem list: the two-agent log review of the final run (HEAD 4f61220). Waived items are
out of scope: slow-corner slew (D15/D2), in-flow KLayout DRC off (D14), the F3 wire-length warning.

## Facts verified while scoping
- **CI harden versions match local.** `tt-gds-action@ttgf26c`'s `gds` job uses LibreLane 3.0.14 (Docker image
  `ghcr.io/librelane/librelane:3.0.14`) and PDK ciel 54435919, the same as the local harden. Only CI's
  `precheck` job uses PDK e8daeda. CI is x86-64; the local image is arm64.
- **CI has only ever built the baseline source.** Pushed commits 03de4ac, b2623b1, d9bdd50 and 4d749b0 have
  identical `src/`, `info.yaml` and `test/`. Local is 6 ahead and 1 behind `origin/physical-design`
  (4d749b0, a collaborator's docs commit).
- **CI results on every pushed commit:**
  - `gds` workflow: `gds`, `precheck`, `viewer` pass; `gl_test` fails.
  - `docs` workflow: fails at "Build docs" (`docs/info.md` is the template).
  - `test` workflow: fails at "Run divider block test": `tb_divider.sv:86 ... Incomplete vector file` at
    276.7 ms. Locally it passes 1,099,545 vectors and finishes at 277 ms (Verilator 5.046). CI installs
    Verilator from apt on ubuntu-24.04. Lead, unverified: `$fscanf` returns a different value at end of file
    there, so the check `status == -1` fails after every vector has passed. The steps after it
    (`make -C test/spi_byte test lint`) have never run in CI.
- **Run IDs:** gds 45930433662 (4d749b0; artifacts `GDS_logs`, `tt_submission`, `precheck_reports`,
  `gatelevel_test_results`), gds 45773354136 (03de4ac), test 45930433664, docs 45930433745.
  CI's gl_test uses iverilog 13.0, as does this machine.
- **Checker settings** (run `resolved.json`): `MAX_SLEW_VIOLATION_CORNERS` and `MAX_CAP_VIOLATION_CORNERS`
  are `['']`, `SETUP_VIOLATION_CORNERS` is unset (typical corners only), `HOLD_VIOLATION_CORNERS` is `['*']`.
  None is set in `src/config.json`, `tt/*.py` or `user_config.json`.
- **Reset rule:** `src/project.v:24-27`: the SCK/CS# synchroniser flops have no reset; the host must hold CS#
  high during reset for at least 3 clocks.
- **Minor items:** "906 rules" appears at `REPORT.md:62` and `drc_klayout/REPORT.md:59`. `src/accum.v` is
  0 bytes, untracked, unreferenced. The mirror's git HEAD is 03de4ac, which is what `commit_id.json` records.
- **Workflow rules** (`~/Documents/MASTER_WORKFLOW.md:10`): commit accepted changes locally, never push;
  independent creator and verifier contexts; never weaken verification.

## Agent plan (all Opus 5.5)
| Agent | Problem | Effort | Workspace, scratch prefix | Delivers |
|---|---|---|---|---|
| A `ci_parity` | Will CI's x86-64 build of HEAD meet signoff? | xhigh | `pd_flow/postsignoff/ci_parity/`, `~/ttharden/cip_*` | CI-vs-local baseline comparison; emulated amd64 harden of baseline and HEAD; precheck; `config.patch` only if a decision breaks |
| B `gl_test` | TT gate-level test fails on X at 31 ns | max | `pd_flow/postsignoff/gl_test/`, `~/ttharden/glt_*` | Root cause; test-or-design verdict; formal check over power-up states; `test.patch`; negative control; REPORT wording |
| C `docs` | `docs/info.md` is the template | high | owns `docs/info.md`; `~/ttharden/doc_*` | Datasheet text traced to RTL (`SOURCES.md`); `--check-docs` passing |
| D `flow_gate` | Flow cannot fail on cap or slow-corner setup | xhigh | `pd_flow/postsignoff/flow_gate/`, `~/ttharden/gate_*` | `config.patch` (checker corners, stale CTS comment at `config.json:57`); `pd_flow/scripts/signoff_gate.py`; positive and negative controls; slew stays warn-only |
| E `provenance` | Stale commit id, rule-count nit, stray file | high | `pd_flow/postsignoff/provenance/`, `~/ttharden/prov_*` | Mirror-sync script that records the real commit; fix "906 rules"; delete `src/accum.v` |
| F `ci_divider` | CI `test` workflow fails at the divider step | high | `pd_flow/postsignoff/ci_test/`, `~/ttharden/cidiv_*` | Reproduction in `ubuntu:24.04`; patch for `test/divider/`; the rest of `test.yaml` run on HEAD in that container |
| G `klayout_drc` | In-flow KLayout DRC is off; enable it and match TT (user request) | max | `pd_flow/postsignoff/klayout_drc/`, `~/ttharden/kdrc_*` | `klayout_drc.patch`; category-list diff against TT precheck; negative control; CI viability; layout unchanged |

After they finish:
1. An independent verifier (xhigh) audits B's fix.
2. The orchestrator reviews and applies the patches, then commits locally with explicit paths.
3. Final re-signoff on the committed tree: harden, compare with GDS 12ee6427, TT precheck, EQY, gate-level test.

## Shared rules for the agents
- Run flows and tests only in space-free scratch copies, never inside the repo tree.
- Never write into `~/ttharden/attention_head_gf`, `baseline_h0`, `fa_ref`, `wc_*`, `md_drc`, the shipped
  precheck directory, `pd_flow/final_assembly/` or `pd_flow/baseline/`.
- No commit, push, pull or fetch. GitHub access is read-only (`gh run view`, `gh run download`).
- `src/`, `test/`, `info.yaml`, `tt/` and `.github/` change only through patches the orchestrator applies.
- At most 2 LibreLane containers at once across all agents (Docker VM has 7.65 GiB).
- Never repoint the local `ghcr.io/librelane/librelane:3.0.14` tag (arm64); pull amd64 by digest or under
  another tag.
- Claims about every state need formal evidence (SBY/EQY); sampled simulation is for debugging only.

## Phase 1 results (orchestrator log)
Patches are applied and committed together once every phase-1 agent has finished, so the tree stays stable
under the agents still running. Subagents cannot write `REPORT.md` files (harness restriction); the
orchestrator writes each one from the agent's hand-back.

| Agent | State | Result | Orchestrator check |
|---|---|---|---|
| E `provenance` | done 01:05 | `pd_flow/scripts/mirror_sync.sh`; "906 rules" corrected; `src/accum.v` deleted | Script read; scratch build records 4f61220 and matches shipped netlist/DEF/GDS; shipped mirror intact; also fixed "37 rules" at `drc_klayout/REPORT.md:60` |
| F `ci_divider` | done 01:06 | Root cause: `$fscanf` at EOF returns 0 in Verilator 5.020, -1 in 5.046. `ci_test/ci_test.patch` (not yet applied) | Patch read; applies; own scratch run passes 1,099,545 vectors; negative-control logs read |
| C `docs` | done 01:08 | `docs/info.md` rewritten from the RTL; TT docs check passes; list of stale docs and comments in `postsignoff/docs/REPORT.md` | Page read in full; worked example recomputed by hand; pins, reset, flash command and all 25 table entries checked against RTL; docs check re-run, exit 0 |
| D `flow_gate` | done 01:10 | `flow_gate/config.patch` (cap and setup checkers fail at every corner; CTS comment fixed; not yet applied); `pd_flow/scripts/signoff_gate.py` | Patch adds exactly 2 keys, nothing below the do-not-change line; positive control layout equals shipped (nl/pnl/def/odb/metrics, GDS minus timestamps); negative controls fail the harden; gate run by me on shipped (pass) and 3 controls (fail) |

## Phase 2 preparation (orchestrator notes, 2026-11-27 01:15)
Facts read from the shipped run (`~/ttharden/attention_head_gf/runs/wokwi`), for the phase-2 briefs:
- Slew at `max_ss_125C_3v00` (`55-openroad-stapostpnr/max_ss_125C_3v00/checks.rpt`): 124 violating pins (driver
  and load pins are both counted), limit 3.0 ns on every one, no port among them. Worst 4.626 ns
  (`_1029_/ZN` to `_2274_/I`), median 3.38 ns, least 3.045 ns. 81 of the 124 are within 0.5 ns of the limit.
- Settings in `resolved.json`: `MAX_TRANSITION_CONSTRAINT` 3, `DESIGN_REPAIR_MAX_SLEW_PCT` 0,
  `DESIGN_REPAIR_MAX_CAP_PCT` 10, `DEFAULT_CORNER` nom_tt (repair works at the typical corner),
  `PNR_SDC_FILE` and `SIGNOFF_SDC_FILE` unset, `RUN_POST_GRT_DESIGN_REPAIR` false,
  `RUN_POST_GPL_DESIGN_REPAIR` true, `RUN_POST_CTS_RESIZER_TIMING` true.
- D15 text (`PROGRESS.md:181`): target 0 max-slew violations at signoff, at the least area; cap 0 (D13) and
  timing >= 0 still hold. The signoff limit itself (3 ns) is not to be relaxed: that would weaken the check.

Protocol for the two phase-2 agents (Opus 5.5, max), following MASTER_WORKFLOW phases 3 and 4:
1. Creator (architect) and verifier start together in separate contexts. Both study
   `~/Desktop/HW_tetrising_ai/` and the PDK. The verifier derives its own violation list, causes, acceptance
   checks and negative controls before it sees the creator's plan.
2. Planning gate: the orchestrator passes the plan to the verifier; they iterate until the verifier approves;
   the orchestrator inspects both.
3. The creator implements. Physical gate: the verifier re-derives the evidence (signoff gate, TT precheck,
   chip EQY, gate-level test, layout comparison); the orchestrator inspects it, then commits locally.
4. The same pair handles the other waived items (density markers, `[RSZ-0065]`), creator then verifier.
| A `ci_parity` | done 01:23 | CI's amd64 image under emulation reproduces CI's baseline bit for bit and builds HEAD to the shipped layout; precheck 12/12 on that GDS; no config change needed | Image architectures and nix env hashes checked; baseline (CI, emulated, arm64) and HEAD (arm64, emulated) hashes recomputed; metrics diffed (only leakage, 8th digit); gate run by me on the amd64 build: PASS 11/11 |
| G `klayout_drc` | done 01:53 | `klayout_drc/klayout_drc.patch` (not yet applied): wrapper runset + TT's e8daeda deck vendored in `src/klayout_drc/`, `RUN_KLAYOUT_DRC` 1; in-flow result equals TT precheck; violations fail the flow | Wrapper read in full; 47 deck files byte-identical to the installed e8daeda deck (own comparison); commands match `precheck.py`; LibreLane step code read; clean run: same 739 + 24 categories as the shipped precheck, 0 items; layout equals shipped; negative-control and failure-path logs read |
| B `gl_test` | done; fix landed 05:00 | Root cause: HEAD's test gave the gate-level flops 2 rising edges in reset, not the documented 3; with a compliant reset the X-power-up simulation still fails on 4-state pessimism. Test-only fix: 3 real edges, a random 0 or 1 once for each X flop, then a no-X assertion. Two-copy formal miters in `gl_test/formal/` | Independent verifier (Opus, xhigh): APPROVE WITH CHANGES; its `gl_verify/gl_test_v2.patch` landed (an X at a later test start now fails instead of being replaced) with its corrected report wording. Orchestrator: delta read; own gate-level runs (shipped netlist passes, HEAD's test fails at 31 ns, own mutant fails); `regress.sh` 6 of 6; CI-like container steps all pass |

Integration check by the orchestrator (02:05): HEAD + the patches of D, G and F in scratch mirrors
`~/ttharden/orch_p1_arm64` and `~/ttharden/orch_p1_amd64` (CI's image, emulated, 4 threads). Both hardens exit
0; `signoff_gate.py` passes 11/11 on both, in-flow KLayout DRC 0; `nl`, `pnl`, DEF, ODB equal to the shipped run;
timestamp-free GDS hash `8bfc0042...` on both. D and G's patches give the same tree in either order.
`regress.sh` on the patched tree: 6 of 6 suites pass.

Clean rebuild of the phase-1 commit (02:33): `mirror_sync.sh ~/ttharden/orch_head_17808ff`, harden rc 0,
`tt_precheck.sh` 12/12 (`postsignoff/integration/tt_precheck_17808ff/`), `signoff_gate.py` PASS 12/12 with the
precheck bound to the run's GDS, `commit_id.json` = 17808ff. `nl`, `pnl`, DEF, ODB equal to the shipped run;
timestamp-free GDS hash `8bfc0042...`. This run is the phase-2 reference (read only).

## Phase 2 (launched 2026-11-27 02:40)
Two Opus 5.5 agents at max effort, as the user specified. Phase 1's last item (the gate-level test fix) is
still with its verifier; phase 2 does not depend on it, so the two run side by side.

| Agent | Role | Workspace, scratch prefix |
|---|---|---|
| `waived_creator` | architect, then implementer (MASTER_WORKFLOW agents 4 and 6) | `postsignoff/waived/`, `~/ttharden/wv_*` |
| `waived_verifier` | independent verifier (agent 5), plan and implementation | `postsignoff/waived_verify/`, `~/ttharden/wvv_*` |

Rounds: (1) both work alone: the creator writes the plan, the verifier its own analysis and acceptance
checklist; (2) planning gate: the orchestrator passes the plan to the verifier and the findings back, until
the verifier approves and the orchestrator has inspected both; (3) the creator implements; (4) physical gate:
the verifier re-derives the evidence, the orchestrator runs the gate, the amd64 rebuild, TT precheck, chip
EQY and the gate-level test, then commits and publishes the review page.

Interruption (2026-11-27, between about 03:00 and 04:50 EST): the account's usage limit stopped all three
running agents (gate-level test verifier, phase-2 creator, phase-2 verifier) mid-task. No container or
simulator was left running. Their files were intact: the gate-level verifier had written its stage 1 and
stage 2 notes and a revised patch (`gl_verify/gl_test_v2.patch`); the creator had 33 trial hardens
(`~/ttharden/wv_t01` to `wv_t33`, `waived/plan/experiments.csv`) but no `PLAN.txt` yet; the phase-2 verifier
had its violation tables and most of its tools. All three were resumed at 04:52 with their context, told to
check for half-finished runs first and not to repeat completed work.

Re-signoff of the phase-1 commit c4643b6 (05:10; `postsignoff/integration/signoff_c4643b6/`, script
`postsignoff/integration/final_signoff.sh`, which the orchestrator also uses on the final commit):

| Check | Result |
|---|---|
| Clean build on arm64 | rc 0; `commit_id.json` records c4643b6 |
| TT precheck | 12/12 |
| Signoff gate (bound to that precheck) | PASS 12/12; area 43,295.9 µm², cap 0, setup +39.532 ns, hold +0.0991 ns, slew 124 (inside the waiver band) |
| Chip equivalence against `src/` | PASS, 314 of 314 flops matched; negative control fails as it should |
| TT gate-level test on the built netlist | 3 pass, 1 skip |
| Clean build on CI's amd64 image (emulated) | rc 0; gate 11/11; netlist, DEF and ODB identical to arm64; timestamp-free GDS hash `8bfc0042...` on both |

### Phase 2, planning round 1 (results in by 05:23)
- **Verifier, stage 1** (`postsignoff/waived_verify/stage1/analysis.txt`, `acceptance.txt`, tools and controls):
  - Cause of the slew violations: the only slew repair (step 32) works on a placement estimate with about a third
    of the signoff wire capacitance, before legalization lengthens wires by 34 %. With no wire, no net violates.
  - Costs it measured: upsizing the 23 drivers clears all corners for +270.0 µm² in an STA what-if at fixed
    parasitics (not built); its best config-only build has slew 0 and cap 0 at +1,786.9 µm² but 10 fanout
    violations per corner (clock-tree dummy loads), so it is not acceptable.
  - W2: only M4.4 is reachable inside the tile (33.35 % with relaxed fill; TT precheck still 12/12); it recommends
    leaving density waived. W3: the warning goes only if the 300 µm limit goes, and cap must then reach 0 another way.
  - 12-item acceptance checklist with scripts, each controlled on the reference (slew checks fail, the rest pass).
- **Creator, plan** (`postsignoff/waived/plan/PLAN.txt`, `experiments.csv`, 38 trials `~/ttharden/wv_t*`):
  - W1 proposal (trial t30; rehearsal t37 from the exact file text; t38 on CI's amd64 image): a P&R-only SDC with
    `set_load` on 30 nets (signoff reads a byte copy of the default SDC), post-global-route repair on an estimate
    calibrated to signoff extraction, `MAX_SLEW_VIOLATION_CORNERS ["*"]`. Measured: 43,693.3 µm² (+397.4, +0.92 %),
    slew, cap and fanout 0 at 9 corners, worst slew 2.9569 ns, setup +40.990 ns, hold +0.1002 ns, DRC/LVS/antenna 0.
  - W2: change nothing. W3: keep the 300 µm limit; alternative t34 removes the warning at +414.9 µm² (worst slew
    2.9888 ns), not yet rehearsed.
- **Orchestrator's own checks on the plan:** gate on t37 with zero bands and its precheck: PASS 12/12; all 9 signoff
  corners read `w1_signoff.sdc`, whose hash is the image's `base.sdc`; LibreLane's `rcx.tcl` does not read the layer
  RC settings; controls t07 and t21 differ from the reference in 0 of 313 metrics.
- **Planning gate not closed.** Sent 05:23: the plan to the verifier for review (verdict per item); to the creator,
  two open measurements: placement on top of the fix through the existing r32 handoff (`pd_flow/REPORT.md` section 7
  says the D15 fix "requires re-running the placement replay"; the frozen-layout bound is +257 to +270 µm²), and the
  W3 candidate brought to full evidence.

### Phase 2, planning gate: verifier's review of round 1 (06:21)
`postsignoff/waived_verify/stage2/review.txt`. It ran its checklist on the creator's builds (t37, t38, t30, t34).
- **W1: APPROVE WITH CHANGES.** Every check it could run passes (slew, cap, fanout 0 at 9 corners from the reports
  and from its own STA; signoff read the default SDC content at every corner; EQY with negative control; precheck
  and gate 12/12). Required: build on HEAD and reproduce the rehearsal exactly on both architectures; correct the
  claim that only P&R steps read the P&R SDC (the IR-drop report reads it too: its power figure moves by 1.1 to
  1.7 %; extraction and the antenna check are proven unaffected); a fail-closed configuration diff as a gate
  item; the gate-level test unconditional; the first real CI build must give the same GDS hash.
- **New warning class.** The post-global-route repair step prints 1,001 `EST-0026` lines when its final global
  route needs a third overflow-removal iteration. It does not reach the shipped layout, but it is a warning the
  fix adds.
- **W2: APPROVE** leaving the tile unchanged (a Metal4 fill is feasible and passes the precheck, but density is
  TT's at chip level and fill added after extraction is not signed off).
- **W3: keeping the 300 µm limit REJECTED**, because the owner asked to attempt every waived item and t34 removes
  the warning for a real reason at +17.5 µm² (worst slew 2.9888 ns against 2.9569 ns). t34 approved with changes.
- **Placement handoff (r32):** its checks accept exactly the documented substitution, with the step list pinned.
  It found that the two substitution entries are order-sensitive: reversed, the replay vanishes silently.
- **Orchestrator decisions:** W3 is in scope (primary target: slew 0, cap 0, fanout 0, no RSZ-0065, least area;
  the best candidate that keeps the limit stays as the measured alternative); prefer a candidate without the new
  warning when the area difference is small; every candidate is rebuilt from HEAD. Passed to the creator, whose
  round 2 (placement on top of the fix, W3 to full evidence) is running.

### Phase 2, planning round 2: creator's result (07:31)
`postsignoff/waived/plan/PLAN_round2.txt`, tables in `plan/r2_tables.txt`. 21 hardens and 10 step-32 probes.
- **Primary candidate (trial n03), fixes W1 and W3 together:** 43,594.5 µm², **+298.6 (+0.69 %)**. Slew, cap and
  fanout 0 at all 9 corners; worst slew 2.9279 ns (72 ps under the limit); setup 41.374 ns, hold 0.1109 ns.
  `RSZ-0065` gone, no `EST-0026`, no new warning class.
- **What it changes:** `src/config.json` and two new SDC files. P&R-only `set_load` on 37 nets; signoff SDC
  = LibreLane's `base.sdc` byte for byte; `DESIGN_REPAIR_MAX_WIRE_LENGTH` 300 → 0;
  `MAX_SLEW_VIOLATION_CORNERS ["*"]`; `MANUAL_GLOBAL_PLACEMENTS` for all 1,351 cells, applied by the stock
  step `Odb.ManualGlobalPlacement` (no `meta`, step list unchanged, no post-global-route repair).
- **Placement:** the signed-off layout's own placement, with the cells the repair step resized or added
  re-legalized at minimum displacement and two loads moved next to their drivers.
- **Alternative that keeps the 300 µm limit (g02):** +379.8, 12 ps margin, adds `EST-0026`. Dominated by the
  primary on area, margin and warnings.
- **Orchestrator checks:** both patches apply at HEAD; the rehearsal mirrors are HEAD plus the exact patch; my
  own hashes agree across the trial and the arm64 and amd64 rehearsals (GDS without timestamps `49b2c275…`);
  gate 12/12 with zero slew and fanout bands; signoff SDC hash equals the image's `base.sdc`; the placement
  step is stock and fails the harden on an unknown instance name.
- **Open:** the verifier's configuration check rejects `MANUAL_GLOBAL_PLACEMENTS` (not on its allowlist). Sent
  to the verifier at 07:31 for a delta review: its own checklist on the rehearsals, whether the handoff is
  acceptable and under which fail-closed checks, cap margin without the limit, and whether stopping at +298.6
  is justified against the +257 to +270 in-place bound.

### Phase 2, planning gate: verifier's review of round 2 (08:04)
`postsignoff/waived_verify/stage3/review.txt`. Its own tools on both rehearsals of n03.
- **n03: APPROVE WITH CHANGES.** Its whole checklist passes on the arm64 and amd64 rehearsals; the trial and
  both rehearsals are identical in every view and in all 312 metrics; behaviour unchanged (EQY, negative
  control, gate-level test); "no warning class added" confirmed over metrics, `warning.log` and every step
  log (one more `ORD-0039` line, from the placement step that now runs).
- **Placement handoff: accepted under the verifier's own checks.** Measured on single-step re-runs: an unknown
  name or a fixed cell in the dictionary fails the harden; an instance missing from the dictionary, a position
  finer than the grid and a wrong row orientation are applied **silently**. Its new check (A13) catches the
  three silent cases and requires that detailed placement moves nothing after the handoff. It regenerated the
  dictionary byte for byte with the creator's generator.
- **Max cap (D13): 0 at all 9 corners, but with 1.0 fF of margin.** `fanout24/Z` (net24, 16 loads, 457.5 µm)
  is at 0.19899 of 0.2 pF at max_ss (ratio 0.9949; the signed-off layout's worst is 0.8751). The same buffer
  violated (0.2043 pF) in the trial that only removed the 300 µm limit. So the acceptance basis must be exact
  identity of the build, which three builds on two architectures show.
- **Area: one bounded experiment still worth running.** On n03's own routes, four of the 37 loads buy driver
  upsizes the nets do not need (46.1 µm²). Reverting them in its STA keeps slew, cap and fanout at 0.
- **Gate list:** 12 required changes (its A3 v3 with a pinned dictionary hash, A13, step parity against the
  reference, generator provenance, cap margin, input pins, a hard real-CI check with a fallback, comment and
  plan corrections).
- **The 300 µm alternative (g02):** confirmed dominated; not developed further.
- **Orchestrator decisions:** run the experiment (3 arm64 hardens at most; n03 is the fallback). No area is
  spent on cap margin: D13 is zero violations, met at every corner, and phase 1 showed the emulated CI image
  reproduces real CI artifacts bit for bit. The thin cap margin is reported to the owner. Sent to the creator
  at 08:04 as the final planning round, with the required corrections.

### Phase 2, planning round 3 and gate closure (09:53)
- **Experiment (creator, 3 hardens).** n03 without the four unneeded loads gave +252.5 but failed on one of the
  four nets (`_0009_`, 3.083 ns). Keeping that one load passes at +267.8 (r3c). Moving the flop it drives 69 µm
  toward its driver instead passes at **+248.1 (r3d)**, the final candidate.
- **r3d:** 43,544.0 µm² (+0.57 %). Slew, cap and fanout 0 at all 9 corners. Worst slew 2.9148 ns (85 ps
  margin); worst cap ratio 0.9776 (`fanout24/Z`, 0.1955 of 0.2 pF, 4.5 fF margin); setup 41.290 ns, hold
  0.1164 ns. 33 P&R-only loads, 1,351 placed cells. No warning class added; `RSZ-0065` removed.
  `postsignoff/waived/plan/PLAN_round3.txt`, patch `plan/proposed_r3/final_r3d/final_r3d.patch`.
- **Verifier, stage 4** (`postsignoff/waived_verify/stage4/review.txt`): **close the planning gate, approve
  with changes.** Its full checklist passes on both rehearsals with r3d's pins, its controls fail as they
  must, and it names no further experiment (what is left is at most 30.7 µm² at margins smaller than this
  round's prediction errors). Required: its pin check on the implementation build, a complete fallback if a
  real CI build is not hash-identical, and telling the owner that both margins are within route noise.
- **Orchestrator checks on r3d:** patch applies at HEAD; rehearsal mirrors are HEAD plus the patch; my own
  hashes agree across the trial and both rehearsals; my own computation of the dictionary pin matches; gate
  12/12 with zero bands.
- **Owner told** (session message, 09:53) that the cap and slew margins are thin and acceptance rests on an
  identical build.
- **Implementation:** the exact patch applied on a temporary local branch `w1-impl` with the two agents'
  workspaces; `physical-design` moves to it only if the physical gate passes.

### Phase 2, implementation and physical gate (10:05)
- **Commit 7026faf** (first on a temporary branch `w1-impl`): the exact patch, `git apply` without whitespace
  fixing, plus the two agents' workspaces. Raw trial logs (`trials/*/harden.log`, `probe.log`) stay on disk,
  ignored.
- **Orchestrator's acceptance** (`postsignoff/integration/signoff_7026faf/`, script `final_signoff.sh` with
  `FANOUT_BAND=0`, slew band 0 and `EXPECT=` the arm64 rehearsal):
  - harden rc 0 on arm64 and on CI's amd64 image; netlist, powered netlist, DEF, ODB, timestamp-free GDS
    (`2b6f65fe…`) and all 312 metrics equal between the two;
  - 16 of 16 layout views equal to the rehearsal (`expect_compare.sh`);
  - TT precheck rc 0; gate 12/12 with zero bands; chip EQY PASS, negative control FAIL; gate-level test 3
    pass, 1 skip; regression suites 6 of 6.
- **Verifier, stage 5** (`postsignoff/waived_verify/stage5/review.txt`): **physical gate PASS on both
  builds.** Its section-H checklist with its own tools; pin check 67 of 67 on each; outputs equal to the
  rehearsal's apart from the raw GDS hash (timestamps) and, on amd64, the thread numbers in the file names
  of one step's per-corner environment dumps. It asked for the review page to be committed and pointed out
  the incomplete CI fallback in the creator's round-3 plan (now marked there).
- **Verifier, follow-up** (`postsignoff/waived_verify/stage5/followup.txt`), on the uncommitted follow-up:
  - gate defaults 0/0: **accepted** (only the defaults change; its own 64 controls). From this commit on its
    pin check is `stage5/gate/pins_check.sh`, which pins the new gate and has a `--fallback` mode;
  - `final_signoff.sh` and `expect_compare.sh`: **accepted as the record of what ran; not to be reused
    unchanged.** Four paths fail open (none was taken in this run): a view missing from both builds compares
    as SAME, no run argument, `EXPECT` equal to the run under test, and an exit status of 0 whatever failed;
  - ten statements in my write-ups corrected before the commit.
- **Branch:** `physical-design` fast-forwarded to 7026faf, `w1-impl` deleted. Local only.
- **Follow-up commit:**
  - `scripts/signoff_gate.py` defaults to zero slew and zero fanout violations. Controls:
    `postsignoff/integration/gate_zero_bands/` (the new run passes; the previous signed-off run fails by
    default and passes with `--slew-band 381 --fanout-band 11`; six single-fault copies fail on the changed
    metric only). The phase-1 control scripts in `postsignoff/flow_gate/scripts/` were recorded with the old
    defaults; they reproduce at commit c4643b6.
  - the two phase reports, the verifier's stage 5, the acceptance evidence, `final_signoff.sh` and
    `expect_compare.sh` as run, the review page `review_artifacts/slew_fix_r3d.html` (private artifact
    https://claude.ai/artifact/Rk7eWafJ4TnfLiz5T7PAkd), and the updates to `REPORT.md` (section 10),
    `PROGRESS.md` (F7) and `AGENT_CONTEXT.md`.
- **Open condition (verifier's check 15):** the first real TT CI build of the pushed commit must exit 0 and
  give the timestamp-free GDS hash `2b6f65fe97a2d3d605ad4be2b0fad8c562ce16c7e7589f6fba4c4ea06cb043bf`. If the
  hash is anything else, that GDS is not signed off (binding text: `stage4/review.txt`, required change 2):
  - run the verifier's checks 3 to 14 on CI's run directory, including the step-32 DEF pin `dd4683e6…` in
    check 10 (`stage5/gate/pins_check.sh --fallback`);
  - if CI's netlist or powered netlist differs from `faee9843…` / `39e40bcc…`, also run A7 (equivalence
    with its negative control) and A9 (gate-level test);
  - accept only if all pass; if CI's run directory is not available in full, revert.
  Pushing is the user's call.
- **Kept outside the repo, needed to reproduce:** `~/ttharden/orch_head_17808ff` and `~/ttharden/wv_p_r3a`
  (generator inputs), `~/ttharden/orch_7026faf_arm64` and `_amd64` (the accepted builds),
  `~/ttharden/wv_r3p_r3d_arm` and `_amd` (rehearsals), `~/ttharden/orch_c4643b6_arm64` (previous layout).

## Phase 3 (2026-11-27, 10:35 to 17:15; interrupted by the usage limit from 11:15)
- **Audits** (two Fable 5.2 agents at default effort, on commit 25c9e22f; reports as handed back in
  `postsignoff/audit/`):
  - A, design and submission readiness: no blocker. It produced the keep and remove lists the clean branch
    follows and showed that the files to remove are read by nothing that stays.
  - B, the `pd_flow/` evidence, the behaviour chain and the gates: no blocker. It reproduced every quoted hash
    and metric from the two clean builds. It found two gaps in the evidence (the composition step was prose; the
    chip equivalence does not check clocks), fail-open paths in the gate and acceptance scripts (none taken at
    7026faf), and stale text.
  - What each finding led to: `postsignoff/audit/TRIAGE.md`.
- **Acceptance tooling** (commit 8429e61c): `final_signoff.sh` and `expect_compare.sh` reworked, new
  `clk_cone_check.py` and `run_complete_check.py`, 50 control cases plus a wrong-reference run of the whole script.
  The four scripts the verifier pins are unchanged, so its pin check still holds (71 of 71 on both 7026faf
  builds, `postsignoff/audit/pins_head/`).
- **Clean branch `submission`** (local, ca67175f; `postsignoff/submission/REPORT.md`): removals, comment-only
  edits, the signed-off GDS and LEF. Acceptance of its head: `FINAL_SIGNOFF: PASS`, 20 of 20 items identical to
  the signed-off build on arm64 and on CI's amd64 image.
- **Kept outside the repo, in addition to the list above:** `~/ttharden/orch_sub_ca67175_arm64` and `_amd64` (the
  clean branch's builds).
- **Not done, on purpose:** nothing was pushed; the pinned gate scripts were not edited; the untracked files that
  were in the working tree before this work (`TEST_PLAN.md`, two precheck directories, one layout review
  directory) were left alone.
- **Verifier, stage 6** (17:01 to 22:05, with stalls; bounded by the orchestrator at 21:55;
  `postsignoff/waived_verify/stage6/review.txt`): the branch `submission` is accepted, no change required. Seven
  required changes on the acceptance tools:
  - 1 to 6 fixed in commit cdf05165 (clock checker rewritten to read tokens; fresh SUMMARY; verdict note with
    `ALLOW_DIRTY_TOOLS`; bounded amd64 wait; LEF compared and the reference pinned by its hashes; tag and evidence
    directory checked; `regress.sh` checks every block). Controls in `postsignoff/integration/controls_v4/`.
  - 7, the rule for the first CI build of the clean branch: `postsignoff/submission/ci_accept_check.sh`.
  - The verifier did not review the fixes. It did not run `final_signoff.sh` end to end; three end-to-end
    failure runs were added afterwards (`controls_v4/control_end_to_end.txt`).
- **Second acceptance of the clean branch** with the tools at cdf05165, fresh builds on both architectures:
  `FINAL_SIGNOFF: PASS`, 22 of 22 items identical to the pinned reference
  (`postsignoff/submission/signoff_ca67175_v4/`). Builds: `~/ttharden/orch_sub_ca67175_v4_arm64` and `_amd64`.
