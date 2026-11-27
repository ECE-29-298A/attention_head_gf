# Phase 3 audits: what each finding led to (orchestrator, 2026-11-27)

Two independent audits of the repository at commit 25c9e22f, both by Fable 5.2 agents at default effort:
- **Audit A**, design and submission readiness: `AUDIT_A_design_submission.md`.
- **Audit B**, the `pd_flow/` evidence, the behaviour chain and the gates: `AUDIT_B_evidence_gates.md`.

Both reports are unreviewed model output, saved as handed back. This file records what the orchestrator checked
itself and what was done. **Neither audit found a blocker.** Audit B reproduced every hash and metric quoted for
the shipped layout from the two clean builds of 7026faf, and none of the fail-open paths it found in the scripts
was taken when that layout was accepted.

"Clean branch" below is the local branch `submission` (see `../submission/REPORT.md`).

## Audit A

| Finding | Result |
|---|---|
| F1 The design has never run in GitHub CI (the last pushed commit, 4d749b01, failed `gl_test`) | **Open; needs a push, which is the owner's decision.** After it: `gds` (4 jobs), `docs` and `test` must be green, and the artifact's timestamp-free GDS hash must be `2b6f65fe…` (`REPORT.md` section 10, open condition). |
| F2 CI follows moving references (`tt-gds-action@ttgf26c`, tools `main`) | Not changed: pinning them is the owner's choice. Re-check both with `git ls-remote` just before pushing; the local builds used tools 21568ef7. |
| F3 The `pdk/gf180mcu-pdk` submodule (4.8 GB) is cloned by every CI job and read by none | Removed on the clean branch, with `.gitmodules`. |
| F4 `test.yaml` runs `test/spi_byte`, which tests `src/Memaccess/` (not in the design) | Step, test and sources removed on the clean branch. |
| F5 `src/custom_mult.sv`, `src/gate_adder.v`, `src/Memaccess/*` are not in `info.yaml` | Removed on the clean branch. |
| F6 Ten older pages in `docs/` contradict the RTL | Removed on the clean branch. `docs/info.md` stays: Tiny Tapeout's docs action fails without it. |
| F7 `physical-design` is ahead of and 1 commit behind `origin/physical-design` | Owner: push the clean branch under its own name, or merge first. Nothing was pushed. |
| F8 The precheck PDK (e8daeda) differs from the harden PDK (54435919) | No action: the in-flow DRC deck is a byte copy of the precheck's (47 of 47 files), as recorded. |
| F9, F10 Test coverage and lint notes | No action; the RTL is not touched. |
| F11 "Jinyuan Zhao" bylines in three files, an assistant credit line in the Python model | Left as they are: authorship lines are the owner's to change. |
| F12 `README.md` is the unedited template; `test/README.md`, `.devcontainer/` | Removed on the clean branch (it has no README; the owner may add one). |
| F13 `numpy` unpinned, `language: "Verilog"` with one `.sv` file, empty `discord` | Left for the owner. |

The orchestrator re-derived the keep and remove lists itself (85 files kept, identical to the audit's list) and
wrote its own edits; the audit's recipe was read, not run.

## Audit B

| Finding | Result |
|---|---|
| B1 "Composed RTL equals golden" was an argument in prose | **Closed.** `compose/run_compose.sh` proves the whole core (all six module files) against the golden core in one run: `seq_eq_8/4/2` and `fv_top_8` proven, 15 of 15; seven mutants not proven (`compose/head/`). The same on the clean branch's sources (`compose/submission/`). `FINAL_EQUIVALENCE.md` section 3 cites it. |
| B2 The chip equivalence does not check which net clocks a flop | **Closed.** New check `../integration/clk_cone_check.py` (19 controls): all 314 flops are plain `dffq` clocked from `clk` through 3 levels of buffers. It is a step of the acceptance script. `FINAL_EQUIVALENCE.md` section 4 states the assumption. |
| G1 `signoff_gate.py` passes an unfinished run and does not read 20 checker metrics | The gate script is pinned by the verifier and was left as it is. New check beside it: `../integration/run_complete_check.py` (12 controls), a step of the acceptance script on both builds. **The gate alone still has this gap.** |
| G3 `tt_precheck.sh` can leave stale results in a reused output directory | The script is pinned and was left. The acceptance script now always gives it a fresh directory. **The script alone still has this gap.** |
| G4 `final_signoff.sh`: seven fail-open paths | **Closed** in the version of commit 8429e61c (commit message lists each). The placement hand-off is covered by the now mandatory identity with a reference run; with `EXPECT=none` the verdict line says it was not checked. |
| G6 `regress.sh` tests the tree it sits in, passes on an empty summary | The acceptance script runs it on an export of the commit and requires exactly 6 of 6. `REPORT.md` wording corrected. The script itself is unchanged. |
| G7 The equivalence's flop check has no expected count | The acceptance script passes the count to the clock check, which counts sequential cells independently. `run_chip_equiv.sh` is pinned and in `final_assembly/`; unchanged. |
| G5 `mirror_sync.sh` does not check `tt/` for local changes | The acceptance script checks that `tt/` is clean and that each mirror still is the commit after its harden. `mirror_sync.sh` unchanged. |
| G2 Gate value handling (infinite slack, negative counts, extra corners, precheck test names) | Not changed (pinned script). None applies to a real LibreLane run of this flow; listed for the next edit of the gate. |
| G8 Two notes on the verifier's `pins_check.sh` | Passed to the verifier (stage 6). |
| X1 No flow step ties the final GDS to the DEF (XOR is off in the TT template) | See `xor/` here: the XOR of the Magic and KLayout streams of the shipped layout. |
| R1, R2, R4, R5, R7 Stale or imprecise text in `PROGRESS.md`, `FINAL_EQUIVALENCE.md`, `AGENT_CONTEXT.md`, `REPORT.md` | **Corrected.** The pin check at the current commit is stored in `pins_head/` (71 of 71 on both builds). |
| R6 A status time earlier than its commit | The status line is rewritten with this phase. |
| R3 Three cited paths are untracked (`TEST_PLAN.md`, `clusters/datapath/signoff/tt_precheck{,_negctl}/`, `modules/max_reg/layout_review/round2/`) | Left untracked: they were in the owner's working tree before this work began. `AGENT_CONTEXT.md` now says so. |
| R8 The arm64 image is recorded by a digest that the local image does not show | The acceptance script now records each image's id in its SUMMARY. |
| P1 The acceptance cannot be re-run from the repository alone; 317 scripts hard-code the home directory | **Not fixed.** The acceptance script now checks that the two helper scripts outside the repository equal their tracked copies. The list of what a re-run needs is in the audit report under "Reproducibility". |
| H1 Personal data in tracked evidence under `pd_flow/` (home paths, three private page links, quoted owner messages) | **Owner's decision; it matters when a branch that contains `pd_flow/` in its tree or history is published.** The clean branch's tree has none (scanned), but its history does. |
| H2 Four tracked files match ignore rules, one `.orig`, one archive with GDS | Left; they are evidence of earlier phases. |

## What the orchestrator verified itself
- The composition proof: rebuilt the DUT from `src/`, compared the lemma file with the tracked ones line by line
  (two relations replaced, two lemmas added, all assertions), ran it and its mutants.
- The clock claim: wrote its own check from the PDK's pin directions, not the audit's script (which treats the
  mux select pin as an output).
- The gate findings G1, G3 and G4 by reading the scripts; the new checks have their own controls
  (`../integration/controls_v3/`).
- The record findings by reading each cited passage.
