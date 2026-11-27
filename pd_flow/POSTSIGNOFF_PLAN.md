# Post-signoff fixes: scoping and agent plan (2026-11-26)

**Status (2026-11-27 05:00 EST): phase 1 complete; phase 2 running.** All seven phase-1 agents have reported
and been checked (table "Phase 1 results"). The patches of D, F and G are applied and committed with the
evidence. B's gate-level test fix landed in the version its independent verifier approved
(`postsignoff/gl_verify/gl_test_v2.patch`). Phase 2 is at its planning round (section "Phase 2"); phase 3
follows (see "Queued phases").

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
