# Shared context for workflow agents

Project root: `/Users/samuelzhang/Desktop/2B ECE/attention_head_gf` (**the path contains a space:
quote every path** in shell, Yosys, SBY and EQY scripts; in `.sby`/`.eqy` `[files]` sections,
copy files in or use relative paths rather than absolute ones).
Read `pd_flow/PHASE0_AUDIT.md` first: the hierarchy, invariants, CDC/reset rules, baseline
metrics and tool notes are there.

## Rules
- Golden (original) RTL: `pd_flow/baseline/original_rtl/`. Never edit it.
- Work only inside your module directory `pd_flow/modules/<module>/<phase>/`, unless your brief
  says otherwise. Do not edit `src/`, `test/`, `info.yaml`, the reference project, the PDK or
  installed tools. Do not commit or push. The orchestrator commits.
- Never weaken a check to make it pass. Report failures, counterexamples and timeouts as they are.
- Label every result as one of: proven (unbounded), bounded-pass (depth k), failed,
  timed-out, unsupported, inconclusive. A cover witness or bounded pass is not a proof.
- Keep logs, counterexamples/witnesses and machine-readable results (JSON) in your directory.
- CPU budget: at most 8 concurrent jobs in total. Do not nest parallelism.

## Tools (native macOS)
```bash
export PATH="/Library/Frameworks/Python.framework/Versions/3.12/bin:$HOME/.local/bin:/opt/homebrew/bin:$PATH"
PY=/usr/local/bin/python3                 # has cocotb 2.0, pytest, click, numpy
$PY ~/.local/bin/sby -f x.sby             # SymbiYosys: MUST be run with this python
$PY ~/.local/bin/eqy -f x.eqy             # EQY: same
yosys (0.71), yosys-smtbmc, z3, yosys-abc, verilator 5.046, iverilog/vvp, ngspice-47
```
Working smoke references: `/Users/samuelzhang/formal_tools/smoke_test/counter.sby`
(k-induction) and `example.eqy` (SAT equivalence).

Existing regression: `pd_flow/scripts/regress.sh <logdir>` (all suites, about 30 s).
Mapped area: `pd_flow/scripts/synth_area.py [--rtl DIR] [--out JSON] [module ...]`, with module
names as in its TARGETS table.

## Physical (Docker, LibreLane 3.0.14)
```bash
source /Users/samuelzhang/ttsetup/env.sh   # PDK_ROOT, PDK=gf180mcuD, docker on PATH
IMG=ghcr.io/librelane/librelane:3.0.14
PDKV=/Users/samuelzhang/ttsetup/pdk/ciel/gf180mcu/versions/54435919abffb937387ec956209f9cf5fd2dfbee
docker run --rm -v "$PDKV:$PDKV" -v "<work>:<work>" -w "<work>" $IMG bash -lc '...'
```
The container has openroad, opensta, magic, netgen, klayout 0.30.7, yosys 0.62. Docker memory
is 7.65 GiB. Mount space-free host paths only, such as `/Users/samuelzhang/ttharden/...`, and
copy results back into `pd_flow/`. GF180 PDK (gf180mcuD): `$PDKV/gf180mcuD/libs.tech/{klayout,magic,netgen,ngspice}`,
`libs.ref/gf180mcu_fd_sc_mcu7t5v0` (7-track cells used by the chip). Hardware tetrising
method: `/Users/samuelzhang/Desktop/HW_tetrising_ai/*.md`.

## Host KLayout (works natively, preferred for layout scripting and DRC)
```bash
K=/Applications/klayout.app/Contents/MacOS/klayout    # KLayout 0.30.14; batch: $K -b -r script.py|.drc -rd var=value
DRC=$PDKV/gf180mcuD/libs.tech/klayout/tech/drc/gf180mcu.drc
$K -b -r $DRC -rd input=x.gds -rd topcell=X -rd report=x.lyrdb -rd feol=true -rd beol=true -rd offgrid=true -rd run_mode=deep
```
LVS deck: `$PDKV/gf180mcuD/libs.tech/klayout/tech/lvs/`. Reference point: the PDK's own
`gf180mcu_fd_sc_mcu7t5v0__addf_1`, checked standalone, reports 4 items (DF.13_MV, DF.14_MV).
These are probably well/tap context rules that clear once the cell sits in a placed row
(unconfirmed). Compare a custom cell standalone against this and in-row context separately.
`python3 -c 'import klayout.db'` is not installed on the host. Use `$K -b -r` for Python
scripts (the `klayout.db`/`pya` API is available inside).

## Layout scope (user decision D4, overrides the workflow's transistor-level wording)
Custom layout means **custom placement of existing GF180 7-track standard cells only**
(tetrising). Do not design transistor-level cells. Do not hand-draw routing.
Connections between cell ports are made by automatic routing (OpenROAD global and detailed
routing) with the placement fixed. Use as little manual routing guidance as possible. Routing
relief that changes placement, such as spacing or filler, is allowed. The Phase 3 deliverable
is a scripted, coordinate-level cell placement (row, site, orientation per instance) plus the
gate-level netlist it places. Phase 4 generates the placement, fixes it, routes it
automatically, then runs DRC, LVS, extraction and characterization.

## End goal (user decision D5)
Tetris module by module, then tetris the **whole chip together as one standard-cell placement**.
Design each module's placement as a reusable sub-placement (relative coordinates, a
row-aligned footprint, port side and pin order) that composes into the full 1×1 tile
(die 346.64 × 160.72 µm, core 51,967 µm²), rather than as a hard macro with halos. Benchmark
from the user's earlier work: about 80% power, 20 to 50% area, about 20% timing improvement.
Baseline: 3.05 mW tt, 46,819.2 µm² std-cell area, 90.09% utilization, ss setup WNS +41.79 ns
on 100 ns. Power is dominated by switched capacitance (wires and clock). Report it per
module with stated activity.

## Result labels (orchestrator ruling)
`pass-static` is accepted for static checks: lint, structure, interface, build, cell extraction.
It is evidence, not a proof. Simulation uses `pass-exhaustive` / `pass-sampled`.

## Area measurement (orchestrator ruling after ripple_add Phase 2)
`synth_area.py` (default ABC) does not predict the shipped area at top level. For one
candidate it reported −1,008 µm² where the shipped flow gave +1,192 µm². Top-level
acceptance uses the **shipped flow**: `pd_flow/scripts/ll_synth.sh <rtl_dir> <tag>`
(LibreLane 3.0.14 in Docker, project config, stops after Yosys.Synthesis, about 30 s; prints
`tag area cells`; baseline 41,116.096 µm², 1,434 cells). `<rtl_dir>` must hold all 7 shipped
files. Run at most 2 at once (Docker memory). Use `synth_area.py` for module-level exploration only.

## Rulings after ripple_add Phase 3 (orchestrator)
- **Violation-count noise (D2 applied):** cosmetic rewrites of the unchanged RTL move the harden
  slew/cap/fanout counts to 260–381 / 1–2 / 11–13 (two samples; widen the band as more noise
  runs come in). "No increase" means staying inside that band. Report exact counts every time.
  Superseded on 2026-11-27: slew, cap and fanout violations must all be 0 (see "Post-signoff rules").
- **Harden noise:** near-identical netlists vary by about 75 µm² std-cell area and a few ns of
  setup slack. The flow itself is deterministic (identical inputs give bit-identical runs).
  Before calling a difference "noise", diff the netlists. A pin swap is not noise.
- **Integration mechanism for fixed std-cell placement:** `MACRO_PLACEMENT_CFG`, which keeps the
  cells FIXED at exact coordinates through the flow. `MANUAL_GLOBAL_PLACEMENTS` is only a hint
  when its positions are not legal (the detailed placer then moves and mirrors cells). The shipped flow
  uses it with 1,351 legal positions, and detailed placement keeps every one (see "The slew fix belongs
  to this netlist" below). `RSZ_DONT_TOUCH_RX` breaks the resizer
  (RSZ-3006). The chip's fixed tap cells leave windows exactly 33 sites wide.
- **Unit of tetrising:** a frozen leaf block cannot absorb the surrounding logic that ABC folds
  into it (operand inversion, muxes, constants). Evaluate tetris gains at mac_unit bit-slice
  level, and compare a placement-only approach that keeps ABC's in-context mapping.

## Notes from max_reg Phase 1
- For gate-level contracts with flops, use `modules/max_reg/verif/gate/extract_cells.py`, not the
  ripple_add copy. The ripple_add copy misses unnamed UDP instances written without a space before
  `(`, which is harmless there (no flops), and that contract stays frozen as is.
- The sequential contracts accept only positive-edge flops clocked directly by `clk`. **Clock
  gating**, a key power lever (the mac ring shifts every clock), needs a reviewed contract
  extension: a gated-clock formal model plus equivalence to the ungated golden under the enable.

## Area-first ranking (user decision D6, 2026-11-26)
Rank every option by area. Setup slack is a constraint (WNS >= 0 at all corners, 100 ns clock),
not an objective; hold must be met. Measured baseline std-cell area, 46,819.2 µm²
(`metrics.json` `design__instance__area__class:*`):

| Category | µm² |
|---|---:|
| Flops (329) | 21,001.5 |
| Logic gates | 20,237.5 |
| Inverters | 763.9 |
| Clock buffers and clock inverters | 1,527.9 |
| Taps and endcaps | 1,870.3 |
| Timing-repair buffers | 1,154.7 |
| Tie cells | 158.1 |

Resizer upsizing adds about 1,150 µm² over synthesis (41,116.1).

The overhead physical design can act on is about 3,800 µm² (8%):
- clock tree (1,527.9 µm²);
- repair buffers (1,154.7 µm²);
- resizer upsizing (about 1,150 µm²).

Flops (45%) and logic (45%) are reduced only by architecture and synthesis. Always report the
std-cell area breakdown by class next to totals.

## Physical-design method (user decision D7, 2026-11-26; supersedes per-module Phase 3/4)
- Physical design is done per **cluster**, then the whole chip is assembled with all cells custom
  placed. Routing stays automatic (D4).
- **Isolated blocks** (no shared logic) are custom-placed on their own.
- **Coupled modules** are synthesized and placed together, so cross-module optimization is kept
  inside the cluster. Each cluster is placed against its neighbours' port locations.
- A frozen block must be compared with its **in-context** cone (the cells synthesis gives it in
  the full chip), never with the module synthesized alone.
- Never accept or reject one module by a single chip harden; the chip is evaluated when assembled.

## Parallel execution (user supplement S1 to MASTER_WORKFLOW, 2026-11-26)
- **Concurrency:** Agents 1, 2 and 3 start together for each module.
  - Agent 1 builds the contract in `modules/<m>/verif/`.
  - Agent 2 characterizes independently in `review/`: it writes EXPECTED.md first, then audits
    and mutation-tests Agent 1's contract once it is ready.
  - Agent 3 optimizes in `opt/`, working on copies only.
  - Physical preparation may overlap with all of these.
- **Workspace isolation:** each agent writes only to its own directory. The immutable golden is
  `modules/<m>/snapshot/` (read-only, SHA256SUMS, BASE_COMMIT), equal to `baseline/original_rtl/`.
- **Agent 3 and the contract:** Agent 3 must not read or influence `verif/` or `review/` until
  the contract is frozen, and nothing is accepted before then. Until then, Agent 3 evaluates
  provisionally with EQY against the golden plus the existing `test/` suites.
- **Constraint relay:** the orchestrator passes newly found behavioural constraints to Agent 3.
- **CPU budget** (10 cores / 64 GB, shared): at most 1 LibreLane harden at a time machine-wide
  (check `docker ps`), using about 4 cores. Agent 1 uses at most 3 jobs, Agent 2 at most 2, and
  Agent 3 at most 1 job, with no `ll_synth.sh` while a harden runs. Reuse cached artifacts when
  the hashes match.

## Review artifact per committed placement experiment (user request, 2026-11-26)
Every committed tetrising or placement experiment (block, cluster, whole chip) produces a
self-contained review page in `pd_flow/review_artifacts/<experiment>.html`, generated with
`pd_flow/scripts/review_artifact.py`. The orchestrator also publishes it as a private artifact.
Each page contains:
- the placement drawn from real DEF coordinates (rows, taps, fixed cells highlighted);
- metrics against the baseline, with the area breakdown by class;
- verification status;
- the decision;
- evidence paths.

## Packing target and effort (user decision D8, 2026-11-26)
- Physically designed blocks and clusters target **up to 90% packing density**: total cell area,
  taps included, over the placement region (a rectangle or a union of row segments, measured on
  site boundaries).
- Report density for every block. Anything below 85% needs a measured cause: pin access, routing
  congestion or overflow, or a DRC hazard.
- Routability must be shown by global and detailed routing with 0 DRC. A density the router cannot
  close is not a result.
- The orchestrator spawns every tetrising, placement and floorplan agent at maximum effort.

## Formal verification only (user decision D9, 2026-11-26)
- **No exhaustive testing.** Acceptance is formal: SBY (k-induction, abc pdr) and EQY proofs, covers,
  and negative controls.
- **X checks:** use formal X-propagation (for example Yosys `sat -enable_undef` / `xprop`, or an SBY
  harness), never 4-state exhaustive simulation.
- **Mutation:** a must-kill mutant counts as killed only by a formal item.
- **Sampled simulation:** short runs (seconds) may remain as non-gating smoke checks.

## Verification depth (user decision D9b, 2026-11-26; refines D9)
- **Combinational logic:** directed **edge cases** (boundaries, saturation, rounding ties, extremes
  of every input field, each table region) plus random **spot checks**, run in seconds. No
  exhaustive simulation, and no full formal proof required.
- **Sequential behaviour** (reset, load/hold, latency, handshake, power-up independence): SBY
  formal (k-induction or abc pdr), with covers and negative controls.
- **Candidate vs golden:** EQY equivalence remains mandatory before any optimized netlist or RTL
  is accepted.
- **Mutation:** a must-kill mutant may be killed by an edge-case/spot-check item or by a formal item.

## Tetris method, area objective (user decision D10, 2026-11-26)
- **Reference files:** `/Users/samuelzhang/Desktop/HW_tetrising_ai/tetris_layout_SKILL.md`,
  `tetris_layout_method.md`, `tetris_layout_routing-closure.md`, `tetris_layout_experiments.md`,
  `tetris_layout_energy-measurement.md`. Earlier briefs said `SKILL.md`/`method.md`; those names
  are wrong.
- **Objective:** area, not energy. `pd_flow/TETRIS_AREA_OBJECTIVE.md` replaces method §1, the §4
  cost function and gate G3, and wins where it conflicts with the reference.
- **Documentation:** every placement PLAN.md documents method steps 1–12 and gates G0–G4.

## Agent effort (user decision D8b, 2026-11-26)
Placement, tetrising and floorplan agents run at effort **high** (was max). The ~90% packing target (D8) is unchanged.

## Packing density (user decision D8c, 2026-11-26, supersedes D8's target)
~90% is a **potentially achievable bound** to note, not a target. Do not start from it. Tighten packing only while dry-run std-cell area improves, and **stop when packing density converges**: successive tighter trials give no further area gain, or density stops rising. Report the converged density and the trial sequence that shows convergence. No justification is needed for ending below 90% (or 85%).

## TT precheck gate (user request, 2026-11-26)
"we need this on so when we submit GDS direct to tinytapeout we dont get jumpscared with DRC".
- **Every signoff harden** that is accepted, reported as a result, or submitted must pass the real TT precheck:
  `pd_flow/scripts/tt_precheck.sh <run_dir> <evidence_dir>` (exit 0 = pass). It runs `tt/precheck/precheck.py`
  with every gf180mcuD check, including the KLayout GF180MCU DRC (`gf180mcu.drc`, decks `all,-density,-antenna`) and
  the KLayout antenna deck. It uses the precheck's PDK (open_pdks e8daeda7, as tt-gds-action@ttgf26c installs it) and
  the LibreLane image's KLayout 0.30.7. About 1 minute; no harden slot needed; counts as one LibreLane container.
- Put the evidence next to the experiment's signoff metrics (`results.md`, `results.xml`, `drc_*.xml`,
  `precheck.log`, `gds.sha256`). A review artifact's verification status names the precheck result.
- **Superseded 2026-11-27 (see "Post-signoff rules" at the end):** the in-flow KLayout DRC is now on and runs
  TT's deck. The precheck is still required for every accepted run. The older reasoning, kept for the record:
- Why not the in-flow `RUN_KLAYOUT_DRC`: it sits below the TT template's "DO NOT CHANGE" line in `src/config.json`.
  The flow PDK (54435919) also ships the older deck interface (`feol`/`beol`/`offgrid`), not the deck the precheck
  runs. Magic DRC stays the in-flow check; the precheck is the KLayout gate.
- Validated 2026-11-26: x0 (`md_x0_full`) and `xpk20_s1` (`dp_xpk20`) pass 12/12. A negative control (xpk20 GDS
  plus two Metal1 squares 0.1 µm apart) fails the KLayout GF180MCU DRC with exactly M1.2a = 1
  (`clusters/datapath/signoff/tt_precheck{,_negctl}/`; these two directories are not tracked in git, they
  exist only in the owner's working tree).

## No clock gating, no power optimization (user decision D12, 2026-11-26)
Do not propose or use clock gating (icgtp/ICG cells, gated clocks). Power is never an objective or a tiebreak; it is reported as a diagnostic only. Area is the only objective.

## Zero cap violations (user decision D13, 2026-11-26)
Max-capacitance violations must be **0** at signoff (`design__max_cap_violation__count` = 0); this replaces the D2 waiver for cap. Slew and fanout stayed inside the D2 band until 2026-11-27; they are 0 since the slew fix (next section).

## KLayout DRC clean, zero slew (user decisions D14, D15, 2026-11-26)
Full KLayout DRC (TT precheck decks) must be clean on the final GDS. Zero slew was deferred by the user at the 2026-11-26 signoff and is **met since commit 7026faf (2026-11-27)**: 0 max-slew violations at all 9 corners, and the harden fails on any. Cap = 0 still holds.

## Post-signoff rules (user requests of 2026-11-26 and 2026-11-27; `POSTSIGNOFF_PLAN.md`, PROGRESS.md P1, F4 to F6)
- **No behaviour change, in every task** (user: "In all cases do not change the behaviour"). The RTL in `src/` is
  not edited. A layout change is accepted only with the chip equivalence check passing against `src/`.
- **The harden fails by itself** on a max-cap, max-slew or setup violation at any of the 9 corners, on a hold
  violation, and on any in-flow KLayout DRC violation.
- **In-flow KLayout DRC** (`RUN_KLAYOUT_DRC` 1, `KLAYOUT_DRC_RUNSET` = `src/klayout_drc/tt_precheck_drc.rb`): TT's
  precheck deck (open_pdks e8daeda, vendored in `src/klayout_drc/deck`, verified against `deck.sha256` on every
  run) and TT's two commands. Never edit the deck. Density is excluded, as in TT's precheck.
- **Acceptance gate for any run:** `python3 pd_flow/scripts/signoff_gate.py <run_dir> --precheck <evidence_dir>`
  must exit 0, where `<evidence_dir>` is the out_dir of `pd_flow/scripts/tt_precheck.sh <run_dir> <evidence_dir>`
  on that same run. The gate checks cap, slew and fanout 0, setup and hold >= 0 at 9 corners, route and Magic
  DRC, LVS, antenna, in-flow KLayout DRC, and that the precheck belongs to the run's GDS. `--slew-band` and
  `--fanout-band` exist only to judge runs made before the slew fix.
- **Building a commit:** `bash pd_flow/scripts/mirror_sync.sh <space-free dir under ~/ttharden>`, then in that
  directory `python tt/tt_tool.py --create-user-config --pdk gf180mcuD` and `python tt/tt_tool.py --pdk gf180mcuD
  --harden` (after `source ~/ttsetup/env.sh`). The script refuses the evidence mirrors
  (`~/ttharden/attention_head_gf`, `baseline_h0`, `fa_ref`, `md_drc`, `wc_*`). For an experiment, sync a scratch
  mirror and edit the mirror's own `src/config.json`, never the repo's.
- **Two architectures:** CI builds on x86-64. A result counts only if the same layout comes out of CI's image
  (`cip-librelane-amd64:3.0.14`, see `postsignoff/ci_parity/scripts/`). Never retag
  `ghcr.io/librelane/librelane:3.0.14` (arm64).
- **Comparing layouts:** a GDS records its write time. Compare `nl`, `pnl`, DEF and ODB by sha256 and the GDS
  with timestamps zeroed (`postsignoff/flow_gate/scripts/gds_notime_sha.py`). The signed-off layout is
  `2b6f65fe...` (area 43,544.0 um2, commit 7026faf); before the slew fix it was `8bfc0042...` (43,295.9 um2).
- **The slew fix belongs to this netlist** (PROGRESS.md F7; `postsignoff/waived/REPORT.md`). `src/w1_pnr.sdc`
  (P&R-only loads on 33 nets) and `MANUAL_GLOBAL_PLACEMENTS` in `src/config.json` (all 1,351 cells) name
  synthesized nets and instances. After any change that reaches synthesis or the post-placement repair step
  (RTL, synthesis or repair settings, LibreLane, PDK), both are invalid: re-fit the loads and regenerate the
  placement (`postsignoff/waived/scripts/tetris/freeze.py`), then repeat the whole acceptance.
  - `src/w1_signoff.sdc` must stay a byte copy of LibreLane's `base.sdc` (sha256 `34c8f331...`), and
    `SIGNOFF_SDC_FILE` must stay set: without it signoff reads the P&R file. Never apply a patch to these files
    with `--whitespace=fix`.
  - The placement step fails the harden on an unknown name or a fixed cell. Three errors are applied
    silently: an instance missing from the dictionary (the tool places it), a position finer than the grid
    (truncated), and a wrong row orientation. Check every build with
    `postsignoff/waived/scripts/vtools_r3/check_mgp_handoff.py <run> --pin <dictionary hash>`.
  - The margins are thin (cap 4.5 fF on `fanout24/Z`, slew 85 ps). A build of the accepted inputs is the
    signed-off layout only if it is identical to it, view by view. A build that differs can be accepted only
    by passing the fallback below.
  - The pins and the commands are in `postsignoff/waived_verify/stage4/review.txt`, sections G and H. Use
    `postsignoff/waived_verify/stage5/gate/pins_check.sh` for the pins: stage 4's copy pins the gate script
    as it was before its defaults became zero.
  - The first real TT CI build must exit 0 and give the same timestamp-free GDS hash. If the hash differs,
    the fallback applies: binding text in `postsignoff/waived_verify/stage4/review.txt`, required change 2;
    restated in `REPORT.md` section 10; pins with `pins_check.sh --fallback`.
  - No flow step checks fanout. Only `scripts/signoff_gate.py` does, and CI does not run it.
- **Reports:** the harness may refuse to let a subagent write a report `.md` file. Then put the report in the
  final message and keep evidence in `.txt`, `.log` and `.json` files; the orchestrator saves the report.

## Acceptance script, clean branch, audits (phase 3, 2026-11-27)
- **Full acceptance of a commit:** `postsignoff/integration/final_signoff.sh <repo> <tag> <evidence dir>` with
  `EXPECT=<reference run>` (required; the signed-off reference is `~/ttharden/orch_7026faf_arm64/runs/wokwi`),
  `EXPECT_GDS_NOTIME` and `EXPECT_NL_SHA256` (the reference's recorded hashes; the script's header has the
  signed-off layout's) and `REV=<commit>`. It builds on arm64 and on CI's amd64 image and ends
  `FINAL_SIGNOFF: PASS` or `FAIL (...)`; the exit status is the verdict.
  - The tag must be new and the evidence directory empty, unless `SKIP_DONE=1` resumes that run.
  - It refuses to count a run made with tools that differ from the repo's HEAD, so commit script changes first.
  - Run it with `physical-design` checked out: the tools come from the working tree, also when the commit under
    test is on another branch.
  - About 7 minutes for both builds and all checks (22:22 to 22:29 on 2026-11-27).
- **Two checks sit beside the pinned gate scripts** (`postsignoff/integration/`): `run_complete_check.py` (the flow
  finished; 20 checker metrics the gate does not read are 0) and `clk_cone_check.py` (every flop is a plain `dffq`
  clocked from `clk` through buffers; the chip equivalence does not check clock connectivity).
- **Do not edit** `scripts/signoff_gate.py`, `scripts/tt_precheck.sh`, `final_assembly/eqy_chip/run_chip_equiv.sh`
  or `postsignoff/flow_gate/scripts/gds_notime_sha.py` without the verifier: its pin check
  (`postsignoff/waived_verify/stage5/gate/pins_check.sh`) pins their hashes, and the CI fallback needs that check.
  Their known gaps are listed in `postsignoff/audit/TRIAGE.md` (G1, G2, G3, G7).
- **The clean branch** is the local branch `submission`: `physical-design` at 25c9e22f without `pd_flow/`, without
  documents except `docs/info.md`, with comment-only edits and the signed-off GDS in `gds/`
  (`postsignoff/submission/REPORT.md`). A change to the design goes to `physical-design` first; rebuild the clean
  branch from it with `postsignoff/submission/edits.py`, then run the acceptance script on its head.
- **Audits:** `postsignoff/audit/` (two reports as handed back, `TRIAGE.md`, the whole-core proof in `compose/`,
  the GDS XOR in `xor/`).
- **Verifier's stage 6** (`postsignoff/waived_verify/stage6/review.txt`): the clean branch is accepted. Its
  required changes 1 to 6 on the acceptance tools are in commit cdf05165, with controls in
  `postsignoff/integration/controls_v4/`; it has not reviewed those fixes. Change a tool only together with a
  control that fails on what the change is for, and make sure a control whose mutation cannot be built counts as
  wrong (one such case had passed for the wrong reason).
- **First real CI build of the clean branch:** `postsignoff/submission/ci_accept_check.sh <CI run dir> <clean
  clone>` applies the verifier's rule. `CI_ACCEPT: PASS` accepts; anything else means the fallback of `REPORT.md`
  section 10.
