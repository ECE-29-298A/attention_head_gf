# Waived items: slow-corner slew (W1), density (W2), wire-length warning (W3) — phase 2, creator

Written by the orchestrator from the creator agent's hand-backs (the harness blocks agents from writing
report files). The agent's own plans are `plan/PLAN.txt` (round 1), `plan/PLAN_round2.txt` and
`plan/PLAN_round3.txt` (final); passages superseded by a later round are marked in the earlier files. An
independent verifier reviewed each round (`../waived_verify/REPORT.md`). Paths are relative to this
directory unless they start with `~` or `pd_flow/`.

## Result
| | Signed-off layout (HEAD before) | Final candidate r3d |
|---|---|---|
| Std-cell area | 43,295.9 µm² | **43,544.0 µm² (+248.1, +0.57 %)** |
| Max-slew violations, max / nom / min ss | 124 / 111 / 87 pins | **0 / 0 / 0** |
| Max-cap and max-fanout violations | 0 / 0 | 0 / 0 |
| Worst slew (limit 3.0 ns) | over the limit | 2.9148 ns (max_ss) |
| Worst cap (limit 0.2 pF) | 0.1750 pF | 0.1955 pF (max_ss) |
| Setup / hold worst slack | 39.532 / 0.0991 ns | 41.290 / 0.1164 ns |
| `RSZ-0065` warning | 1 per harden | gone |
| Warning classes added | | none |

- **W1 (slew): fixed.** Zero max-slew violations at all 9 corners.
- **W3 (`RSZ-0065`): fixed.** The 300 µm repair wire length that caused it is turned off.
- **W2 (density): left waived, nothing changed in the tile** (reasons below).
- The RTL is untouched. The change is `src/config.json` plus two new SDC files.

## 1. Root cause of the slew violations
- The only step that repairs slew is the post-placement repair (step 32). It works on a placement estimate
  that sees about one third of the wire capacitance that signoff extracts (OpenRCX).
- Legalization then lengthens wires by about 34 %, and no later step repairs slew.
- With zero wire load no net violates (worst 2.7306 ns), so the violations are wire load on weak drivers:
  124 / 111 / 87 pins on 23 / 20 / 15 nets at the three slow corners.

## 2. The fix
1. **P&R-only loads.** `src/w1_pnr.sdc` is LibreLane's `base.sdc` byte for byte, followed by `set_load` on
   33 nets. The P&R steps read it, so the repair step sizes those drivers for a realistic load. The values
   were fitted over trial layouts; they are not the final extracted values (ratio 0.63 to 1.31).
2. **Unchanged signoff constraints.** `src/w1_signoff.sdc` is a byte copy of `base.sdc`
   (sha256 `34c8f331…`). It has to be set: without it signoff would read the P&R file.
3. **Placement handed back to the flow.** `MANUAL_GLOBAL_PLACEMENTS` in `src/config.json` places all 1,351
   standard cells through the stock step `Odb.ManualGlobalPlacement` (step 33, right after the repair). No
   step is added, removed or substituted.
   - The placement is the previous layout's own, with the cells the repair resized or added re-legalized at
     minimum displacement, and three cells moved toward their drivers (`_1583_`, `_1336_`, `_2091_`).
   - Keeping the placement keeps the routes close to the ones the loads were fitted on. That is why no
     repair after global routing and no RC calibration are needed (round 1 needed both).
   - Generator: `scripts/tetris/freeze.py` with `placements/fz_r3d/freeze_args.json`; it reproduces the
     dictionary byte for byte.
4. **`MAX_SLEW_VIOLATION_CORNERS ["*"]`.** A slew violation at any corner now fails the harden.
5. **`DESIGN_REPAIR_MAX_WIRE_LENGTH` 300 → 0** (W3).

Area by step against the previous layout: the repair step +243.67 (36 drivers upsized, three repair buffers
no longer needed), clock tree +4.39, total +248.06 against the metric's +248.1.

## 3. How the candidate was reached
| Round | Candidate | Area | Notes |
|---|---|---|---|
| 1 | t30 | +397.4 | 30 loads, a calibrated wire-RC table and a repair step after global routing. Adds 1,001 `EST-0026` warnings. Keeps the 300 µm limit. |
| 1 | t34 | +414.9 | As t30 without the limit. 11 ps of slew margin. |
| 2 | n03 | +298.6 | Loads on 37 nets plus the placement handoff. No repair after global routing, so no new warning class. No limit. Cap margin 1.0 fF. |
| 3 | r3a | +252.5 | n03 without four loads the verifier showed were not needed. Fails on one of them (`_0009_`, 3.083 ns). |
| 3 | r3c | +267.8 | r3a with that one load kept. Passes. |
| 3 | **r3d** | **+248.1** | r3a with the flop that `_0009_` drives moved 69 µm toward its driver. Passes. |

- 56 full hardens and 13 step-32 probes in all (`plan/experiments.csv`); each trial's hypothesis was written
  before it ran (`trials/<t>/HYPOTHESIS.txt`).
- Controls: the estimate-only and SDC-split-only variants give the previous layout exactly (0 of 313 metrics
  differ). Removing only the 300 µm limit from the previous config violates max cap (0.2043 pF).
- Other routes measured and dropped: a fixed (`FIRM`) placement handoff cannot be combined with the repair after
  global routing (its placement check fails); pruning loads by a what-if alone fails because routes move wire cap by
  10 to 20 % between trials.

## 4. Margins and what they rest on
- **Slew:** worst 2.9148 ns (85 ps under the limit); 34 pins above 2.85 ns, none above 2.95 ns.
- **Cap:** `fanout24/Z` (net24, 16 loads) at 0.1955 of 0.2 pF at max_ss, 4.5 fF of margin. Across the
  layouts measured its load ranged from 0.1907 to 0.2043 pF.
- Both margins are smaller than the variation between routes. The acceptance basis is therefore an
  identical build: the trial, a rehearsal from the exact patch on arm64 and one on CI's amd64 image agree in
  netlist, powered netlist, DEF, ODB, timestamp-free GDS and the three SPEFs, and in all 312 metrics.
- A rebuild that came out different and over a limit fails the harden (setup, hold, slew and cap checkers
  all cover every corner).
- The loads and the placement belong to this netlist. After any change that reaches synthesis or the
  repair step, both must be regenerated.

## 5. W2, density markers: nothing changed
- Only the Metal4 marker is reachable: a Metal4 fill reaches 33.35 % and passes TT's precheck 12/12 (the
  verifier built it).
- Metal2 and Metal3 cannot reach 30 % with legal fill (upper bounds 25.7 % and 29.6 %); Metal5 is forbidden
  for TT projects.
- It should still not be added: TT owns density at chip level and fills there, and fill added after
  extraction would add coupling the slew margin has not been measured against.

## 6. What the creator could not determine
- The first real TT CI build of the commit (it needs a push), and CI's image digest and thread count.
  amd64 identity is shown under emulation, on CI's image.
- How much the routes vary between re-rolls of one placement (only the spread across placements was
  measured).
- Whether more loads could be traded for placement moves. The verifier's estimate is at most 30.7 µm², at
  predicted margins smaller than this round's prediction errors.

## 7. Implementation and physical gate (orchestrator)
- **Commit 7026faf** applies the approved patch (`plan/proposed_r3/final_r3d/final_r3d.patch`) with plain
  `git apply`. It changes `src/config.json`, adds `src/w1_pnr.sdc` and `src/w1_signoff.sdc`, and carries the
  two agents' workspaces.
- **Orchestrator's acceptance** (`pd_flow/postsignoff/integration/signoff_7026faf/SUMMARY`), on clean builds
  of the commit:
  - harden rc 0 on arm64 and on CI's amd64 image; the two agree in netlist, powered netlist, DEF, ODB,
    timestamp-free GDS and all 312 metrics;
  - both equal the rehearsal `wv_r3p_r3d_arm` in all 8 layout views (16 of 16 comparisons);
  - TT precheck 12/12; signoff gate 12/12 with zero slew and fanout bands;
  - chip equivalence passes and its negative control fails; gate-level test 3 pass, 1 skip;
  - regression suites 6 of 6 (`signoff_7026faf/regress/SUMMARY`).
- **Verifier's physical gate: PASS on both builds** (`../waived_verify/stage5/review.txt`).
- **Check 15 stays open:** the first real TT CI build must exit 0 and give the timestamp-free GDS hash
  `2b6f65fe…`. If the hash is anything else, that GDS is not signed off: the verifier's checks 3 to 14 are
  run on CI's run directory, including the step-32 DEF pin in check 10, with A7 and A9 as well if the
  netlist or powered netlist differs; it is accepted only if all pass, and the commit is reverted if CI's
  run directory is not available in full. The fallback in `plan/PLAN_round3.txt` is incomplete; the binding
  text is the verifier's `../waived_verify/stage4/review.txt`, required change 2 (restated in its stage-5
  review and in the marker above check 15 of the plan).
- **Review page (check 16):** `pd_flow/review_artifacts/slew_fix_r3d.html`.

## Files
- `plan/`: the three plans, `r2_tables.txt`, `r3_tables.txt`, `experiments.csv`,
  `proposed_r3/final_r3d/` (the patch that landed, sha256 `c0be4eff…`, and `MANIFEST.txt` with every pin),
  `proposed_r2/` (n03, the fallback, and the 300 µm alternative).
- `placements/fz_*/`: generator outputs and arguments. `scripts/`: generator, check runners, copies of the
  verifier's tools (`vtools_r3/`).
- `trials/<t>/`: hypothesis, edits, config diff, result summary. The raw harden logs stay on disk and are
  not tracked.
- `analysis/`: per-net signoff tables per trial, check outputs for the rehearsals (`r3_checks/`), review
  page inputs.
- Run directories outside the repo that the evidence refers to: `~/ttharden/wv_*` (trials and rehearsals),
  `~/ttharden/orch_head_17808ff` (reference; also a generator input, with `~/ttharden/wv_p_r3a`).
