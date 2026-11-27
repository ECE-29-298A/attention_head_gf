# KLayout DRC audit of the final-candidate GDS

Date: 2026-11-26. Branch: `physical-design`. User decision D14. Nothing in `src/`, `tt/`, the PDK or the flow was changed.
The audit agent ran at effort medium. The orchestrator then recounted every `.lyrdb` and checked the GDS hash.

## Verdict: CLEAN

| Deck | Candidate | Baseline |
|---|---|---|
| TT precheck "KLayout GF180MCU DRC" (`decks=all,-density,-antenna`) | **0** | 0 |
| TT precheck "Antenna check" (`decks=antenna`) | **0** | 0 |
| Installed-PDK classic deck, main (FEOL, BEOL, offgrid, connectivity) | **0** | 0 |
| Installed-PDK classic deck, antenna | **0** | 0 |
| Full `tt/precheck/precheck.py --tech gf180mcuD` | **PASS, all 12 checks** | – |
| Density (not run by TT's precheck) | 5 whole-die markers | the same 5 |

## Targets
- **Candidate:** `/Users/samuelzhang/ttharden/wc_cap_f/runs/wokwi/final/gds/tt_um_attention_head_gf.gds`
  - divider c06, mac c09, controller a11, F1 + F2 + F3; 43,295.9 µm²
  - sha256 `bf110345a2ba588c21e56d4d44c8d96cefd77f70951b6f216b178e00957af773`
- **Baseline:** `pd_flow/baseline/harden/gds/tt_um_attention_head_gf.gds`
  - sha256 `a03942cfd218d8fc622c96645ed56b2b430c1a3d75e60181b2bb70bdf21e884e`, matching `SHA256SUMS`
- **Negative controls:** `negctl_tiny.gds` and `negctl_chip.gds`; hashes in `summaries/gds.sha256`

**This audit applies to the wc_cap_f GDS.** Under D14 it is **rerun on the final signoff GDS** after the assembly and
placement replay.

## Decks and commands

**A. The TT precheck deck (what TT runs)**
- The deck is `gf180mcu.drc` from open_pdks `e8daeda73ca8f5814dbc0b11d1d05802251a3750`. That is the PDK that
  tt-gds-action@ttgf26c installs; a read-only copy is in `/Users/samuelzhang/ttharden/md_pdk_tt`.
- KLayout 0.30.7 in `ghcr.io/librelane/librelane:3.0.14`. The deck needs Ruby 3 or later, and the host KLayout embeds
  Ruby 2.6.
- The command is exactly what `tt/precheck/precheck.py` (`klayout_gf180mcuD_rule_deck`) runs; `density` was an extra
  run:
  ```
  klayout -b -r <e8daeda>/gf180mcuD/libs.tech/klayout/tech/drc/gf180mcu.drc -rd input=<gds>
    -rd topcell=tt_um_attention_head_gf -rd variant=gf180mcuD -rd run_mode=deep -rd threads=1
    -rd decks={all,-density,-antenna | antenna | density} -rd report=<x>.lyrdb
  ```
- Metal stack: the log shows MIM option B, metal_top 11K, metal_level 5LM, which is gf180mcuD.
- **Caution:** the PDK installed for the flow (`54435919`) has an older deck that ignores `variant` and `decks`. TT's
  command run against that deck would silently disable FEOL and BEOL. Always use the e8daeda deck to match TT.

**B. The installed-PDK classic deck (second opinion)**
- ciel gf180mcu `54435919abffb937387ec956209f9cf5fd2dfbee`, gf180mcuD: `gf180mcu.drc`, `rule_decks/antenna.drc` and
  `rule_decks/density.drc`.
- Host KLayout 0.30.14, with the switches `run_drc.py --variant=D` would set:
  `metal_top=11K mim_option=B metal_level=5LM feol=true beol=true offgrid=true conn_drc=true run_mode=deep thr=3`.
- `run_drc.py` itself needs docopt, which is missing, so its klayout calls were issued directly.

**C. The full precheck**
- `pd_flow/scripts/tt_precheck.sh /Users/samuelzhang/ttharden/wc_cap_f/runs/wokwi`, with output in
  `runs/precheck_full_candidate/`. All 12 checks pass: "Precheck passed".

## Evidence that the runs checked real geometry (candidate)
- **Rules executed:**
  - A main: 743 rules executed (734 distinct names) in 163 decks, 739 rule categories in the report, 33.6 s.
  - A antenna: 24 rules in 13 decks (poly2, contact, metal1 to metaltop, via1 to via5).
  - B main: 558 rules, 651 categories, 23.3 s.
  - B antenna: ANT.1, ANT.8 and ANT.16_ii (ANT.2 to ANT.12).
- **Polygons logged:** comp 6358, poly2 10628, nwell/nplus/dualgate/v5_xtor 2958, pplus 3384, contact 36297,
  metal1 29210, via1 5849, metal2 5635, via2 5183, metal3 2297, via3 1262, metal4 130, pr_bndry 2959.
- **No failures:** no error lines, and every return code is 0.

## Negative control (`scripts/make_negctl.py`)
Shapes added at x < 0, away from the design:
- Metal1 34/0: two 1 × 1 µm boxes 0.10 µm apart. Expected M1.2a (min spacing 0.23 µm).
- Metal2 36/0: one box 0.10 µm wide. Expected M2.1 (min width 0.28 µm).
- Poly2 30/0: one box 0.10 µm wide. Expected PL.1_LV (min width 0.18 µm).

| Rule | A tiny | A chip | B tiny | B chip |
|---|---|---|---|---|
| M1.2a | 1 | 1 | 1 | 1 |
| M2.1 | 1 | 1 | 1 | 1 |
| PL.1_LV | 1 | 1 | 1 | 1 |
| any other rule | 0 | 0 | 0 | 0 |

- Each marker sits exactly on its injected shape.
- The unmodified candidate gives 0 with the same command.
- No antenna negative control was built.

## Density (whole tile, 346.64 × 160.72 µm)

| Rule | Limit | Candidate | Baseline |
|---|---|---|---|
| PL.8 | ≥ 14 % | 29.02 %, pass | 28.86 %, pass |
| M1.4 | > 30 % | 37.15 %, pass | 37.42 %, pass |
| M2.4 | > 30 % | 12.08 % | 13.46 % |
| M3.4 | > 30 % | 12.96 % | 14.19 % |
| M4.4 | > 30 % | 8.58 % | 9.32 % |
| M5.4 | > 30 % | 0 % | 0 % |
| MT.3 | > 30 % | 0 % | 0 % |

## Classification
- **Real layout errors:** none.
- **Standard-cell false positives:** none; there are no cell-level markers.
- **TT-template artefacts:** none.
- **Density:** M2.4, M3.4, M4.4, M5.4 and MT.3 fail on both the candidate and the baseline.
  - They are whole-die coverage rules, and TT's precheck leaves density out on purpose: TT adds metal fill after
    precheck.
  - Metal5 is forbidden for TT gf180mcuD projects (`tt/precheck/tech_data.py`), so M5.4 and MT.3 cannot be met
    inside a tile.
  - No flow or placement fix is needed.

## Files
- `scripts/`: `run_tt_deck.sh`, `run_pdk_deck.sh`, `make_negctl.py`, `parse_lyrdb.py`, `coverage.py`
- `summaries/`: `tt_deck_summary.json`, `pdk_deck_summary.json`, `coverage.txt`, `gds.sha256`
- `runs/` (git-ignored, 4.2 MB): `tt_deck/`, `pdk_deck/`, `gds/`, `precheck_full_candidate/`
