# Waived items (slew, density, wire-length warning) — phase 2, independent verifier

Written by the orchestrator from the verifier agent's hand-backs (the harness blocks agents from writing
report files). The verifier's own texts are `stage1/analysis.txt` and `stage1/acceptance.txt` (written
before it saw any plan), `stage2/review.txt`, `stage3/review.txt`, `stage4/review.txt` and
`stage5/review.txt` (physical gate). It used only its
own tools (`stage*/tools/`) and wrote only here and in `~/ttharden/wvv_*`. The creator's side is
`../waived/REPORT.md`.

## Verdict
**The final candidate r3d (+248.1 µm², zero slew, cap and fanout violations at all 9 corners, no
`RSZ-0065`, no warning class added) is approved with changes; the planning gate was closed on it.** The changes
concern the gate, the commit and what the owner is told. None touches the patch.

**Physical gate on the implementation (commit 7026faf): PASS on both builds** (stage 5, below).

## What the verifier did, by stage
| Stage | Subject | Verdict |
|---|---|---|
| 1 | Its own analysis and acceptance checklist, before any plan | Cause: the repair step sees about a third of signoff's wire cap. Density: only Metal4 is reachable; keep waived. |
| 2 | Round 1 (t30, +397.4) | Slew fix: approve with changes. Density unchanged: approve. Keeping the 300 µm limit: **rejected** (the owner asked to attempt every waived item). Found that the fix adds a warning class (`EST-0026` ×1001). |
| 3 | Round 2 (n03, +298.6) | Approve with changes. Placement handoff acceptable only under its own checks. Cap margin 1.0 fF. **Stopping not yet justified**: four loads buy upsizes worth 46.1 µm² that the nets do not need. |
| 4 | Round 3 (r3d, +248.1) | **Close the planning gate.** Full checklist passes on both rehearsals. No further experiment named. |
| 5 | Physical gate: clean builds of commit 7026faf on arm64 and on CI's amd64 image | **PASS on both.** Every check passes; every output equals the rehearsal's apart from the raw GDS hash (timestamps) and, on amd64, thread numbers in the names of one step's environment dumps. |

## Checks it wrote and ran (the acceptance checklist)
| Check | What it establishes |
|---|---|
| A1 `check_drv_reports.py` | Every signoff corner read the default SDC content under the reference environment, the shipped netlist and SPEF; report tables, counts and metrics agree; slew, cap, fanout 0. |
| A2 `check_independent_sta.py`, `cap_margin.py` | Its own OpenSTA run on the SPEFs: 0 violations at 9 corners, worst slew, pins near the limit, worst cap ratio per corner. The reference layout fails this control with 124 / 111 / 87. |
| A3 `diff_signoff_config.py` (v3) | Nothing that signoff measures changed. The P&R SDC must be `base.sdc` plus positive loads only; checker corners may only tighten; the placement key is accepted only with a pinned dictionary hash, an unchanged `meta` and an identical step list. Without the pin, and with a wrong pin, it fails. |
| A13 `check_mgp_handoff.py` | The placement handoff: one dictionary everywhere, whole grid units, complete both ways against the netlist, every cell placed exactly where listed, a legal result, and detailed placement moving nothing afterwards. |
| Step parity `step_parity.py` | The same 74 steps in the same order; step configs differ only in the five expected keys; only the placement step's ran/skipped status differs. |
| A4/A5 `gate_physical.sh` | TT precheck 12/12 and the signoff gate 12/12 with zero slew and fanout bands, bound to the run's GDS. |
| A6 `netlist_diff.py` | Synthesis identical; the area difference reconciles cell by cell (+248.0576 against the metric's +248.1). |
| A7 `eqy_check.sh` | Chip equivalence of the shipped netlist to `src/` (314 flops, 0 unmatched); the negative control fails. |
| A9 `gl_test.sh` | The gate-level test gives the reference's signature (pass at 708,180 / 931,760 / 1,644,800 ns, one skip). |
| A11 `check_w3.py` | No `RSZ-0065` in any log, metric or `warning.log`; wire length 0; cap 0 at 9 corners. |
| Warning census `warning_census.py` | Exactly the accepted differences against the reference and nothing else. |
| Identity, pins `gate/pins_check.sh` | The eight layout views, all 312 metrics, the three source files, the step-32 DEF, its own tools and the files the config comments cite. |
| Generator `gate/freeze_rerun.sh` | The placement generator reproduces its four output files byte for byte from the recorded arguments. |

## Findings that changed the outcome
- **A new warning class in round 1.** The repair step after global routing prints 1,001 `EST-0026` lines
  when its route needs a third overflow iteration. The final candidate does not run that step.
- **The placement step fails open in three directions.** Measured on single-step re-runs: an unknown name
  or a fixed cell in the dictionary fails the harden, but a netlist instance missing from the dictionary, a
  position finer than the grid, and a wrong row orientation are applied silently. Its check A13 catches all
  three. It read the creator's check (`check_mgp.py`, not run on these cases) and found it weaker than A13 on
  three points: it reads the dictionary from the placement directory, not the one the run used; it checks
  legality only on the final DEF, which detailed placement and the clock tree always make legal; and it
  reports moves only after the handoff. The config comment now names the three silent cases.
- **The 300 µm limit was holding max cap at zero.** Removing only the limit violates on `fanout24/Z`
  (0.2043 pF). The final candidate holds cap 0 by its layout, with 4.5 fF of margin.
- **Four unneeded loads.** Its what-if on n03's routes found 46.1 µm² of unneeded upsizing. The creator's
  trial of that (r3a) failed on one of the four nets, which showed how far a what-if on other routes can be
  off (+0.465 ns on that net); a single flop move fixed it (r3d).
- **Why the clock tree moves 81 cells in r3d** (7 in n03): the flop move re-clustered the tree; 22 of 25
  clock cells landed on other sites and pushed neighbours aside. The reference's own clock tree moved 99.
  The layout hashes pin the outcome.

## Physical gate (stage 5)
Run on `~/ttharden/orch_7026faf_arm64` and `~/ttharden/orch_7026faf_amd64`, with its own tools only; it did
not use the orchestrator's acceptance records.

| Check | arm64 | amd64 |
|---|---|---|
| Pin check with the commit | PASS, 67 of 67 | PASS, 67 of 67 |
| TT precheck; signoff gate with zero bands, bound to the precheck | 12/12; 12/12 | 12/12; 12/12 |
| A7 chip equivalence; negative control | equivalent; fails as it must | same |
| A1 | PASS | PASS |
| A2 independent STA | 0 violations at 9 corners; worst slew 2.914827 ns; setup 41.2900, hold 0.1164 ns | identical |
| Cap margin | 0.9776 (`fanout24/Z`, 0.195515 pF) | same |
| A3 v3; without the placement flag; with a wrong pin | PASS; FAIL on the placement key only; FAIL | same |
| A13 placement handoff | PASS; detailed placement moved 0 cells | same |
| Step parity | PASS, 74 = 74 | PASS |
| Generator re-run from a `git archive` of the commit | PASS, 4 files byte-identical | n/a |
| A9 gate-level test | same signature as the reference | same |
| Warning census against the rehearsal's | no difference | no difference |
| A11, A6 | PASS; reconciled at +248.0576 µm² | same |

- **Differences from the rehearsals:** the raw GDS hashes (timestamps), and on amd64 the thread numbers in
  the names of one step's per-corner environment dumps.
- **The commit:** outside the two workspaces it changes only the 3 `src/` files, `.gitignore` (2 patterns for
  raw trial logs) and the plan log. `pd_flow/scripts/` is untouched.
- **It asked for:** the review page to be committed (done in the follow-up commit), and it noted that the
  creator's round-3 plan still carries the old, incomplete fallback for a differing CI build (now marked there).
- **Open after the gate:** condition 2 below. Pushing is the owner's decision.

## Conditions it set for acceptance
1. Its pin check must pass on the implementation build and on the commit. **Met** (stage 5).
2. **The first real TT CI build must exit 0 and give the timestamp-free GDS hash `2b6f65fe97a2d3d6…`.** If
   the hash is anything else, that GDS is not signed off (binding text: `stage4/review.txt`, required change
   2):
   - run checks 3 to 14 on CI's run directory, including the step-32 DEF pin `dd4683e6…` in check 10. Check 2
     (identity) is left out, because it fails by construction then. `stage5/gate/pins_check.sh --fallback`
     does the pins;
   - if CI's netlist or powered netlist differs from `faee9843…` / `39e40bcc…`, also run A7 (equivalence
     with its negative control) and A9 (gate-level test);
   - accept only if all pass; if CI's run directory is not available in full, revert the commit.
3. The owner is told that both margins are within route-to-route variation: cap 4.5 fF (4.6 % of net24's
   wire), slew 85 ps (about 0.50 fF on net `_0633_`). A build that is not identical may fail; it then fails
   loudly, because the slew and cap checkers cover every corner. **Done** by the orchestrator in the session
   (2026-11-27 09:53) and in `pd_flow/REPORT.md` section 10; the verifier cannot see session messages.

## What the verifier could not determine
- The real TT CI build, CI's image digest and its thread count.
- How much routes vary between re-rolls of one placement (it measured the spread across placements: net24
  0.1907 to 0.2043 pF over five).
- Whether any of the five remaining load removals (30.7 µm² in total) would pass. Their predicted margins
  (32 to 154 ps) are smaller than this round's prediction errors, so it named no further experiment.
- The IR-drop figures quoted in the config comment (measured on a round-1 trial, not on r3d).

## Files
- `stage1/`: analysis, acceptance checklist (checks A1 to A12, traps T1 to T22), first tools, its Metal4
  fill trial (`w2_fill/`).
- `stage2/`, `stage3/`, `stage4/`: review text, tools, and one directory per check with its outputs
  (`A1/` … `A13/`, `identity/`, `warnings/`, `cap/`, `area*/`, `t21/`).
- `stage4/gate/`: `pins_check.sh`, `freeze_rerun.sh` and their control outputs. Section G of
  `stage4/review.txt` lists every pin; section H lists the commands for an implementation build.
- `stage5/`: the physical gate's review and one directory per check, with one output per build;
  `followup.txt`, its review of the follow-up commit (gate defaults, acceptance scripts, these write-ups),
  with `gate_bands/`, `fail_open/` and `gate/pins_check.sh`, the pin check to use from that commit on.
