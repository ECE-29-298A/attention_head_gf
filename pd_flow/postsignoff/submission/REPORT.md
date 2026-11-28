# The clean submission branch (phase 3, 2026-11-27)

**Branch `submission`, local only, head `ca67175f43da947a71d7129eb935e3280c1f3ee4`** (tree `04651def…`): three
commits on top of `physical-design` at 25c9e22f. It holds the final code, the flow configuration, the tests and
the signed-off GDS, and nothing of the process record. **It builds the identical layout**: four clean builds of
its head (two on each architecture) give the timestamp-free GDS hash
`2b6f65fe97a2d3d605ad4be2b0fad8c562ce16c7e7589f6fba4c4ea06cb043bf` and the same 312 metrics as the signed-off
build of 7026faf. **The independent verifier accepted the branch with no change required.** Nothing was pushed.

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
| The flow configuration LibreLane reads (`config_merged.json`) | byte-identical to the signed-off build's (`16f3a7aa…`) | `signoff_ca67175_v4/expect_compare.txt` |
| Two acceptance runs of ca67175f, each from fresh clean builds on arm64 and on CI's amd64 image | `FINAL_SIGNOFF: PASS` twice. In the second run (tools as hardened after the verifier's review, commit cdf05165): netlist, powered netlist, DEF, ODB, LEF, GDS geometry, three SPEFs, all 312 metrics and the merged configuration equal the signed-off build, 22 of 22 items, and the reference run has its recorded hashes | `signoff_ca67175_v4/SUMMARY`; first run (tools at 8429e61c, 20 of 20 items): `signoff_ca67175/SUMMARY` |
| TT precheck; signoff gate (zero slew and fanout bands) | 12/12 and 12/12 on each build | `signoff_ca67175_v4/tt_precheck*/`, `gate_*.txt` |
| The verifier's pin check on both builds | 50 pins pass, among them the eight views, the 312 metrics and the step-32 DEF. 2 fail, as they must: the hashes of `src/config.json` and `src/w1_pnr.sdc`, whose comments changed. Without comment lines both files equal the 7026faf versions. | `verifier_pins/` |
| Chip equivalence of the built netlist to this branch's `src/`; negative control | PASS (314 flops, 0 unmatched); the control ends as an equivalence FAIL | `signoff_ca67175_v4/eqy_chip*/` |
| Clock connectivity of the netlist | PASS: 314 flops on `clk` through 3 buffer levels (the checker as reworked after the verifier's review) | `signoff_ca67175_v4/clk_cone.txt` |
| The whole RTL core of this branch against the golden core | proven (`seq_eq_8/4/2`, `fv_top_8`), 15 of 15 | `../audit/compose/submission/` |
| Gate-level test; regression suites on an export of the commit | 3 pass, 1 skip; 6 of 6 | `signoff_ca67175_v4/gl_test.log`, `regress/` |
| The branch's own `test` workflow: its four test steps, taken from the commit's `test.yaml`, on an export of the commit in an Ubuntu 24.04 image (Python 3.11, cocotb 2.1.0, iverilog 12.0) | 4 of 4 steps pass | `ci_test_steps/` |
| Tiny Tapeout's docs check | passes | run in the arm64 mirror |
| The committed GDS against an independent KLayout stream of the rebuilt layout (XOR, 22 layers) | 0 differences; against the previous layout: 31,078 | `../audit/xor/` |
| Control of the acceptance script: the same builds against the previous layout as reference | FAIL on identity only, exit 1 | `../integration/controls_v3/control_wrong_reference.txt` |
| No kept file names a path that does not exist; no home path, e-mail address or private link in the tree | checked | |

The acceptance script is `../integration/final_signoff.sh`. The second run, at commit cdf05165:
`REV=ca67175f… EXPECT=~/ttharden/orch_7026faf_arm64/runs/wokwi EXPECT_GDS_NOTIME=2b6f65fe… EXPECT_NL_SHA256=faee9843… final_signoff.sh <repo> sub_ca67175_v4 <this dir>/signoff_ca67175_v4`
(the two full hashes are in the script's header). Its builds are `~/ttharden/orch_sub_ca67175_v4_arm64` and
`_amd64`; the first run's are `~/ttharden/orch_sub_ca67175_arm64` and `_amd64`.

## Independent verification
The verifier of phase 2 (Opus 5.5, its own tools and its own criteria, written before it read the diff) reviewed
the branch and the acceptance scripts as its stage 6: `../waived_verify/stage6/review.txt`.

**Its verdict on the branch: ACCEPT, no change required.**
- Every file that the harden, the tests or CI read is unchanged or changed in comments only, by the rules of the
  tool that reads it, with two methods per file type. The whole design gives identical yosys RTLIL.
- Two changes are not comments and are harmless: two docstrings that nothing reads, and the removed `test.yaml`
  step, which tested only removed sources.
- Nothing that remains reads a removed path. A fresh clone checks out with no submodule.
- The tracked GDS and LEF are the signed-off ones, and no workflow or Tiny Tapeout tool reads `gds/` or `lef/`.
- Both builds equal its pins. Its own equivalence check against this branch's RTL and its gate-level test pass.

**Its findings were all in the acceptance tools, not in the branch or the layout** (required changes 1 to 7):
- 1 to 6 are fixed in commit cdf05165, with controls (`../integration/controls_v4/`): the clock checker passed six
  unusual but legal netlists wrongly (the shipped netlist contains none of them), and the acceptance and
  regression scripts had five smaller gaps. **The verifier has not reviewed these fixes.** Its own six cases, run
  against the new checker, are all caught (`../integration/controls_v4/verifier_K_cases.txt`).
- 7 is the rule for accepting the first real CI build of this branch; see the next section.
- It did not run the acceptance script end to end on synthetic failures; its review lists those cases as not
  checked. Three such runs were added afterwards (`../integration/controls_v4/control_end_to_end.txt`).

## Accepting the first real CI build (the verifier's rule)
The branch's comment edits change the hashes of `src/config.json` and `src/w1_pnr.sdc`, so the verifier's pin
check cannot pass in full on this branch. Its rule, made executable in `ci_accept_check.sh` here:
1. The `gds` workflow's harden step is green.
2. `bash pd_flow/postsignoff/submission/ci_accept_check.sh <CI's run directory> <clean clone of the pushed commit>`
   prints `CI_ACCEPT: PASS`. It checks:
   - the clone's tree is `04651def4b713318e37723a63d2e5d98acf1085e`;
   - the run finished;
   - `commit_id.json` names the pushed commit and tt-support-tools 21568ef7;
   - the pin check holds for all 50 other pins (the eight layout views, 312 metrics, step-32 DEF) and fails only
     on those two files, with their known hashes.
3. Anything else is `FALLBACK NEEDED`: that GDS is not signed off as it is. Then the fallback of
   `pd_flow/REPORT.md` section 10 applies, with the equivalence run against the clone's `src/` and the gate-level
   test with its `test/`.

On the four local builds of the branch the script prints `CI_ACCEPT: PASS`; on the signed-off build of 7026faf
(another tree) and on the previous layout it prints `FALLBACK NEEDED` (`ci_accept_controls.txt`).

**Two consequences:**
- **CI takes tt-support-tools at `main` when it runs.** If that is no longer 21568ef7, the rule sends the run to
  the fallback even when the GDS hash is right.
- **The tree is pinned.** Pushing the branch as it is keeps the tree. A merge with `origin/main` adds `DESLOP.md`
  and changes the tree, so the rule would send it to the fallback although the sources are the same; delete that
  file in the merge, or push the branch itself.

## What the owner should know before pushing
- **The branch keeps its history**, so it can be merged into `main`. That history contains `pd_flow/` (with home
  paths, three private page links and quoted messages; audit B, H1). 17 of its commits are `physical-design`
  commits that are not on GitHub yet. Pushing the branch publishes them with its own three. A single commit with the same tree
  (`04651def…`) would not, but it cannot be merged without `--allow-unrelated-histories`.
- `origin/main` has one commit the branch does not: it adds `DESLOP.md`. A merge is clean, and that document
  then stays on `main` until it is deleted there.
- The first real Tiny Tapeout CI build is still the open condition (`pd_flow/REPORT.md` section 10): it must end
  green and give the timestamp-free hash above (quick check: `python3 gds/gds_notime_sha.py` on the artifact's
  GDS; full check: the section above). The margins are thin (max cap 4.5 fF, max slew 85 ps), so acceptance
  rests on the build being identical; a build that is not must go through the fallback checks.
- CI follows moving references (`tt-gds-action@ttgf26c`, tools `main`; the local builds used tools 21568ef7).
  Check them again just before pushing.
