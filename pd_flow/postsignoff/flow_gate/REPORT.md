# Flow gate: make the harden fail on max-cap (D13) and slow-corner setup (D6)

Date 2026-11-27. Agent `flow_gate`. Repo HEAD 4f61220. LibreLane 3.0.14, Docker image `ghcr.io/librelane/librelane:3.0.14` (arm64, id `0120940527b9`). tt-support-tools 21568ef (the local `tt/` and upstream `main` are the same commit).

**Result.**
- `config.patch` adds two keys, `MAX_CAP_VIOLATION_CORNERS: ["*"]` and `SETUP_VIOLATION_CORNERS: ["*"]`. With them, the harden fails on a max-cap violation at any corner and on a setup violation at any corner.
- The shipped design still hardens. Its layout is unchanged: netlist, post-PnR netlist, DEF, ODB and LEF are identical, the GDS is identical apart from its timestamps, and all 312 metrics are equal.
- Max slew still only warns.
- `pd_flow/scripts/signoff_gate.py` is the local gate. It passes the shipped run and fails every violating run tried, real and synthetic (17 of 17 controls behaved as intended).

## 1. How the checkers decide

Source: the image's copy of the package, `/nix/store/f8bhalkl…-python3-3.13.9-env/lib/python3.13/site-packages/librelane`. It was extracted with `docker create` + `docker cp` (no container started) to `~/ttharden/gate_src/img/librelane`.
- The container runs this copy. The host package is mounted at `/host_librelane` only when `_MOUNT_HOST_LIBRELANE=1` (`container.py:265`).
- It matches the host venv copy (`~/ttsetup/venv/.../librelane`, 3.0.14) except for 4 KLayout scripts.
- `steps/checker.py` is identical in both.

**Mechanism (`steps/checker.py`).**
- `TimingViolations.get_corner_wildcards` (line 530) takes `config[<KIND>_VIOLATION_CORNERS]`. Only if that value is falsy does it fall back to `config[TIMING_VIOLATION_CORNERS]`. It then drops the entries equal to `""` (the "match no corner" wildcard).
- `check_timing_violations` (lines 586–630) looks at every corner whose count is above 0:
  - A corner that matches a wildcard goes on the error list. The checker then raises `DeferredStepError`.
  - Any other violating corner only goes into a warning. The checker then logs `No <kind> violations found`, even when it has just printed the warning.
- This explains `flow.log` lines 281–285 of the shipped run: the slew warning is followed by "No max slew violations found".
- The threshold is count > 0. The setup and hold counts are endpoints with slack < 0, across all path groups (`scripts/openroad/sta/corner.tcl:309-346`). A count > 0 is therefore the same as a worst slack < 0.

| Checker (step) | Variable | Default in 3.0.14 | Shipped `resolved.json` | Where the value comes from | Fails the flow at |
|---|---|---|---|---|---|
| `Checker.SetupViolations` (68) | `SETUP_VIOLATION_CORNERS`, falling back to `TIMING_VIOLATION_CORNERS` | none (`corner_override` unset), so `None` | `None`, so `['*tt*']` is used | `TIMING_VIOLATION_CORNERS = ["*tt*"]` is set by LibreLane's PDK compatibility layer (`config/pdk_compat.py:320`) | nom/min/max **tt only** |
| `Checker.HoldViolations` (69) | `HOLD_VIOLATION_CORNERS` | `["*"]` (`checker.py:683`) | `['*']` | LibreLane default | all 9 corners |
| `Checker.MaxSlewViolations` (70) | `MAX_SLEW_VIOLATION_CORNERS` | `[""]` (`checker.py:672`) | `['']` | LibreLane default | none (warn only) |
| `Checker.MaxCapViolations` (71) | `MAX_CAP_VIOLATION_CORNERS` | `[""]` (`checker.py:661`) | `['']` | LibreLane default | none (warn only) |

**Where `TIMING_VIOLATION_CORNERS` comes from.** gf180mcuD (ciel 54435919) has no `libs.tech/librelane`. LibreLane therefore loads the legacy `libs.tech/openlane/config.tcl` (`config/config.py:858-871`). That file defines `LIB_SYNTH`, `LIB_SLOWEST` and `LIB_FASTEST` but no `LIB`. `migrate_old_config` turns those into `LIB` and `STA_CORNERS`, and in the same branch sets `TIMING_VIOLATION_CORNERS = ["*tt*"]` (`pdk_compat.py:207-321`).

**Not set by the project or by tt_tool.**
- `tt/tech.py` `GF180MCUDTech.librelane_config` sets `LIB`, `STA_CORNERS` and `DEFAULT_CORNER`, but no `*_VIOLATION_CORNERS`.
- No such key is in `src/config.json`, `src/user_config.json` or `src/config_merged.json`.

**Design keys override PDK keys.** The design config is applied over the PDK config (`config/config.py:714`). So a key in `src/config.json` wins over the PDK compatibility value. tt_tool's merge keeps it, because `override_config(config, user_config)` only replaces keys that appear in `user_config.json`.

**What a failed checker does to the run.**
- A `DeferredStepError` does not stop the flow. The remaining steps run, and `final/` is written, GDS included (`flows/sequential.py:389-405`).
- Then `FlowError` is raised (`sequential.py:408`), and `librelane` exits with status 2 (`__main__.py:191`).
- `tt_tool.py --harden` sees a non-zero status, logs `harden failed` and exits with status 1 (`tt/project.py:551-554`). It does not write `final/commit_id.json` or `pdk.json`.
- The controls in section 3 confirm all of this.
- The error text goes only to the console (the harden log), not to `flow.log`. In `flow.log` the failing checker's "Running…" line is followed directly by the next step.

**Other checkers.**
- `ERROR_ON_TR_DRC`, `ERROR_ON_MAGIC_DRC`, `ERROR_ON_ILLEGAL_OVERLAPS`, `ERROR_ON_LVS_ERROR`, `ERROR_ON_DISCONNECTED_PINS`, `ERROR_ON_LONG_WIRE` and `ERROR_ON_PDN_VIOLATIONS` are already `True`.
- The Classic flow has **no antenna checker**. `OpenROAD.CheckAntennas` only reports, so antenna violations never fail the harden. The local gate checks them, and the TT precheck has its own antenna check.
- KLayout DRC is off in the flow (D14 waiver; the TT precheck covers it).

**CTS clustering mechanism (for the stale comment).**
- OpenROAD's `TritonCTS::setupCharacterization` calls `getBufferFanoutLimit(sinkBuffer)`. That is the minimum of:
  - the SDC `set_max_fanout` on the design (LibreLane `base.sdc:24`, `MAX_FANOUT_CONSTRAINT`);
  - the buffer's SDC and Liberty limits. The gf180mcu 7-track Liberty files have no `max_fanout`.
- It then calls `options_->limitSinkClusteringSizes(limit)`. When `-sink_clustering_size` was given, this sets the size to `min(limit, size)` (`CtsOptions.cpp:32-41`).
- Sources read: OpenROAD `src/cts/src/TritonCTS.cpp` @ 0576db9 and `CtsOptions.cpp` @ 8be4d0f. These are the last commits before the image's `openroad-2026-02-17`; the image's exact OpenROAD commit is not recorded.
- The runs confirm it (shipped and earlier experiments, all with `CTS_SINK_CLUSTERING_SIZE` 20):

| `MAX_FANOUT_CONSTRAINT` | "clustered in groups of up to" | Runs |
|---|---|---|
| 16 | 16 | shipped, fa_ref, wc_fo16, wc_cap_f |
| 18 | 18 | wc_fo18 |
| 20 | 20 | wc_ref2–4, fx_c2/c3/c5, … |

- Shipped CTS log (`35-openroad-cts/openroad-cts.log`):
  - 314 sinks, clustered in groups of up to 16;
  - "Total number of sinks after clustering: 20", "Leaf buffers 20";
  - "Created 23 clock buffers".
- The old comment, 17 clusters of ≤ 20, was true for h2 (`fx_h2_k6`, fanout 20). It went stale when F3 set fanout 16.

## 2. Deliverables
- `pd_flow/postsignoff/flow_gate/config.patch`. `git apply --check` passes from the repo root. The patch touches the user section only: the text from the "DO NOT CHANGE" line to the end of the file is byte-identical before and after.
  - It adds two keys, and no key changes value:
    - `"MAX_CAP_VIOLATION_CORNERS": ["*"]` enforces D13 (max cap 0 at every corner);
    - `"SETUP_VIOLATION_CORNERS": ["*"]` enforces D6 (setup ≥ 0 at every corner).
  - Hold already defaults to `["*"]`. `MAX_SLEW_VIOLATION_CORNERS` stays at its default `[""]`, warn only (D15). Both facts are stated in `//` comments; no key is added for them.
  - The CTS comment at line 57 now reads "clusters of <= 16 sinks". Two new comment lines explain the mechanism and the numbers (20 clusters, 23 buffers, h2 at fanout 20 had 17 of ≤ 20). No CTS value changes.
- `pd_flow/scripts/signoff_gate.py <run_dir> [--precheck DIR] [--precheck-tests 12] [--slew-band 381] [--fanout-band 11]`.
  - It reads `final/metrics.json` and prints one PASS/FAIL line per check. Exit status: 0 pass, 1 fail, 2 unreadable run.
  - Checks:
    - `max-cap`: 0 at each of the 9 corners and overall;
    - `setup` and `hold`: worst slack ≥ 0 and violation count 0 at each corner;
    - `route-drc`, `magic-drc`, `illegal-overlap`, `lvs`, `antenna` (violating nets, violating pins, route antenna violations): all 0;
    - `slew-band` ≤ 381 and `fanout-band` ≤ 11, at each corner and overall;
    - optional `tt-precheck`: `results.xml` has 12 testcases and none failed, errored or was skipped; `results.md` has no ❌; `gds.sha256` equals the sha256 of this run's final GDS.
  - A missing metric fails its check.
  - It uses the metric names and corner list of `signoff_metrics.py`. `flow.log` completion is printed as information only.
- Evidence in this directory:
  - `flow_controls.txt`: per control, the config diff against HEAD, the checker settings in `resolved.json`, the `flow.log` checker steps, the harden-console error block, exit statuses, which outputs exist, and the gate-script output.
  - `positive_hashes.txt`;
  - `script_controls.txt`.
- Scripts in `scripts/`:
  - `make_mirrors.sh` and `run_harden.sh` reproduce the controls; `run_harden.sh` waits while 2 LibreLane containers are running;
  - `collect_flow_controls.sh` and `script_controls.sh` regenerate the evidence files;
  - `gds_notime_sha.py` hashes a GDS with the BGNLIB/BGNSTR timestamps zeroed.

## 3. Flow-gate controls (scratch mirrors `~/ttharden/gate_*`, `src/` = HEAD)
Every mirror ran `source ~/ttsetup/env.sh; python tt/tt_tool.py --pdk gf180mcuD --harden`, one at a time, about 70–90 s each.

| Control | Config vs HEAD | `tt_tool --harden` | Checker output | Intended? |
|---|---|---|---|---|
| **Positive** `gate_pos` | + patch | **0**, "Flow complete." | Max Slew: warning at max/min/nom ss, then "No max slew violations found". Max cap: none. Setup/hold: none. | yes |
| **Negative, cap** `gate_negcap` | + patch, `MAX_FANOUT_CONSTRAINT` 20, no `DESIGN_REPAIR_MAX_WIRE_LENGTH` | **1**, "harden failed" | `ERROR … deferred errors … Max Cap violations found in the following corners:` all 9 (1 at nom/min, 2 at max). Slew still only warns. | yes |
| Unpatched reference for cap: `wc_ref4` (existing run) | same sources and settings, no patch | completed, "Flow complete." | Max Cap warning at all 9 corners, then "No max cap violations found" | yes (the gap) |
| **Negative, setup** `gate_negsetup_p` | + patch, `CLOCK_PERIOD` 45 | **1**, "harden failed" | `Setup violations found in the following corners: max_ss, min_ss, nom_ss` (fatal); no other error | yes |
| Unpatched setup `gate_negsetup_u` | `CLOCK_PERIOD` 45 only | **0**, "Flow complete." | "Setup violations found … ss" warning, then "No setup violations found" | yes (the gap) |

- Positive control against the shipped run (`positive_hashes.txt`):
  - `nl`, `pnl`, `def`, `odb`, `lef` and `metrics.json` have identical sha256;
  - the raw GDS differs in 204 bytes, all of them inside the 68 BGNLIB/BGNSTR timestamp records: the timestamp-zeroed sha256 `8bfc0042…` is equal for both files;
  - the shipped run's `resolved.json` had `['']`/`None`; the patched run's has `MAX_CAP_VIOLATION_CORNERS ['*']` and `SETUP_VIOLATION_CORNERS ['*']`, with `HOLD` `['*']` and `MAX_SLEW` `['']` unchanged.
  - `src/config_merged.json` carries both keys.
- Cap control: its `nl`, `pnl` and `def` are identical to `wc_ref4`'s. The metrics match `wc_ref4`: 43,151.0 µm², slew/cap/fanout 148/2/0.
- Setup control at 45 ns:
  - ss setup worst slack: max −6.035 ns, nom −4.892 ns, min −3.964 ns (10 violating endpoints at each ss corner);
  - tt +19.4 ns or more, ff +30.2 ns or more, hold ≥ +0.100 ns;
  - cap 0, slew 109, DRC/LVS/antenna 0.
  - The post-CTS resizer reduced the deficit from about −15 ns and added area (44,417.7 µm²). That does not matter for the control.
  - The patched and unpatched layouts are identical (`nl`/`pnl`/`def`/`odb`/metrics; GDS equal apart from timestamps). So the two checker keys change only the verdict, never the layout.
- Slew (D15): in the positive and cap controls, max slew at the three ss corners (124/111/87 in the positive run) only warns.
- Outputs of a failed harden:
  - `final/gds/*.gds` and `final/metrics.json` are written;
  - `final/commit_id.json` and `runs/wokwi/pdk.json` are not.

**What CI's `gds` job would do** (`tt-gds-action@ttgf26c` `action.yml`, read with `gh api`; not run).
- The step "Make GDS with LibreLane" runs `./tt/tt_tool.py --harden --pdk gf180mcuD`. It gets status 1 and fails, so the job fails.
- "Linter output" (`if: always()`) and "Publish build logs" (`success() || failure()`) still run. The `GDS_logs` artifact therefore still contains `runs/wokwi/*`, including the GDS.
- "Prepare tt_submission artifact" and "Publish tt_submission artifact" are skipped, so there is no `tt_submission` artifact.
- The `precheck`, `gl_test` and `viewer` jobs depend on `gds` (`needs: gds`) and are skipped.

## 4. Gate-script controls (`script_controls.txt`, 17 of 17 as intended)
- **Pass (exit 0):** the shipped run with `--precheck pd_flow/final_assembly/signoff/tt_precheck`. All 11 checks pass: slew worst 124, fanout 0, precheck 12/12, GDS `12ee6427…` matches.
- **Fail (exit 1), real runs:**
  - `wc_ref4`: max-cap 1–2 at all 9 corners;
  - `baseline_h0`: max-cap 1 at max_tt/ss/ff;
  - the shipped run with the datapath negative-control precheck: 11/12, KLayout GF180MCU DRC failed, other GDS;
  - `fa_ref` with the shipped precheck: 12/12, but a different GDS;
  - `gate_negcap`: max-cap;
  - `gate_negsetup_p` and `gate_negsetup_u`: setup. The unpatched flow passes this run, and the script still catches it.
- **Fail (exit 1), synthetic runs:** copies of the shipped `metrics.json` with one fault each, in `~/ttharden/gate_work/synth`. Each failed exactly its own check:
  - setup −0.01 ns at max_ss; hold −0.001 ns at min_ff;
  - cap 1 at one corner; cap metric missing at one corner;
  - slew 382; fanout 12;
  - route DRC 1, Magic DRC 1, illegal overlap 1, LVS 1, antenna pins 1.
- **Exit 2:** a missing run directory.

## 5. Unverified or left open
- The CI behaviour is inferred from `action.yml`; no CI run was made, because pushing is not allowed.
- CI builds on x86-64 and the local image is arm64. Whether CI's layout meets the gate is the `ci_parity` agent's question: if CI's build has even one cap violation or a negative slow-corner setup slack, this patch turns CI's `gds` job red.
- Hold was not exercised by a failing harden. Its all-corner default is confirmed in the source and in `resolved.json`.
- The `""` filter in `get_corner_wildcards` uses `is not`, an identity test. It works because CPython keeps a single empty-string object. It is not a problem for these keys.
- D2 fanout band: the brief and `PROGRESS.md` give 11, but `AGENT_CONTEXT.md:95` describes a 11–13 noise band. The script defaults to 11, the stricter value; `--fanout-band` is the knob.
- The precheck check binds to the raw GDS sha256. A re-harden writes new timestamps, so it needs its own precheck run.
- `config.json:58` still quotes h2's "-676 um2; ff hold WNS +0.109 -> +0.058 ns", measured at fanout 20. The shipped ff hold is +0.099 ns. I left the line as it is: it is labelled h2 and was not in scope.
- Scratch mirrors use about 1 GB: `~/ttharden/gate_{base,pos,negcap,negsetup_p,negsetup_u,src,work}`.

## 6. Decision for the user
**Should a failing gate block the CI build?**
- With this patch it does. A cap or slow-corner setup violation makes the `gds` job fail. The `tt_submission` artifact is then not produced, and precheck, gl_test and viewer are skipped.
- That enforces D13 and D6 at the source. The cost is a red CI on any build that breaks them, including a CI-only layout difference.
- The alternative is to keep the flow warn-only and gate only locally, with `signoff_gate.py` before acceptance.

## 7. Orchestrator verification (2026-11-27)
The agent could not write this file (harness restriction); the text above is its hand-back appendix,
saved unchanged. Re-checked by the orchestrator:
- `config.patch` applied to a scratch copy of HEAD's `src/config.json` adds exactly two keys
  (`MAX_CAP_VIOLATION_CORNERS`, `SETUP_VIOLATION_CORNERS`), removes none, changes no value; the text from the
  DO-NOT-CHANGE line down is identical; the result is byte-identical to `gate_pos/src/config.json`.
- Positive control `gate_pos` against the shipped run: `nl`, `pnl`, `def`, `odb` and `metrics.json` have equal
  sha256; the timestamp-zeroed GDS hash is `8bfc0042...` for both.
- `resolved.json` of each control holds the settings the table states (cap/setup `['*']` in the patched runs,
  `['']`/`None` in the unpatched one).
- Console logs `gate_negcap/gate_harden.log` and `gate_negsetup_p/gate_harden.log` show the deferred error and
  "harden failed"; `commit_id.json` and `pdk.json` are absent in both, present in the two passing runs.
- `signoff_gate.py` run by the orchestrator: shipped run with the shipped precheck PASS 11/11 (exit 0);
  `gate_negcap` FAIL max-cap; `gate_negsetup_p` and `gate_negsetup_u` FAIL setup (exit 1).
- `steps/checker.py:530-540` and `config/pdk_compat.py:320` read in the image copy: as described.

Decision taken by the orchestrator on section 6: the patch is applied, because the user asked for the flow to
fail on these violations. The consequence (a red CI `gds` job and no submission artifact on any build that
breaks D13 or D6) is reported to the user.
