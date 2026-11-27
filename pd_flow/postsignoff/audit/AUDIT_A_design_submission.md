<!-- Phase 3, audit A (Fable agent, 2026-11-27, HEAD 25c9e22f). Saved by the orchestrator from the agent's hand-back,
     unedited. The agent changed nothing in the repository; its working files are under ~/ttharden/aud_a_*. -->

# Audit A: everything outside `pd_flow/`, and the submission as Tiny Tapeout (TT) consumes it

Repo `/Users/samuelzhang/Desktop/2B ECE/attention_head_gf`, HEAD `25c9e22f`. Nothing in the repository was changed. All my files are under `/Users/samuelzhang/ttharden/aud_a_{1,2,3,4,5,ext,tools,logs}`.

## Summary

1. **No blocker found in what TT will build, but this design has never run in GitHub CI.** The last pushed commit's `gds` workflow failed in its gate-level test job. Every CI job I could replay locally at HEAD passes.
2. **Clean branch: keep 85 of the 188 tracked entries outside `pd_flow/`, plus the GDS.** `docs/info.md` has to stay, and one test-workflow step has to go with the files it tests. A private tree with exactly this set plus comment-only cleanups rebuilt on arm64 to the signed-off hash `2b6f65fe…` and passes the test steps.
3. **Four things to manage at push time:** TT's moving action and tools references, a 4.8 GB submodule cloned by every job, the local branch being 1 commit behind the remote, and not knowing which branch the TT portal reads.

State check against your brief:
- **Hash and metrics hold.** Both evidence builds have rc=0 and timestamp-free hash `2b6f65fe97a2…43bf`; area is 43,544 with slew, cap and fanout violations at 0.
- **The builds are of `7026faf8`, not HEAD.** `git diff --name-only 7026faf8 HEAD -- . ':!pd_flow'` is empty, so the flow inputs are the same.
- **HEAD produces the same flow config.** `tt_tool.py --create-user-config` on a HEAD mirror gives `src/config_merged.json` sha256 `16f3a7aa…d7ae`, byte-identical to both evidence mirrors.
- **One correction.** The 1,351 `MANUAL_GLOBAL_PLACEMENTS` are 1,293 synthesized instances plus 58 created before step 33 (22 `fanout*`, 14 `load_slew*`, 4 `wire*`, 18 re-inserted tie cells). The layout therefore depends on the pre-placement repair names as well as on synthesis output. All 1,351 exist in the final netlist.

## 1. Findings

| ID | Severity | Location | What is wrong | Evidence | Action | Can the action change behaviour or layout? |
|---|---|---|---|---|---|---|
| F1 | should-fix (verify) | `.github/workflows/gds.yaml:28-38`; history | No commit with this RTL and config has run in GitHub CI. The last pushed commit (`4d749b01`) failed `gl_test`. Since the last CI-built source, `attention_controller.sv`, `divider.v`, `mac_unit.v`, `config.json` (18 keys) and the tests changed, and the in-flow KLayout DRC step is new. | `/Users/samuelzhang/ttharden/glt_ci_artifacts/gatelevel_test_results/results.xml`: 3 of 3 runnable tests fail with "Cannot convert Logic('X') to int". `git diff --stat d9bdd501 HEAD -- . ':(exclude)pd_flow' ':(exclude)src/klayout_drc'`: 12 files. `ls ~/ttharden/cip_ci/45930433662/GDS_logs/runs/wokwi` has no `klayout-drc` step. Local replays are listed below the table. | After the owner pushes, require `gds` (all four jobs), `docs` and `test` green. Download the `tt_submission` artifact and check its timestamp-free hash is `2b6f65fe…` before submitting a revision. TT's guide asks for "Passing GDS and Docs Actions". | No |
| F2 | should-fix (risk) | `gds.yaml:17,26,38,47`, `docs.yaml:17`, `fpga.yaml:19` | CI builds with moving references: the tag `@ttgf26c` (TT force-moves tags, action README lines 15-16), tools at `tools-ref: main`, and the LibreLane version default set inside the action (`action.yml:52-58`). The DEF template, die area and corner config come from the tools checkout. | At 11:11 EST today `git ls-remote` gives tag `ttgf26c` = `df73a1e7` (committed 2026-11-24) and tt-support-tools `main` = `21568ef7`, the version in every local mirror. | Re-run both `ls-remote` commands just before the push. If either moved, rebuild locally with the new tools first. Optional owner decision: pin `tools-ref` and `librelane-version: 3.0.14` in `gds.yaml`. | A moved reference can change the layout or break the name-keyed placements and the 33 `set_load` nets. Pinning cannot: both values equal today's defaults. |
| F3 | should-fix | `.gitmodules:1-4`; `gds.yaml:14,35`, `docs.yaml:14`, `test.yaml:10`, `fpga.yaml:16` | Submodule `pdk/gf180mcu-pdk` is cloned recursively by every job that checks out, and nothing in the build, the TT checks or the tests uses it. | `du -sh pdk/gf180mcu-pdk` = 4.8 GB with 7 nested submodules. `grep -rn gf180mcu-pdk` outside `pd_flow/` hits only `scripts/gf180_one_tile.py:14` and `docs/spi-byte-gf180-area.md`. It is empty in both evidence mirrors. The `gds` job needs about 4.8 GB + 5.56 GB image + 3.8 GB PDK. The four earlier CI runs had it and built, so this is cost and disk margin. | On the clean branch remove the gitlink and `.gitmodules` together. I expect a gitlink without `.gitmodules` to fail `actions/checkout` ("No url found for submodule path"); I did not test that. | No (my clean-candidate rebuild had neither) |
| F4 | should-fix (clean branch) | `.github/workflows/test.yaml:50-51` | The step `make -C test/spi_byte test lint` tests `src/Memaccess/*`, which is not in the design. It fails if either directory is removed. | With the step removed, the remaining steps and the model pytest pass in the clean candidate (Ubuntu 24.04 container). | Remove the step in the same change as `test/spi_byte` and `src/Memaccess`. | No (tests only) |
| F5 | note | `src/custom_mult.sv`, `src/gate_adder.v`, `src/Memaccess/*` (5) | These files are in `src/` but not in `info.yaml:19-26`, and TT publishes `src/*` in both artifacts. `custom_mult.sv` is an empty stub and `Memaccess/addr_gen.v` is 0 bytes. | `ls ~/ttharden/cip_ci/45930433662/GDS_logs/src` lists them. No design file instantiates them. | Remove. | No (same hash without them) |
| F6 | note | `docs/*.md` except `info.md` | Ten old pages are published in the `tt_submission` artifact (`docs/*`), and some contradict the RTL: `docs/controller.md:6` says one `0x03` read, `src/attention_controller.sv:4` says `0x6B`. Four carry "Historical INT4" banners. | The CI artifact `~/ttharden/glt_ci_artifacts/tt_submission/docs/` contains them. | Remove the ten; keep `docs/info.md`. | No |
| F7 | note | branch state | Local `physical-design` is 17 ahead and 1 behind `origin/physical-design` (a collaborator's `docs/optimizations-timeline.md`, `4d749b01`). A push of that branch is rejected without a merge. Every top-level entry, including `.agents`, `codex-reference` and 8,473 `pd_flow` files, is already on the remote. | `git log HEAD..origin/physical-design`; `git ls-tree --name-only origin/physical-design`. Remote-tracking state is from the last fetch. | Push the clean branch under a new name, or merge first (owner's decision). Removal tidies the branch, not the published history. | No |
| F8 | note | `src/klayout_drc/`, precheck job | CI's precheck uses PDK `e8daeda` and nix-pinned tools; the harden uses PDK `54435919`. The in-flow DRC deck is a true copy of the `e8daeda` deck. The local 12/12 precheck evidence used the LibreLane image's KLayout, so CI's precheck is the authority. | `diff -rq <PDK e8daeda>/libs.tech/klayout/tech/drc src/klayout_drc/deck` shows only `README.md` and `testing/` missing. `shasum -c deck.sha256`: 47/47 OK. The step took 2 min 27 s and 875 MiB under amd64 emulation. | None. | n/a |
| F9 | note | `test/divider/tb_divider.sv:10`, `test/blocks/test_exp_lut.py`, `test/top/test_top_qspi.py` | Two block tests use default parameters (divider 1,1; `exp_lut` REGISTERED=1), while the design uses 0,0 and 0 (`src/attention_controller.sv:108,112`). `real_smollm_head` is always skipped in CI. `python/test_attention_model.py` (11 tests, pass) is not in `test.yaml`. | `grep -rn 'LATCH_DENOMINATOR\|REGISTERED' test/` has no hits. The shipped configuration is covered by `test/controller`, `test/top` and the gate-level test. | Optional test additions only. | No |
| F10 | note | `src/divider.v:52`, `src/ripple_add.v:12`, `src/project.v:12` | Lint shows two unused-bit warnings and one file-name warning; LibreLane prints "2 Lint warnings" in the CI summary and does not fail on them. I found no dead code beyond parameter branches the top does not select. `attention_controller.sv:70` `output_index` is read by `test/controller/tb_controller.sv:182-186`: keep it. | `verilator --lint-only -Wall` on the 7 design files; `runs/wokwi/01-verilator-lint/verilator-lint.log`. | Leave the RTL as it is. | n/a |
| F11 | note | `src/max_reg.v:2`, `src/exp_lut.v:2`, `python/src/attention_model.py:2,346` | "Jinyuan Zhao" appears in three kept files and is not in the `info.yaml:4` author list. Line 346 reads "# Thank you Claude Code". `.agents/` (8 assistant skill files) and `codex-reference/` (52 files about another design, with a course name) are tool leftovers. | Greps for home paths, e-mail addresses and secret patterns outside `pd_flow/` hit only template text (`test/tb.gtkw:5,8`, `.devcontainer/Dockerfile:5`). | Owner decides on the author lines. Remove the leftovers. | No if edits stay inside comments (section 3) |
| F12 | note | `README.md`, `test/README.md`, `.devcontainer/Dockerfile` | `README.md` is byte-identical to the TT template ("Edit this README and explain your design"). `test/README.md` is template text. The devcontainer pins `librelane==2.4.2`. No TT action reads any of them. | `cmp` against `TinyTapeout/ttgf-verilog-template` at `e0d770f2`. | Remove. | No |
| F13 | note | `test/requirements.txt:3`, `docs.yaml:17`, `info.yaml:5,7` | `numpy` is unpinned. The docs job passes no `pdk`, so it uses the action default `sky130A`; this matches the upstream template and the check passes with either. `language` says "Verilog" with one `.sv` source, and `discord` is empty. | `tt_tool.py --check-docs` passes with `--pdk gf180mcuD` and with `--pdk sky130A`. | None needed. | No |

Local replays behind F1, all at HEAD:
- **Gate-level test job:** the action's steps on the signed-off netlist pass (TESTS=4 PASS=3 SKIP=1; cocotb 2.1.0, iverilog 13.0, PDK `54435919`).
- **Test workflow:** steps 3 to 7 all return 0 in an Ubuntu 24.04 container (Python 3.11.18, iverilog 12.0, Verilator 5.020).
- **Regression driver:** the six suites of `pd_flow/scripts/regress.sh` return 0, run from a private copy.
- **Docs check:** `tt_tool.py --check-docs` passes. I could not run the PDF step (no pandoc or typst here); `/Users/samuelzhang/ttharden/doc_pdf/datasheet.pdf` (4 pages) is an existing build from the same `docs/info.md`.
- **Post-harden steps of the action:** `--print-warnings`, `--print-stats`, `--print-cell-category`, `--create-tt-submission` and `--create-png` return 0 on the signed-off outputs.

## 2. Keep/remove manifest

The lists are in `/Users/samuelzhang/ttharden/aud_a_tools/keep.txt` (85) and `remove.txt` (103).

| Entry | Decision | Consumed by | Reason |
|---|---|---|---|
| `info.yaml` | keep | TT harden, docs action, precheck (through the artifact) | Manifest |
| `LICENSE` | keep | Uploaded into the `tt_submission` artifact | Apache-2.0, identical to the template |
| `.github/workflows/gds.yaml`, `docs.yaml` | keep unchanged | TT harden, precheck, gate-level test, viewer, docs | Byte-identical to the upstream template |
| `.github/workflows/test.yaml` | keep, drop lines 50-52 | Test workflow | F4 |
| `.github/workflows/fpga.yaml` | keep (optional) | Nothing on push (`branches: none`) | Template file; removing it is equally safe |
| `.gitignore` | keep, cut lines 22-76 | git | Lines 1-21 cover everything TT's actions write |
| `docs/info.md` | **keep** | TT docs action, datasheet | Conflicts with "remove every doc": `tt/project_checks.py` fails with "Missing docs/info.md file" |
| `docs/` other 10 pages | remove | Nothing (published in the artifact) | F6 |
| `src/project.v`, `attention_controller.sv`, `mac_unit.v`, `ripple_add.v`, `max_reg.v`, `exp_lut.v`, `divider.v` | keep | TT harden, test workflow | The design |
| `src/config.json`, `w1_pnr.sdc`, `w1_signoff.sdc`, `pnr_exclude_md.cells` | keep | TT harden | Flow inputs. `w1_signoff.sdc` is byte-identical to LibreLane 3.0.14 `base.sdc`, and `w1_pnr.sdc` starts with it. All 33 `set_load` nets exist in the synthesized netlist. |
| `src/klayout_drc/**` (49) | keep unchanged | TT harden (in-flow DRC) | The runset checks the deck against `deck.sha256` at run time |
| `src/custom_mult.sv`, `gate_adder.v`, `Memaccess/*` | remove | Nothing in the design | F5 |
| `test/Makefile`, `tb.v`, `requirements.txt`, `top/test_top_qspi.py` | keep | Gate-level test, test workflow | |
| `test/blocks/*` (4), `controller/*` (2), `divider/*` (2), `rtl_sim.py` | keep | Test workflow | |
| `test/top/run.py` | keep | Nothing in CI | Driver for `--outputs` and `--netlist` runs |
| `test/spi_byte/*` (5) | remove | Test workflow step 7 only | Tests the removed `Memaccess` files |
| `test/README.md`, `test/tb.gtkw` | remove | Nothing | Template leftovers |
| `python/src/attention_model.py` | keep | Gate-level test, test workflow (`test/Makefile:44` PYTHONPATH) | Reference model |
| `python/test_attention_model.py` | keep | Nothing in CI | Tests the model |
| `python/smollm_extract.py` | keep (optional) | Nothing in CI | Produces the input of the skipped `real_smollm_head` test |
| `python/smollm_compare.py`, `smollm_e2e.py`, `accuracy_report.py`, `accuracy_report.md` | remove | Nothing | Old INT4 studies; `smollm_e2e.py` reads `docs/*.md` as its test text |
| `README.md` | remove | Nothing | F12. The owner may prefer a short replacement. |
| `.gitmodules` and gitlink `pdk/gf180mcu-pdk` | remove together | Nothing | F3 |
| `scripts/*` (4), `benchmarks/*` (1) | remove | Nothing | Pre-LibreLane area scripts; they need the submodule or `Memaccess` |
| `.agents/*` (8), `codex-reference/*` (52), `INTEGRATION_LOG.md`, `pyrightconfig.json`, `.devcontainer/*` (3), `.vscode/*` (2) | remove | Nothing | Tool and editor leftovers, a doc |
| `pd_flow/` | other auditor | Nothing in TT's actions or the test workflow | My clean candidate builds and tests without it |

Grep that nothing kept depends on a removed item, run on a tree holding only the kept files: `bash /Users/samuelzhang/ttharden/aud_a_tools/refgrep.sh /Users/samuelzhang/ttharden/aud_a_3`. It is a `grep -rn -E` over every removed directory name and file basename plus `pd_flow`, `chip_flow_area`, `submodule` and `docs/`. I also checked Python imports, `include` and `$fopen` lines, and the source lists in the Makefiles and test drivers; all resolve to kept files.

Kept files that reference something removed:
- **Functional (must be edited):** `.github/workflows/test.yaml:51`.
- **Harmless without the submodule:** `submodules: recursive` in the four workflows. TT's own templates carry the line with no submodule.
- **Comments only:**
  - `src/project.v:3` (`docs/pin-protocol.md`)
  - `src/exp_lut.v:24` and `python/src/attention_model.py:17` (`python/smollm_compare.py`)
  - `src/pnr_exclude_md.cells:1` (`chip_flow_area/min_drive`)
  - `src/w1_pnr.sdc:82-83` (two `pd_flow` plan files)
  - `src/config.json:29,35,38,46,57,63,95,105,106,125,127,128` (`pd_flow` and `chip_flow_area` paths)
  - `docs/info.md:4-5` (`pd_flow/postsignoff/docs/SOURCES.md`, "older pages in docs/")
  - `test/top/test_top_qspi.py:253-254` (`pd_flow/postsignoff/gl_test`)
  - `.gitignore:22-76` (`pd_flow` patterns)

Validation of the manifest:
- **Tree.** `/Users/samuelzhang/ttharden/aud_a_4` is HEAD with the remove list, `pd_flow/` and `pdk/` deleted and the edits of `/Users/samuelzhang/ttharden/aud_a_tools/apply_clean.py` applied.
- **Flow config.** Its `config_merged.json` sha256 is `16f3a7aa…`, and `--check-docs` passes.
- **Build.** A full harden (arm64, 4 threads, rc=0) gives timestamp-free hash `2b6f65fe97a2d3d605ad4be2b0fad8c562ce16c7e7589f6fba4c4ea06cb043bf`. The synthesis netlist, final DEF, LEF and powered netlist are byte-identical to the signed-off arm64 build; the SPEF differs only in its `*DATE` line.
- **Tests.** The test-workflow steps and the model pytest return 0.
- **Not done.** I did not build it on amd64.

## 3. Cleanup candidates inside kept files

**(a) Not an input to build or tests**
- `.gitignore:22-76`: delete if `pd_flow/` goes.
- `docs/info.md:1-6`: the HTML comment cites a `pd_flow` file and other pages. It is an input to TT's docs job only, so re-run `tt_tool.py --check-docs`. The comment does not reach the datasheet.

**(b) Input to the build**
- `src/config.json`: 87 `"//"` comment lines. Besides the 12 that cite paths, lines 39, 42, 66, 97, 100, 102, 107-112 and 117-118 cite decision or trial identifiers that mean nothing without `pd_flow/`. These cannot alter the build: `tt/project.py` drops the `"//"` key before merging. Proof: `tt_tool.py --create-user-config --pdk gf180mcuD`, then `shasum -a 256 src/config_merged.json` must print `16f3a7aa0ac1f64933d8181138f0851381298ff630c57e831c1c0a8f6628d7ae`.
- RTL comments:
  - `src/project.v:3`: point it to `docs/info.md`, whose lines 65-84 hold the timing rules.
  - `src/exp_lut.v:24`: drop the path.
  - `src/max_reg.v:15` "(from score_mac)" and `src/ripple_add.v:2` "Shared by accum and score_mac.": stale module names. The adder is instantiated twice in `src/mac_unit.v:45,48`.
  - `src/max_reg.v:2`, `src/exp_lut.v:2`: author line (owner's decision).
- `src/pnr_exclude_md.cells:1`: LibreLane's `process_list_file` skips lines starting with `#`.
- `src/w1_pnr.sdc:82-83`: Tcl comments.
- **Can these alter synthesis or place-and-route?** Not in what I measured. The rebuild in section 2 included all of them except the author lines. A second probe added or deleted comment lines in all 7 RTL files (line shifts of -5 to +1), and the synthesized netlist stayed at sha256 `4beb51264943428dde01dfa8e54e00cd86cb353960e594f5820bf09b0b5e890c`. That netlist carries no source locations.
- **Rules for the edits.** Touch whole comment lines only. Do not add `synopsys` or `verilator` pragma comments, and leave the lint pragmas at `attention_controller.sv:70`. Leave every non-comment character, the `set_load` lines and `src/klayout_drc/` alone.
- **Proof for the real edit.**
  1. About 5 seconds: `mkdir -p runs/wokwi && python -m librelane --pdk-root "$PDK_ROOT" --docker-no-tty --dockerized --pdk gf180mcuD --run-tag wokwi --force-run-dir runs/wokwi --to Yosys.Synthesis src/config_merged.json`, then compare the sha256 of `runs/wokwi/06-yosys-synthesis/tt_um_attention_head_gf.nl.v`.
  2. Acceptance: a full rebuild on both architectures with hash `2b6f65fe…`.

**(c) Input to tests only**
- `.github/workflows/test.yaml:50-52`: required (F4).
- `test/top/test_top_qspi.py:253-254`: cites `pd_flow`.
- `python/src/attention_model.py`:
  - line 17 cites a removed script
  - line 155 has a placeholder docstring (`_summary_`)
  - lines 193 and 252 say "(0 = the chip)" for `score_shift`, which the host sets from 0 to 15
  - lines 245, 250 and 302 say V width 2, but `OUTPUTS` is 8
  - lines 180, 263 and 280 are joke text, including the assert message "womp womp"
  - line 346 is the assistant credit
- `python/test_attention_model.py:50`: says "lut_res = 2 is what exp_lut.v stores"; `src/exp_lut.v:81-106` stores the 25-entry table of `exp_table(4)`.
- `test/tb.v:4-5`: template comment naming `test.py`.
- Proof: re-run the test steps (`/Users/samuelzhang/ttharden/aud_a_tools/ci_steps_clean.sh`) and the gate-level steps.

## 4. Where the final GDS should live

- **TT does not consume a committed GDS in this flow.** It takes the `tt_submission` artifact that the `gds` workflow builds from the pushed commit. A committed copy is a reference to compare CI against.
- **Put it at `gds/tt_um_attention_head_gf.gds`, with the LEF at `lef/tt_um_attention_head_gf.lef`.** These are the paths TT's custom-GDS templates use (`TinyTapeout/ttgf-analog-template`, `.github/workflows/gds.yaml`). No TT action or tool reads either directory in the digital flow.
- **Avoid these locations:**
  - `runs/` and `tt_submission/`: git-ignored, and the tools delete them before writing.
  - `src/` and `docs/`: uploaded wholesale into TT's artifacts.
  - `test/`: the gate-level job writes `test/gate_level_netlist.v` and runs `make clean`.
  - `/tt/` and `/build/`: git-ignored; CI checks the tools out into `tt/`.
- **`.gitignore` details.** The `runs` and `tt_submission` rules are unanchored, so no folder anywhere may use those names. There is no rule for `*.gds`, so a plain `git add` works.
- **Which bytes.** Use the amd64 evidence build (`/Users/samuelzhang/ttharden/orch_7026faf_amd64/runs/wokwi/final/gds/tt_um_attention_head_gf.gds`, 2,149,668 bytes, sha256 `f3ebf332…11e7`) or the acceptance rebuild of the clean commit. CI's file will differ in raw sha256 (timestamps) and must match in the timestamp-free hash.
- **Companions a TT submission folder carries** (`create_tt_submission` in `tt/project.py`):

| File | Size | Commit it? |
|---|---|---|
| `<top>.gds` | 2.1 MB | Yes |
| `<top>.lef` | 15 kB | Yes |
| `pdk.json`, `commit_id.json` | under 1 kB | Yes, small provenance; a local `commit_id.json` has `workflow_url: null` |
| `<top>.v` (powered netlist) | 427 kB | Optional; lets the gate-level test run without a rebuild |
| `stats/metrics.csv`, `stats/synthesis-stats.txt` | 18 kB | Optional |
| `<top>.{nom,min,max}.spef` | 4.4 MB | No, CI regenerates them |
| `<top>.oas` | 113 kB | No, CI regenerates it |
| `resolved.json` | 310 kB | No: a local one has 496 lines with `/Users/<name>/…` paths |

- **Hash tool.** `pd_flow/postsignoff/flow_gate/scripts/gds_notime_sha.py` (27 lines) leaves with `pd_flow/`. Carry it next to the GDS or record both hashes in a text file.

## 5. Coverage and what I could not determine

**Read in full:** `info.yaml`, the four workflows, `.gitignore`, `.gitmodules`, the 7 design files, `src/w1_pnr.sdc`, `src/w1_signoff.sdc`, `src/pnr_exclude_md.cells`, `src/klayout_drc/tt_precheck_drc.rb`, `docs/info.md`, all of `test/`, `python/src/attention_model.py`, `python/test_attention_model.py`, the three `smollm_*.py` scripts, `scripts/gf180_one_tile.py`, TT's `tt/project.py`, and the `action.yml` files of the gds, precheck, gl_test, docs, viewer and custom_gds actions.

**Sampled:**
- `src/config.json`: comments and keys read; the placements checked by count, by name against the netlists, and through the merged-config hash.
- DRC deck: by hash only.
- The other 10 docs: first lines.
- `python/accuracy_report.*`, `scripts/*.tcl`, `benchmarks/`, `.agents/` (front matter), `codex-reference/` (file list and one report), `INTEGRATION_LOG.md` (headings).
- `README.md`, `LICENSE`, `.devcontainer`, `.vscode`: compared byte for byte with the template.

**Not looked at:** `pd_flow/`, except four scripts I used and one plan passage about CI history. Other branches. Numbers quoted in `src/config.json` comments were not re-derived. I did not run `pd_flow/scripts/tt_precheck.sh`, because it writes outside my directories.

**Flow runs used:** one full harden (arm64, 4 threads, 1 min 45 s) and one synthesis-only run (4.5 s). One further invocation exited on a usage error before any step ran.

**Could not determine:**
1. Whether GitHub CI will be green for this design (F1). The plan's statement that the earlier `docs` and `test` workflows failed is from `pd_flow/POSTSIGNOFF_PLAN.md:52-58`; I confirmed only the `gl_test` failure from the downloaded artifact.
2. Which branch or run the TT portal uses. The public guide only says to paste the repository URL and press "Submit a new revision". Check that the commit the portal shows is the clean-branch commit.
3. Whether the Pages environment lets a new branch name deploy (the `viewer` job). The plan says `viewer` passed on `physical-design`.
4. Whether "Jinyuan Zhao" is one of the three listed authors under another name.
5. Whether TT moves the tag or the tools before the push (F2).
6. Whether the PDF step of the docs job passes in CI.
7. The clean candidate's hash on amd64.

Sources for TT's public rules: [submit your design](https://tinytapeout.com/guides/advanced-workshop/submit-your-design/), [FAQ](https://tinytapeout.com/faq/).
