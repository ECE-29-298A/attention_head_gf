# CI parity: will CI's x86-64 build of HEAD meet signoff? (phase 1, agent A)

The agent could not write this file (harness restriction). The text between the rules is its hand-back,
saved unchanged; the orchestrator's verification follows it.

---
## 1. Answers

**The answer is yes: CI's x86-64 build of HEAD will meet the same signoff as the shipped local build.** No CI run of HEAD exists, so this is a prediction, but every test below supports it.

- **Q1, baseline source.** CI run 45930433662 (4d749b0) and the local arm64 build `~/ttharden/baseline_h0` are identical:
  - All 72 step directories match (99 design files).
  - The synthesized netlist, final/nl, final/pnl, both DEFs, ODB, LEF and SPEF match, and so does the GDS once its timestamp records are zeroed.
  - All 311 metrics match: area 46,819.2, setup +41.79, hold +0.109, slew/cap/fanout 381/1/11 at every corner.
  - `resolved.json` differs in 0 of 411 keys once paths are normalized. Raw, the only differences are PDK paths and the per-architecture nix store hash.
  - tt-support-tools: CI checked out `main`, which was **21568ef7**, the same as local `tt/`. The four CI runs are also identical to each other.
- **Q2, HEAD on x86-64** (CI's amd64 image under Rosetta, 4 routing threads like CI):
  - Every design file at every step matches the shipped arm64 run, and all signoff metrics match.
  - It meets every decision: cap 0 at all 9 corners (D13); worst setup +39.53 ns, worst hold +0.099 ns, DRC/LVS/antenna 0 (D6); slew 124 and fanout 0 (D2); area 43,295.9 µm².
  - The geometry matched the shipped GDS, so the precheck rule didn't require it, but I ran the TT precheck on the amd64 GDS anyway: **12/12 pass**.
  - The only difference is `power__leakage__total`, in the 8th significant digit. A native arm64 run at 4 threads shows this comes from the architecture, not the thread count. Power is diagnostic only.
- **Q3, emulation fidelity.** Faithful. The emulated amd64 build of the baseline reproduces CI's artifacts bit for bit at all 72 steps. It uses CI's exact binaries (same nix env hash, same Magic and Netgen build stamps). Thread count makes no difference: CI's 4 threads against local 10 on the baseline, and arm64 at 4 against 10 on HEAD.
- **Q4.** Not applicable, so there is no `ci_config.patch`.

**CI's raw GDS sha256 will not be 12ee6427**, because the GDS records its write time. Compare the timestamp-free hash instead: `8bfc0042bf2e2d5746b602e13708d30300a990800795c56c74f3ed71e38934fc` (from `scripts/gdsnorm.py`). Both the shipped and the amd64 GDS give this hash.

## 2. Deliverables
In `pd_flow/postsignoff/ci_parity/`:
- `compare/*.json`: 13 run-pair comparisons — the four questions, CI against CI, noise controls and negative controls.
- `hashes/*.txt`: 12 hash lists.
- `metrics/`: metrics JSON and decision checks.
- `precheck/emu_amd64_head/`: the precheck output.
- `scripts/`: gdsnorm, cip_compare, cip_table, cip_hashlist, cip_decisions, cip_harden.sh, and two docker shims.

The runs themselves are in `~/ttharden/cip_base_amd64`, `cip_head_amd64` and `cip_head_arm64_4thr`; the CI downloads are in `~/ttharden/cip_ci/`.

**REPORT.md is not there.** The harness refused to let me write a report `.md` file. The appendix below holds its key tables, ready for you to save as REPORT.md.

## 3. How I verified it
- **Noise:** the shipped run, `fa_ref` and `wc_cap_f` match at every step.
- **Negative controls:** comparing `wc_ref4` with shipped flags 21 differing steps and exactly the 2 changed config keys. The decision checker fails the CI baseline on D13 (cap 1).
- **Harden times:** 3 min 13 s for the baseline and 2 min 50 s for HEAD, both emulated, run one at a time.
- **Image tag:** `docker image inspect ghcr.io/librelane/librelane:3.0.14` still prints `arm64`.

## 4. Unverified or left open
- Real CI hosts may have AVX-512, which Rosetta can't emulate. Even so, the only architecture-sensitive output I found is the leakage diagnostic.
- CI's precheck job uses a different KLayout build (from nix; its own comment says ≥0.30.8) than the local gate (0.30.7). Both run PDK e8daeda's deck. CI's precheck passing on HEAD is predicted, not observed.
- `tools-ref: main` isn't pinned. Today it is still 21568ef, and the `ttgf26c` tag still points to df73a1e. A later push could pick up a newer tt-support-tools.
- The amd64 image is still present (5.56 GB). To remove it: `docker rmi cip-librelane-amd64:3.0.14 ghcr.io/librelane/librelane@sha256:23fc800d…`.

## 5. Decisions for the user
None needed. You may want to pin tt-support-tools, which means changing `.github/` — I wrote no patch for that.

---
## Appendix: REPORT.md content

**How CI hardens compared with local**

| Item | CI | Local |
|---|---|---|
| Action | tt-gds-action@ttgf26c = df73a1e7 | n/a |
| tt-support-tools | 21568ef7 | 21568ef |
| Commands | `--create-user-config`, then `--harden` | same |
| Image | 3.0.14 amd64 `sha256:23fc800d` | 3.0.14 arm64 `sha256:f851ed1a` |
| Tools | OpenROAD dcf36133, Yosys 0.62, Magic 8.3.623, Netgen 1.5.316, KLayout 0.30.7 | same versions |
| PDK | ciel 54435919 | ciel 54435919 |
| Detailed-routing threads | 4 | 10 (shown not to matter) |

**Q1: baseline, CI = local arm64**

| Item | Value | Equal |
|---|---|---|
| synth netlist | a339bf99 | yes |
| nl | a8286e1b | yes |
| pnl | 18497563 | yes |
| detailed-placement DEF | c96c6cec | yes |
| final DEF | 62b6a9c4 | yes |
| ODB | f4db926c | yes |
| GDS (timestamps zeroed) | 743e5b58 | yes |
| raw GDS | timestamps differ | no |
| worst setup / hold, per-corner slack | +41.7942 / +0.1086 ns | all 9 corners equal |
| slew / cap / fanout | 381 / 1 / 11 | yes |
| DRC / LVS / antenna | 0 / 0 / 0 | yes |

**Q3: emulated amd64 baseline against CI**
- 0 differences across 38 final files, 72 steps, `resolved.json` and 311 metrics.

**Q2: HEAD, shipped arm64 = emulated amd64**

| Item | Value | Equal |
|---|---|---|
| synth netlist | 4beb5126 | yes |
| nl | acc8c3b2 | yes |
| pnl | 224cfa67 | yes |
| detailed-placement DEF | b627f4bf | yes |
| final DEF | da5d4b73 | yes |
| ODB | 253bea0d | yes |
| GDS (timestamps zeroed) | 8bfc0042 | yes |
| raw GDS | 12ee6427 / 9205f073 | no (timestamps only) |
| LEF | cfde30c3 | yes |
| SPEF | 10fff019 | yes |

- Per corner, setup / hold (ns) and slew/cap/fanout are equal on both architectures:

| Corner | setup | hold | slew/cap/fanout |
|---|---:|---:|---|
| nom_tt | 70.64 | 0.407 | 0/0/0 |
| nom_ss | 40.75 | 1.122 | 111/0/0 |
| nom_ff | 75.89 | 0.107 | 0/0/0 |
| min_tt | 71.15 | 0.418 | 0/0/0 |
| min_ss | 41.74 | 1.144 | 87/0/0 |
| min_ff | 76.02 | 0.113 | 0/0/0 |
| max_tt | 70.02 | 0.394 | 0/0/0 |
| max_ss | 39.53 | 1.097 | 124/0/0 |
| max_ff | 75.73 | 0.099 | 0/0/0 |

- Differences: leakage 1.807490974670145e-07 against 1.807490832561598e-07; two power-report lines; 2 of 2,959 IR-drop rows (off by 1e-6 V).

**Commands**
- Pull and tag the amd64 image: `docker pull --platform linux/amd64 ghcr.io/librelane/librelane@sha256:23fc800d…`, then `docker tag … cip-librelane-amd64:3.0.14`.
- Point LibreLane at it with `LIBRELANE_IMAGE_OVERRIDE`; run the harden through `scripts/cip_harden.sh`.
- For CI's 4 threads, pass `CIP_ENGINE=scripts/shim_ci4/docker`, which adds `--platform linux/amd64 -e _OPENLANE_MAX_CORES=4`.
- Compare runs with `cip_compare.py A B --json`.
- Precheck: `pd_flow/scripts/tt_precheck.sh ~/ttharden/cip_head_amd64/runs/wokwi …/precheck/emu_amd64_head`.

---
## Orchestrator verification (2026-11-27)
- Images: `ghcr.io/librelane/librelane:3.0.14` is still arm64 (`0120940527b9`); `cip-librelane-amd64:3.0.14`
  is amd64 with repo digest `sha256:23fc800d...`.
- The amd64 runs really used the amd64 image: `resolved.json` of `cip_base_amd64` and `cip_head_amd64` names
  nix env `8y4m6wgn...`, the same as CI's `resolved.json` (run 45930433662); the arm64 runs name `f8bhalkl...`.
- Baseline, three builds (CI, emulated amd64, local arm64 `baseline_h0`): synthesized netlist, `nl`, `pnl`,
  DEF and ODB have equal sha256; timestamp-zeroed GDS hash `743e5b58...` for all three (hashed with the flow
  gate agent's independent script). `metrics.json`: 311 keys, 0 differ; CI's file only orders its keys
  differently.
- HEAD, shipped arm64 against emulated amd64: synthesized netlist, `nl`, `pnl`, DEF and ODB equal;
  timestamp-zeroed GDS hash `8bfc0042...` for both; `metrics.json` differs in exactly one of 312 keys,
  `power__leakage__total`, in the 8th significant digit. The arm64 4-thread run equals the shipped run.
- `pd_flow/scripts/signoff_gate.py` on `cip_head_amd64` with `precheck/emu_amd64_head`: PASS 11/11, precheck
  12/12 bound to that run's GDS (`9205f073...`).

Still open: this build is HEAD before the phase-1 patches. The patched tree (checker settings, in-flow KLayout
DRC) and the final layout after phase 2 are rebuilt on amd64 in the final re-signoff. A real CI run needs a
push, which the workflow forbids without the user's say.
