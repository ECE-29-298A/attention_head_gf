<!-- Audit B (agent a886926fcd9d00759, Fable 5.2, default effort), handed back 2026-11-27. Saved verbatim by the
orchestrator from the agent's hand-back (the harness blocks agents from writing report files). Unreviewed model
output: the orchestrator's triage is in TRIAGE.md. REPO = the repository root; AUD = ~/ttharden/aud_b_1 (the
auditor's scratch directory on the build machine, not tracked). -->

## Audit B: `pd_flow/` and the claims about the final layout (HEAD 25c9e22f, layout from 7026faf)

Paths: `REPO` = /Users/samuelzhang/Desktop/2B ECE/attention_head_gf, `AUD` = /Users/samuelzhang/ttharden/aud_b_1 (my scratch; I wrote nowhere else and changed nothing in the repository).

### Summary
1. **Acceptance of the shipped layout is sound: no blocker.** Every hash and metric quoted for the 7026faf layout reproduces from the two clean builds, and the acceptance run took none of the fail-open paths listed below. The one condition left is the first real TT CI build, which the record states as open.
2. **The behaviour chain is complete for the files in `src/` at HEAD, with two gaps in the evidence, not in the design.** The step that composes the three changed modules had no machine result; I proved it directly. The chip equivalence does not check clock connectivity; I checked that structurally for the shipped netlist.
3. **The record's numbers are accurate; parts of its text are stale.** `FINAL_EQUIVALENCE.md` and the head of `PROGRESS.md` still describe the previous layout, three cited or needed paths are untracked, and the acceptance cannot be re-run without this machine's `~/ttharden` and `~/ttsetup`.

### Findings (ordered by priority; the fail-open items already listed in `stage5/followup.txt` are left out)

| ID | Severity | Location | What is wrong | Evidence | Action |
|---|---|---|---|---|---|
| B1 | should-fix | `REPO/pd_flow/FINAL_EQUIVALENCE.md:64-79,107-111`; `REPO/pd_flow/modules/attention_controller/verif/run_all.sh:7-9` | "Composed RTL top equals golden top" is a prose substitution argument. No tracked result covers the three changed modules together: the controller contract proves a11 with the golden submodules around it. | `run_all.sh --rtl AUD/compose/core_shipped.sv --lemmas AUD/compose/core_lemmas.sv` (shipped controller, mac_unit and divider in one file; the tracked a11 lemmas with the divider relations taken from the tracked c06 lemmas: 2 lines changed, 2 lemmas added, assertions only). Result: `seq_eq_8/4/2` proven by k-induction, `fv_top_8` proven, 15/15. Four mutants (divider x2, mac_unit, controller) are not proven. `AUD/out/compose.console.log`, `AUD/out/compose_mut_*.console.log` | Add this run to the assembly evidence (7 s) and cite it in section 3. |
| B2 | should-fix | `REPO/pd_flow/final_assembly/eqy_chip/run_chip_equiv.sh:9-15,45-62`; `REPO/pd_flow/FINAL_EQUIVALENCE.md:86-91` | The chip equivalence compares next-state and output functions only. Which net clocks a flop is not checked, and the text calls the result unbounded and fail-closed without saying so. | A netlist with one flop's CLK moved to a data net passes: `A1_clk_data rc=0 eqy_rc=0`. Controls behave: clock tied low, extra flop, flop replaced by a constant and 12 random netlist mutants all FAIL; a negedge flop stops with an error. `AUD/out/adv/SUMMARY`. The shipped netlist meets the assumption: `AUD/scripts/clk_trace.py` shows all 314 flops clocked from port `clk` through clock buffers with 0 inversions, and OpenSTA reports no unclocked register. | Add a clock-cone check to the script and state the assumption. |
| G1 | should-fix | `REPO/pd_flow/scripts/signoff_gate.py:37-44,183-188` | The gate passes a run whose flow did not complete. The "Flow complete." line is informational, and the gate reads none of: power-grid violations, critical disconnected pins, lint, synthesis-check and unmapped-cell counts, `flow__errors__count`. | Synthetic runs with no "Flow complete." line and those metrics non-zero: `SIGNOFF GATE: PASS (12/12)` (`AUD/out/gate_S1_*.txt`, `gate_S2_*.txt`). Not taken at 7026faf: `flow.log:285` "Flow complete.", `error.log` empty, harden rc 0, all those metrics 0. | Fail when the line is missing or `flow__errors__count` > 0; add the unread metrics to the zero list. |
| G3 | should-fix | `REPO/pd_flow/scripts/tt_precheck.sh:78-84` (with 40-42) | If `precheck.py` dies before it writes its reports and the output directory is reused, the old `results.xml` and `results.md` stay and a fresh `gds.sha256` is written beside them. The gate's binding check then passes on stale results. | By inspection, not executed (the script writes under `~/ttharden/precheck`): line 80 hides copy errors, line 81 always writes the hash, the output directory is never cleared. Not taken at 7026faf: the console log shows rc 0 and `precheck.log` names this run's GDS. | Clear the output directory first; write `gds.sha256` only when rc is 0 and the reports were copied. |
| G4 | should-fix | `REPO/pd_flow/postsignoff/integration/final_signoff.sh:17-19,29,32,38,43,45,66` | Beyond the known list: (a) the built commit is noted for arm64 only and never compared with the target; (b) a stale `amd64.rc` in a reused evidence directory ends the wait on line 43 at once; (c) `SKIP_DONE` reuses builds and precheck results without a commit check; (d) the negative control accepts any non-zero status, so a crash counts as a correct FAIL; (e) the amd64 build is gated without the precheck; (f) line 66 runs `~/ttharden/orch_tools/expect_compare.sh`, not the tracked copy; (g) regression and the placement hand-off check are not part of it. | By inspection; `diff -q` shows the tracked and external copies of both scripts differ today. None was taken at 7026faf: both mirrors hold commit 7026faf8 with inputs byte-equal to it, both hardens rc 0, the control gave `eqy_rc=2`, the amd64 GDS has the same geometry as the prechecked arm64 one, and my run of the hand-off check passes on both builds. | Compare both mirrors' commit ids with the target; delete `amd64.rc` at start; require `eqy_rc=2` for the control; call tracked scripts only. |
| R1 | should-fix | `REPO/pd_flow/PROGRESS.md:3-4,264-265` | The head of the state file is stale: "Current module: 2 max_reg"; "Open: D15 zero slew (deferred by user)" directly above line 5, which says D15 is met; "Completed modules" lists only ripple_add. | Read. | Rewrite lines 3-4 and the list. |
| R2 | should-fix | `REPO/pd_flow/FINAL_EQUIVALENCE.md:1,62,83-103,125-130` | Not updated for the shipped layout. Section 4 cites the previous run and its evidence (1,579 filler instances; the shipped netlist has 1,549). Line 62 describes `src/accum.v`, which no longer exists. Lines 125-130 call the random-init gate-level failure "golden behaviour", which `REPORT.md:126-128` withdrew. The shipped layout's result is only in `postsignoff/integration/signoff_7026faf/eqy_chip*`. | `grep -c` of the filler pattern on both netlists; read. | Point section 4 at the 7026faf evidence; drop the `accum.v` sentence; correct lines 125-130. |
| R3 | should-fix | `REPO/pd_flow/AGENT_CONTEXT.md:238-240` | The precheck validation it cites (`clusters/datapath/signoff/tt_precheck{,_negctl}/`) is untracked. So are `pd_flow/TEST_PLAN.md` and `modules/max_reg/layout_review/round2/`. | `git status --porcelain`: three `??` entries. | Commit them or remove the citation. |
| P1 | should-fix | `REPO/pd_flow/scripts/tt_precheck.sh:24-27`; `.../eqy_chip/run_chip_equiv.sh:23`; `.../waived_verify/stage5/gate/pins_check.sh:32`; `final_signoff.sh:14,29-30,41,66` | The acceptance cannot be re-run from the repository alone (list under "Reproducibility"). 317 of 713 tracked scripts under `pd_flow/` hard-code `/Users/samuelzhang`. | `git grep -l` count. | Take roots from the environment; track `cip_harden.sh`, the CI shim and the current `expect_compare.sh`. |
| G2 | note | `REPO/pd_flow/scripts/signoff_gate.py:35-36,48-49,75,89,128-140,173-180` | Value handling. Infinite slack and negative counts pass. Corners beyond the nine hard-coded ones are not gated. A missing `flow.log` or `resolved.json` is silent. The precheck check counts 12 test cases without checking their names, and searches `results.md` only for the cross-mark character. | Synthetic cases S3, S5, S6, S7, S8, S9, S10 all PASS (`AUD/out/gate_S*.txt`). The missing-corner case S4 fails, as it should. | Tighten when the gate is next edited. |
| G5 | note | `REPO/pd_flow/scripts/mirror_sync.sh:80,109,116-117` | The dirty check covers `src` and `info.yaml` only. `tt/` is copied from the working checkout with no dirty check. An existing `runs/` survives under a fresh `MIRROR_SYNC.txt`. | Read. Both 7026faf mirrors: 104 input files byte-equal to the commit, `tt/` clean at 21568ef7. | Check `tt/` for local changes; remove `runs/`. |
| G6 | note | `REPO/pd_flow/scripts/regress.sh:6,24-25,29`; `REPO/pd_flow/REPORT.md:299-305` | The regression tests the tree the script sits in, records no commit or input hash, and passes on an empty SUMMARY. REPORT lists "6 of 6" under the clean-build SUMMARY, where it does not appear. | The stored logs name the repository working tree and no mirror. | Run it in the mirror and record hashes. |
| G7 | note | `REPO/pd_flow/final_assembly/eqy_chip/run_chip_equiv.sh:23-24,84-88` | The flop check is vacuous if its grep finds no flops (no expected count). Work directory in `/tmp`; PDK path hard-coded. | Read. Shipped: 314 found, 314 matched. | Assert the count. |
| G8 | note | `REPO/pd_flow/postsignoff/waived_verify/stage5/gate/pins_check.sh:32,44-46,125` | `tt` in the pathspec on line 125 checks nothing (untracked directory). Check 0 hashes three flow files of the mirror, not its RTL. | Read. | Hash the mirror's RTL too. |
| X1 | note | `REPO/src/config.json` (`RUN_KLAYOUT_XOR` 0); `REPO/pd_flow/postsignoff/klayout_drc/xor/result.txt` | No flow step ties the final GDS to the netlist. LVS extracts from the DEF, and the Magic/KLayout XOR is off (TT template; the owner's choice per `klayout_drc/REPORT.md:71`). The only tracked XOR result is from run `kdrc_ci2`, committed at 02:10, before the shipped layout existed. | Step 66 log: "Reading DEF data". I ran LibreLane's `xor.drc` on the shipped arm64 build: 22 layers, total 0 differences (`AUD/out/xor_7026faf_arm64.txt`). | Store an XOR result for the shipped layout. |
| R4 | note | `REPO/pd_flow/AGENT_CONTEXT.md:101-103` against `:283-286` | Line 102 calls `MANUAL_GLOBAL_PLACEMENTS` "only a hint". The shipped flow depends on it placing 1,351 cells exactly. | Hand-off check on both builds: PASS, detailed placement moved 0 cells. | Qualify line 102. |
| R5 | note | `REPO/pd_flow/PROGRESS.md:76-84`; `REPO/pd_flow/REPORT.md:109-110` | D9 allows sampled simulation as non-gating smoke only, yet the controller contract counts `e2e_8/4/2` (sampled) among its 15 gating items. REPORT discloses ripple_add's exhaustive items but not max_reg's `sim_onestep`. The proofs gate as well, so acceptance is unaffected. | Item classes in the six assembly `results.json`. | Reword. |
| R6 | note | `REPO/pd_flow/POSTSIGNOFF_PLAN.md:3` | The status stamp "2026-11-27 10:10 EST" is earlier than the commit that contains it (10:32:50 -0500). | `git log -1 --format=%ad`. | Correct the stamp. |
| R7 | note | `REPO/pd_flow/REPORT.md:295-296`; `.../stage5/gate/pins_s5_c7026faf_{arm64,amd64}.txt` | "67 of 67" is supported by `stage5/pins/`, but the two newer tracked outputs end "PINS: FAIL" (70 pass, 1 fail: the gate script pinned at HEAD's version, checked at 7026faf). The pass at HEAD is not recorded. | My run of `pins_check.sh` at HEAD: PINS: PASS (71) on both builds (`AUD/out/pins_s5_HEAD_*.txt`). | Store the HEAD output. |
| R8 | note | `REPO/pd_flow/postsignoff/ci_parity/REPORT.md:64` | The arm64 image is recorded as `sha256:f851ed1a`. The local image shows repo digest `f91b21d7...` and id `01209405...`; the id is what `harden.image` records. It may be the platform manifest digest; I could not confirm it without a registry query. | `docker image inspect`. | Record the image id. |
| H1 | note | 3,492 tracked files under `REPO/pd_flow` | Personal data in tracked evidence: `/Users/samuelzhang` (34,101 occurrences), 793 session temp paths, the repository URL with its organization name, author names in `info.yaml` copies, three private artifact URLs (`REPORT.md:343`, `PROGRESS.md:4-5,163`), quoted owner messages. A pattern scan found no secret and no e-mail address. | `git grep -c`. | Matters only if this branch is published: `pd_flow/` up to 4d749b01 is already on `origin/physical-design`; 17 commits are unpushed. |
| H2 | note | `REPO/pd_flow/baseline/harden/tt_tool_harden.log`; three files under `REPO/pd_flow/chip_partition/pilot/p1_refeed/`; `REPO/pd_flow/chip_flow_area/min_drive/drc/evidence.tar.gz` | Four tracked files match ignore rules; one `.orig` file is tracked; one tracked archive holds 157 entries including GDS. The assembly contract run directories (`final_assembly/contracts/*/formal/`) are ignored, so only `results.json` backs those proofs. | `git ls-files -ci --exclude-standard`; `git status --ignored`. | Decide per file. |

### Behaviour chain, link by link
- **Golden to each changed module:** tracked and current. The assembly `results.json` carry the hashes of the files in `src/` at HEAD; my re-runs from a HEAD copy give controller 15/15, mac_unit 24/24, divider 23/23. The chip uses divider configuration 00 and OUTPUTS 8, both among the proven configurations.
- **Unchanged files:** `project.v`, `ripple_add.v`, `max_reg.v`, `exp_lut.v` are byte-identical to golden commit 03de4ac.
- **Composition:** argued, not machine-proven in the record (B1); my direct proof closes it.
- **RTL to shipped netlist:** tracked for the shipped netlist (`signoff_7026faf/eqy_chip/inputs.sha256` names netlist `faee9843...` and the HEAD RTL hashes). The main document cites the previous run (R2). Unstated assumption: clocks (B2).
- **Netlist to layout:** LVS 0, extracted from the DEF; GDS against DEF only through my XOR (X1).
- **Stated assumptions, unchanged:** T1, H1, MISO compared only when the divider result is fresh, and the power-up protocol.

### Checks disabled, loosened or waived
- **Off or loosened against LibreLane 3.0.14 defaults:**
  - `RUN_KLAYOUT_XOR` 0 (TT template).
  - `PNR_EXCLUDED_CELL_FILE` re-allows `mux2_1`, which the PDK's DRC exclusion list names (113 instances shipped; decision F2).
  - Repair margins `DESIGN_REPAIR_MAX_SLEW_PCT` 20 to 0 and `DESIGN_REPAIR_MAX_CAP_PCT` 20 to 10; `DESIGN_REPAIR_MAX_WIRE_LENGTH` 300 to 0.
  - Port buffering off; `GRT_ALLOW_CONGESTION` 1 (TT template).
- **Defaults that skip a check:**
  - `WIRE_LENGTH_THRESHOLD` null (longest wire 605 µm, unchecked).
  - `ERROR_ON_LINTER_WARNINGS` false (2 unused-signal warnings: `divider.v:52`, `ripple_add.v:12`).
  - `RUN_EQY` false; `MAGIC_EXT_USE_GDS` false; `VSRC_LOC_FILES` unset.
  - KLayout density deck excluded, as in TT's precheck.
  - 6 of 80 flow steps gated out (post-route repair x2, heuristic diodes, XOR x2, EQY).
- **Tightened:** `MAX_FANOUT_CONSTRAINT` 20 to 16; `RUN_KLAYOUT_DRC` 1 with the TT deck pinned by hash; slew, cap and setup checked at all corners. No flow step checks fanout, as the record says.
- **Waivers and open items:**
  - Slew (D15): closed, 0 at 9 corners.
  - Density markers: waived, stated.
  - 9 disconnected pins (0 critical), 11 unannotated nets, 2 lint warnings: present, benign.
  - KLayout 0.30.7 against TT's 0.30.4: stated only in `tt_precheck.sh:19-20`.
  - First real TT CI build: open, stated consistently.
  - Open/closed mismatches: `PROGRESS.md:4` (R1) is the only item described as open that is closed. I found nothing described as closed that is open.

### Claims reproduced
- **Commit to inputs:** HEAD and 7026faf have identical trees for `src`, `info.yaml`, `test`, `.github`; all 345 changed files are under `pd_flow/`.
- **Inputs to builds:**
  - Both mirrors record commit 7026faf8 with clean inputs, harden rc 0, the recorded images, "Flow complete." and an empty `error.log`.
  - `resolved.json` differs between architectures in 1 of 411 keys (a nix store path) and not at all from the rehearsal.
- **Views:**
  - Timestamp-free GDS `2b6f65fe...` on the five builds the record names.
  - Netlist `faee98438c14315d`, powered netlist `39e40bccf5b20b9f`, DEF `ca68f66f6c46ab66`, ODB `a04a0edb51591ed0`.
  - `metrics.json` byte-identical across architectures (312 keys).
  - Raw arm64 GDS `c12a48b6...` equals the precheck's `gds.sha256`.
  - Previous layout `8bfc0042...`.
- **Metrics:** every REPORT section 10 number: area 43,544.0 (+248.1, -7.00 %), 0 slew/cap/fanout at 9 corners, setup 41.290, hold 0.1164, the per-corner and area tables, DRC/LVS/antenna/KLayout DRC 0.
- **Independent OpenSTA at max_ss** (shipped netlist, SPEF, `w1_signoff.sdc`): 0 violators; worst slew 2.91 of 3.00 ns; 34 pins above 2.85 ns, none above 2.95; worst cap on `fanout24/Z` between 0.19 and 0.20 pF; max fanout 16.
- **Gate on the real builds:**
  - arm64 12/12, output identical to the stored one.
  - amd64 11/11.
  - amd64 with the arm64 precheck fails the binding check.
  - The previous layout fails the slew band (124/111/87).
- **Constraints and placement:**
  - `w1_signoff.sdc` equals `base.sdc` inside the pinned image; `w1_pnr.sdc` is that plus 33 net loads.
  - The 7b53fea tree plus the reviewed patch equals HEAD `src/`.
  - Placement hand-off PASS on both builds with dictionary hash `769e6b8a...`.
- **DRC deck:** 47 files match `deck.sha256` and the installed TT PDK deck; precheck evidence 12/12 with 0 items in every DRC report.
- **Formal:**
  - Six contract manifests verify.
  - Chip equivalence PASS on both builds (314 flops, 0 unmatched) and FAIL with `NEGCTL=1`.
  - The two-copy power-up proofs re-run with a SUMMARY identical to the tracked one.

### Reproducibility: what a reader with only the repository cannot reproduce
- **The final acceptance depends on all of these:**
  - `~/ttharden/orch_7026faf_{arm64,amd64}` and the rehearsal `wv_r3p_r3d_arm`. No run directory, GDS or netlist of the shipped layout is tracked.
  - `~/ttharden/orch_tools/` (`cip_harden.sh`, the CI shim, `venv_ci`, `expect_compare.sh`).
  - `~/ttharden/md_pdk_tt` and `~/ttsetup` (PDKs, `env.sh`, precheck venv).
  - The two local Docker images; the amd64 one is a local tag.
  - The untracked `tt/` checkout at 21568ef7.
  - Host yosys, eqy, sby, iverilog and cocotb.
- **Reproducible from the repository plus public tools:** the contract proofs, the composed proof, and the chip equivalence given a run directory and the PDK.

### Coverage
- **Read in full:** the seven main documents; every gate script named in the brief; `tt_precheck_drc.rb`, `verify_deck.sh`, `cip_harden.sh`; the 7026faf evidence directory; the stage 5 review and follow-up; the six contract result tables; the controller and divider miters and lemma files.
- **Sampled:** module directories (manifests, snapshots, `opt/best`, phase gates); stage 5 sub-evidence (pins, hand-off, cap); run step logs (lint, DRC, STA at max_ss, disconnected pins, extraction); hygiene by repository-wide pattern scans.
- **Not looked at:** most of `chip_tetris/`, `chip_partition*/`, `clusters/`, `review_artifacts/`; stages 1 to 4 of `waived_verify` beyond citations; module layout plans; `pd_flow/postsignoff/audit/` (as instructed).
- **Did not get to, or could not do:**
  - `tt_precheck.sh` was not run (it writes outside my area), so precheck evidence was read, not regenerated, and G3 is by inspection.
  - No harden was run (0 of 2); identity rests on the existing builds, which I hashed.
  - Regression suites and gate-level module contracts were not re-run.
  - The online deck check and the registry digest (R8) need the network.
  - STA and XOR were re-run on arm64 only; the amd64 views are byte-identical.
- **Could not determine:**
  - What real TT CI will produce.
  - Whether a mirror was edited and restored between sync and harden; only the identical builds argue against it.
- **Budget:** three short read-only container runs (image file hashes, OpenSTA, XOR). Another agent's container was running during the last one.
