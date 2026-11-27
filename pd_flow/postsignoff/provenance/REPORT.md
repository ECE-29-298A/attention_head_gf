# Provenance and minor items (phase 1, agent E)

Written by the orchestrator from the agent's hand-back (the harness blocked the agent from writing this
file). Items marked "checked" were re-verified by the orchestrator on 2026-11-27.

## 1. Builds recorded the wrong commit
- **Cause.** `tt/project.py:307` records the git HEAD of the directory the harden runs in. The mirror
  `~/ttharden/attention_head_gf` was cloned once at 03de4ac; later syncs copied files only, so every
  `commit_id.json` since says 03de4ac.
- **Fix.** `pd_flow/scripts/mirror_sync.sh`:
  ```
  mirror_sync.sh [--commit REV] [--allow-dirty] [--allow-protected] [--repo DIR] MIRROR_DIR
  cd MIRROR_DIR && python tt/tt_tool.py --create-user-config --pdk gf180mcuD \
                && python tt/tt_tool.py --pdk gf180mcuD --harden
  ```
  - It fetches the commit into the mirror from the repo, checks it out exactly, and removes leftovers
    except `runs/`.
  - It sets the mirror's origin to the repo's GitHub URL, copies the untracked `tt/` (with its `.git`),
    and writes `MIRROR_SYNC.txt`.
  - `--create-user-config` is required afterwards, because the clean step removes the generated
    `src/user_config.json`. The regenerated file is byte-identical to the shipped one.
  - It only reads the repo: no worktree, ref or config is added.
- **Refusals.** Protected evidence mirrors (the shipped mirror, `baseline_h0`, `fa_ref`, `md_drc`, `wc_*`)
  need `--allow-protected`. Uncommitted changes to `src/` or `info.yaml` need `--allow-dirty`, which
  writes `NOT_A_CLEAN_COMMIT.txt`. Paths with whitespace, relative paths and paths inside the repo are
  refused.
- **Test** (`test_mirror_sync.sh`, `logs/refusal_tests.log`): 32 pass, 0 fail (checked).
- **Scratch build** `~/ttharden/prov_head` from HEAD:
  - `final/commit_id.json` records 4f612203c12a16029f904ef6a5833282e92ff5d4 (checked).
  - Synthesized netlist, `nl`, `pnl` and DEF are byte-identical to the shipped run. The GDS is identical
    once its 68 timestamp records are zeroed (`logs/compare_shipped_vs_prov_head.txt`, checked).
- The shipped mirror is unchanged: GDS 12ee6427…, git HEAD 03de4ac (checked). Its `commit_id.json` files
  still say 03de4ac; they are replaced when signoff is re-run with this script.

## 2. Rule counts
- The KLayout main run executed 743 rules (734 distinct names) in 163 decks; 743 + 163 = 906 was the
  old figure. The report database has 739 categories. The antenna run executed 24 rules in 13 decks.
  The precheck log has 767 "Executing rule" lines = 743 + 24 (checked).
- Corrected: `pd_flow/REPORT.md:62`, `pd_flow/drc_klayout/REPORT.md:59`, and line 60 of the latter
  ("37 rules" was 24 + 13; fixed by the orchestrator).
- No page under `pd_flow/review_artifacts/` contains the wrong number.

## 3. Stray file
- `src/accum.v` (0 bytes, untracked, referenced nowhere) is deleted (checked).

## Notes
- One plain `git status` was run in the shipped mirror before the agent switched to
  `--no-optional-locks`. It can refresh the index timestamps but changes no file content.
- `--create-tt-submission` was not run in `prov_head`.
