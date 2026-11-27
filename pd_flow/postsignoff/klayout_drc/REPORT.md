# In-flow KLayout DRC, enabled and matched to Tiny Tapeout's precheck (phase 1, agent G)

User request (2026-11-27): "also please fix the klayout DRC to be enabled and match tiny tapeout".
The agent could not write this file (harness restriction). The text between the rules is its hand-back,
saved unchanged; `FILES.txt` indexes its evidence. The orchestrator's verification follows.

---
**1. How the step works and what I did.** In LibreLane 3.0.14, KLayout.DRC for gf180mcu runs `klayout -b -zz -r $KLAYOUT_DRC_RUNSET -rd input/topcell/report/thr`. It counts the report's items as `klayout__drc_error__count`, and Checker.KLayoutDRC raises a deferred error when that is non-zero. pdk_compat deletes the gf180 runset (PDK 54435919 points at a file that does not exist). So flipping RUN_KLAYOUT_DRC alone would skip the step with a warning and still pass. TT's deck also crashes in the image as it stands: its logger calls `pmap`, which neither the arm64 nor the amd64 image has.

The fix is a wrapper runset, `src/klayout_drc/tt_precheck_drc.rb`. It checks the vendored deck against a sha256 manifest, then runs TT's two precheck commands word for word as separate processes: `decks=all,-density,-antenna`, then `decks=antenna`, both with gf180mcuD, deep, threads=1. It supplies a stand-in `pmap` (reports peak memory, only feeds the deck's log), keeps both reports under TT's names and merges them into LibreLane's report. A tampered or extra deck file, a deck option passed in, a missing GDS or a wrong top cell each exit 1 (tested).

**2. The patch.** `pd_flow/postsignoff/klayout_drc/klayout_drc.patch` (sha256 bb0de011…) passes `git apply --check` at the repo root. It applies before or after flow_gate's config.patch with the same result.
- **config.json:** after LINTER_INCLUDE_PDK_MODELS, 5 comment lines plus `"KLAYOUT_DRC_RUNSET": "dir::klayout_drc/tt_precheck_drc.rb"` and `"KLAYOUT_DRC_THREADS": 1` (only labels the log). Below the do-not-change line, only `RUN_KLAYOUT_DRC` changes, 0 to 1.
- **New files:** `src/klayout_drc/` with the wrapper, `deck.sha256` and `deck/`: 47 unmodified files (357 KB, Apache-2.0, the repo's licence) from open_pdks e8daeda, the version tt-gds-action@ttgf26c pins.
- **Keeping it identical:** `verify_deck.sh [--online]` checks the manifest, a local e8daeda copy and TT's current pins. All pass today.

**3. Evidence** (index in `FILES.txt`):
- **Clean case:** 0 violations. The 739 main and 24 antenna category lists diff empty against `tt_precheck.sh` on the same GDS, the shipped precheck and CI precheck run 45930433662. The 961-line list of executed rules is identical to CI's.
- **Negative control:** the shipped GDS plus 7 shapes outside the die. The in-flow step reports M1.2a, M2.1, PL.1_LV, DF.14_LV and ANT.1. Category, cell, geometry and values match TT precheck's markers exactly; the flow fails with exit 2. It ran as a LibreLane partial run in scratch mirrors (initial state from the Magic.DRC step, GDS swapped for the negative-control file, `--from KLayout.DRC --to Checker.KLayoutDRC`). The shipped run was only read.
- **CI viability:** a clean clone of 4f61220 plus the patch, no submodules, in a container that sees only the checkout and ciel 54435919 (read-only), no network, no home directory. The harden completed twice with the check active, and nothing outside the checkout is referenced. In CI's amd64 image (emulated), the clean GDS gives 0 and the negative control gives the same 5 markers.
- **Layout unchanged:** in 3 patched hardens, nl, pnl, def and odb are byte-identical to the shipped run, and the GDS differs only in timestamps. The 312 existing metrics are unchanged; the new `klayout__drc_error__count` is 0. TT precheck passes 12/12 and signoff_gate 11/11.
- **Cost:** +36.5 s per harden locally on arm64 (59.2 to 95.7 s); expect about 45 s in CI. The step's container memory peak is 742 MiB, below the harden's existing 1043 MiB peak.

**4. Remaining differences from TT:**
- **Versions:** the image has KLayout 0.30.7 and Ruby 3.3.10; TT's CI uses 0.30.8 and 3.4.9. This deck does not use what 0.30.8 added, and results are identical here.
- **Reporting:** the flow reports one summed count instead of two separate checks; both per-check reports are kept. The pmap stand-in changes only log text.
- **Scope:** TT's other 10 precheck checks are not in the flow.
- **Drift:** if TT changes its pinned PDK or `precheck.py`, `verify_deck.sh --online` flags it.

**5. Decisions for you:**
- **Deck in `src/`:** accept vendoring it there. Nothing in the flow PDK or the submodule can replace it.
- **RUN_KLAYOUT_XOR:** I left it at 0. It is below the line, so it needs your OK; enabling it would pass today (0 differences on 22 layers, +2 s).
- **signoff_gate.py:** once this patch is applied, flow_gate could add `('klayout-drc', ['klayout__drc_error__count'])` to its zero-metric checks. Runs built before the patch would then fail it, because they lack the metric.

**Notes:**
- No REPORT.md: the harness blocks .md files. `FILES.txt` indexes the evidence.
- I started two sub-second `klayout -v` containers without the docker ps check; none were running at the time.
- `docker info` now reports 43 GiB and 10 CPUs, not 7.65 GiB.

---
## Orchestrator verification (2026-11-27)
- **Patch contents.** Applied to a clean copy of HEAD's `src/`: `config.json` gains comments,
  `KLAYOUT_DRC_RUNSET` and `KLAYOUT_DRC_THREADS` above the do-not-change line, and `RUN_KLAYOUT_DRC` goes
  0 to 1 below it (the change the user asked for). 49 files are added under `src/klayout_drc/`.
- **Deck is TT's.** All 47 vendored files are byte-identical to
  `~/ttharden/md_pdk_tt/.../e8daeda.../gf180mcuD/libs.tech/klayout/tech/drc` (own `cmp` loop; file lists
  equal apart from `README.md` and `testing/`); the manifest verifies; all 47 carry the Apache-2.0 header,
  the repo's licence.
- **Commands are TT's.** `tt/precheck/precheck.py` (tt-support-tools 21568ef, lines 141-170) runs
  `klayout -b -r gf180mcu.drc -rd input -rd topcell -rd variant=gf180mcuD -rd run_mode=deep -rd threads=1
  -rd decks -rd report`, once with `all,-density,-antenna` and once with `antenna`. The wrapper builds the
  same argument list in the same order (`tt_precheck_drc.rb:82-84`, read in full).
- **LibreLane side.** `steps/klayout.py:630-690` (image copy): for gf180mcu the step warns and skips when
  `KLAYOUT_DRC_RUNSET` is unset, otherwise runs `klayout -b -zz -r <runset> -rd input/topcell/report`.
  `Checker.KLayoutDRC` reads `klayout__drc_error__count`; `ERROR_ON_KLAYOUT_DRC` defaults to true.
- **Clean case.** In `~/ttharden/kdrc_ci2` (clean clone + patch, restricted container): step 63 ran, 47 deck
  files verified, 739 + 24 categories, 767 rules executed, 0 violations, "Check for KLayout DRC errors
  clear", "Flow complete". Own XML comparison: the in-flow reports have the same category lists, in the same
  order, as the shipped TT precheck reports (739 and 24), 0 items.
- **Layout unchanged.** `kdrc_ci2` against the shipped run: `nl`, `pnl`, DEF and ODB sha256 equal; the
  timestamp-zeroed GDS hash is `8bfc0042...` for both; the only metric that differs is the new
  `klayout__drc_error__count` (0).
- **Negative control.** Logs show "5 KLayout DRC errors found", deferred, exit 2 on arm64 and on the emulated
  amd64 image; the five markers (ANT.1, DF.14_LV, M1.2a, M2.1, PL.1_LV) are identical on both.
- **Failure paths.** Tampered deck, extra rule deck, a deck option passed in, a missing GDS and a wrong top
  cell each exit 1 without writing a report (`failpaths/summary.txt`).

Decisions taken by the orchestrator:
- The deck is vendored in `src/klayout_drc/` as proposed: CI's `gds` job installs only PDK 54435919, whose
  deck is not the one TT's precheck runs, so the flow must carry the deck itself.
- `RUN_KLAYOUT_XOR` stays 0; the user asked for the DRC only.
- `pd_flow/scripts/signoff_gate.py` gets a mandatory `klayout-drc` check on `klayout__drc_error__count`.
