# The clean submission branch (phase 3, 2026-11-27)

**Branch `submission`, local only, head `ca67175f43da947a71d7129eb935e3280c1f3ee4`** (tree `04651def…`): three
commits on top of `physical-design` at 25c9e22f. It holds the final code, the flow configuration, the tests and
the signed-off GDS, and nothing of the process record. **It builds the identical layout**: two clean builds of
its head give the timestamp-free GDS hash `2b6f65fe97a2d3d605ad4be2b0fad8c562ce16c7e7589f6fba4c4ea06cb043bf`
and the same 312 metrics as the signed-off build of 7026faf. Nothing was pushed.

Owner's request: "create a branch which is cleaned up, so remove every doc and leave only the final cleaned
version of the code and gds for submission. In all cases do not change the behaviour."

## What is on it (88 files, 2.8 MB)
| Path | Files | What |
|---|---|---|
| `src/` | 60 | the 7 RTL files of `info.yaml`, `config.json`, the two SDC files, `pnr_exclude_md.cells`, and `klayout_drc/` (Tiny Tapeout's precheck deck, 49 files, read by the in-flow DRC) |
| `test/` | 14 | the Tiny Tapeout test and the block, controller, divider and top tests the `test` workflow runs |
| `python/` | 3 | the reference model, its test, and `smollm_extract.py` (the top test reads its output when present) |
| `gds/`, `lef/` | 3 | the signed-off GDS and LEF, and `gds_notime_sha.py` |
| `.github/workflows/` | 4 | `gds`, `docs`, `test`, `fpga` |
| `docs/info.md`, `info.yaml`, `LICENSE`, `.gitignore` | 4 | |

## What was removed
- `pd_flow/` (the whole process record and evidence; it stays on `physical-design`).
- Every document except `docs/info.md`: `README.md` (the unedited template), `INTEGRATION_LOG.md`, ten older
  pages in `docs/`, `python/accuracy_report.md`, `test/README.md`.
  **`docs/info.md` is kept on purpose: Tiny Tapeout's docs action fails without it.**
- Sources that are not in the design (`info.yaml` `source_files`): `src/Memaccess/`, `src/custom_mult.sv`,
  `src/gate_adder.v`, with their test `test/spi_byte/` and its step in the `test` workflow.
- The `pdk/gf180mcu-pdk` submodule and `.gitmodules`: 4.8 GB cloned by every CI job and read by none.
- Studies of earlier variants and pre-LibreLane scripts: `python/smollm_compare.py`, `smollm_e2e.py`,
  `accuracy_report.py`, `scripts/`, `benchmarks/`.
- Tool and editor leftovers: `.agents/`, `codex-reference/`, `.devcontainer/`, `.vscode/`, `pyrightconfig.json`,
  `test/tb.gtkw`. The `.gitignore` rules for removed folders.

## What was edited: comments only
Ten kept files cited material that is not on the branch (paths under `pd_flow/` and `docs/`, decision and trial
identifiers, the module names `score_mac` and `accum` that no longer exist). Only comment text changed:
`src/config.json` (`"//"` entries; Tiny Tapeout's tools drop them before LibreLane reads the file),
`src/project.v`, `src/exp_lut.v`, `src/max_reg.v`, `src/ripple_add.v`, `src/w1_pnr.sdc`,
`src/pnr_exclude_md.cells`, `docs/info.md`, `test/top/test_top_qspi.py`, `python/src/attention_model.py`.
The edit script is `edits.py` here.

**Left as they are, for the owner:** the "Jinyuan Zhao" bylines (`src/max_reg.v`, `src/exp_lut.v`,
`python/src/attention_model.py`), the informal comments and the assistant credit line in the Python model, and
`info.yaml`'s `language` and empty `discord`. The branch has no README.

## The GDS
`gds/tt_um_attention_head_gf.gds` and `lef/tt_um_attention_head_gf.lef` are the outputs of the arm64 build of
7026faf that the signoff gate and the precheck were bound to.

| | sha256 |
|---|---|
| GDS | `c12a48b6b36593e9d94cee10522fc7d1b9a2c5a8d09c1d805f1a0c0541326a68` |
| GDS without timestamps | `2b6f65fe97a2d3d605ad4be2b0fad8c562ce16c7e7589f6fba4c4ea06cb043bf` |
| LEF | `e8b8f6e954e0d488f4fa8681f5aa043ab5a1598eea6e489c588891c20a4e2936` |

No Tiny Tapeout action reads these files: the `gds` workflow builds its own GDS from the sources. They are the
reference to compare that build with (`python3 gds/gds_notime_sha.py <file.gds>`).

## Evidence that nothing changed
| Check | Result | Where |
|---|---|---|
| The flow configuration LibreLane reads (`config_merged.json`) | byte-identical to the signed-off build's (`16f3a7aa…`) | `signoff_ca67175/expect_compare.txt` |
| Clean builds of ca67175f on arm64 and on CI's amd64 image | both rc 0; netlist, powered netlist, DEF, ODB, GDS geometry, three SPEFs and all 312 metrics equal to the signed-off build: 20 of 20 items SAME | `signoff_ca67175/SUMMARY` |
| TT precheck; signoff gate (zero slew and fanout bands) | 12/12 and 12/12 on each build | `signoff_ca67175/tt_precheck*/`, `gate_*.txt` |
| The verifier's pin check on both builds | 50 pins pass, among them the eight views, the 312 metrics and the step-32 DEF. 2 fail, as they must: the hashes of `src/config.json` and `src/w1_pnr.sdc`, whose comments changed. Without comment lines both files equal the 7026faf versions. | `verifier_pins/` |
| Chip equivalence of the built netlist to this branch's `src/`; negative control | PASS (314 flops, 0 unmatched); the control ends as an equivalence FAIL | `signoff_ca67175/eqy_chip*/` |
| Clock connectivity of the netlist | PASS: 314 flops on `clk` through 3 buffer levels | `signoff_ca67175/clk_cone.txt` |
| The whole RTL core of this branch against the golden core | proven (`seq_eq_8/4/2`, `fv_top_8`), 15 of 15 | `../audit/compose/submission/` |
| Gate-level test; regression suites on an export of the commit | 3 pass, 1 skip; 6 of 6 | `signoff_ca67175/gl_test.log`, `regress/` |
| Tiny Tapeout's docs check | passes | run in the arm64 mirror |
| The committed GDS against an independent KLayout stream of the rebuilt layout (XOR, 22 layers) | 0 differences; against the previous layout: 31,078 | `../audit/xor/` |
| Control of the acceptance script: the same builds against the previous layout as reference | FAIL on identity only, exit 1 | `../integration/controls_v3/control_wrong_reference.txt` |
| No kept file names a path that does not exist; no home path, e-mail address or private link in the tree | checked | |

The acceptance script is `../integration/final_signoff.sh` at commit 8429e61c, run as
`REV=ca67175f… EXPECT=~/ttharden/orch_7026faf_arm64/runs/wokwi final_signoff.sh <repo> sub_ca67175 <this dir>/signoff_ca67175`.
The builds are `~/ttharden/orch_sub_ca67175_arm64` and `~/ttharden/orch_sub_ca67175_amd64`.

## Independent verification
The verifier of phase 2 (Opus 5.5, its own tools) was asked to check the branch and the reworked acceptance
scripts as its stage 6. It was still running when this file was first committed; its review goes to
`../waived_verify/stage6/review.txt`.

## What the owner should know before pushing
- **The branch keeps its history**, so it can be merged into `main`. That history contains `pd_flow/` (with home
  paths, three private page links and quoted messages; audit B, H1). 17 of its commits are `physical-design`
  commits that are not on GitHub yet. Pushing the branch publishes them with its own three. A single commit with the same tree
  (`04651def…`) would not, but it cannot be merged without `--allow-unrelated-histories`.
- `origin/main` has one commit the branch does not: it adds `DESLOP.md`. A merge is clean, and that document
  then stays on `main` until it is deleted there.
- The first real Tiny Tapeout CI build is still the open condition (`pd_flow/REPORT.md` section 10): it must end
  green and give the timestamp-free hash above. The margins are thin (max cap 4.5 fF, max slew 85 ps), so
  acceptance rests on the build being identical; a build that is not must go through the fallback checks.
- CI follows moving references (`tt-gds-action@ttgf26c`, tools `main`; the local builds used tools 21568ef7).
  Check them again just before pushing.
