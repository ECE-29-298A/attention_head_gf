"""Text edits for the submission branch. usage: edits.py <worktree> <stage: a|b>
Applied to physical-design at 25c9e22f after the removals (git rm of pd_flow/, the submodule and the files
listed in the first commit of the branch): stage a belongs to that first commit, stage b is the second one.
a: consequences of the removals (the test workflow step whose files are gone; .gitignore rules for removed folders)
b: comments that cite removed material. Whole comment lines only; no other character of a build input changes.
Every replacement asserts that its old text occurs exactly once."""
import pathlib, sys
tree = pathlib.Path(sys.argv[1]); stage = sys.argv[2]

def sub(rel, old, new):
    p = tree / rel; s = p.read_text()
    assert s.count(old) == 1, (rel, s.count(old), old[:60])
    p.write_text(s.replace(old, new))

if stage == "a":
    sub(".github/workflows/test.yaml",
        "      - name: Run QSPI and OSPI byte engine tests\n        run: make -C test/spi_byte test lint\n\n", "")
    p = tree / ".gitignore"; lines = p.read_text().split("\n")
    i = lines.index("# Workflow: Tiny Tapeout support tools copied from the reference project")
    assert lines[i + 1] == "/tt/" and lines[i - 1] == "/build/", lines[i - 1:i + 2]
    assert all(("pd_flow" in l) or l.startswith("#") or l == "" for l in lines[i + 2:]), "unexpected rule after /tt/"
    p.write_text("\n".join(lines[:i] + ["# Tiny Tapeout support tools (the TT GitHub action and local builds check them out here)", "/tt/"]) + "\n")

if stage == "b":
    # RTL: comment lines only, line count unchanged
    sub("src/project.v", "// docs/pin-protocol.md has the host timing rules.\n", "// docs/info.md has the host timing rules.\n")
    sub("src/exp_lut.v", "source on real SmolLM attention: see python/smollm_compare.py.)\n", "source on real SmolLM attention.)\n")
    sub("src/max_reg.v", "Every time we finished a score (from score_mac), max_reg", "Every time we finished a score (from mac_unit), max_reg")
    sub("src/ripple_add.v", "/*\nShared by accum and score_mac.\n*/\n", "/*\nUsed twice in mac_unit: the shared score/accumulate adder and the L adder.\n*/\n")
    # P&R inputs: '#' comment lines only
    sub("src/pnr_exclude_md.cells", "# PDK drc_exclude.cells without mux2_1 (chip_flow_area/min_drive)\n", "# PDK drc_exclude.cells without mux2_1\n")
    sub("src/w1_pnr.sdc",
        "# ---- P&R only (W1, pd_flow/postsignoff/waived/plan/PLAN_round2.txt and\n"
        "# pd_flow/postsignoff/waived/plan/PLAN_round3.txt). Everything above is LibreLane 3.0.14 scripts/base.sdc byte for byte.\n",
        "# ---- P&R only.\n"
        "# Everything above is LibreLane 3.0.14 scripts/base.sdc byte for byte.\n")
    # config.json: values of "//" keys only (tt/project.py drops them before the merge)
    C = lambda t: '  "//": "' + t + '",\n'
    cfg = [
     (C("16 (chip_flow_area/cap_zero F3, user decision D13; F3 also set a 300 um repair wire length, which W3")
      + C("below turns off): zero max-cap violations at signoff. At 20 the post-GPL split buffers on mux-select")
      + C("nets exceed 0.2 pF. +144.9 um2."),
      C("16: zero max-cap violations at signoff. At 20 the post-GPL split buffers on mux-select")
      + C("nets exceed 0.2 pF. +144.9 um2.")),
     (C("Slew 0% (chip_flow_area h2): repair to the limit itself; -369 um2 of driver upsizing. Cap 10%: no area effect."),
      C("Slew 0%: repair to the limit itself; -369 um2 of driver upsizing. Cap 10%: no area effect.")),
     (C("No wire-length repair (0 = off; W3, pd_flow/postsignoff/waived/plan/PLAN_round3.txt). It was 300 um")
      + C("(cap_zero F3, D13): below the resizer's own threshold, so every harden printed RSZ-0065. Without it max")
      + C("cap and max slew are 0 at all 9 corners with this layout, but the max-cap margin is small: net24")
      + C("(fanout24/Z, buf_3) carries 0.1955 of 0.2 pF at max_ss (4.5 fF margin). The same buffer violated")
      + C("(0.2043 pF) in trial t36, where only this limit was removed from the previous config."),
      C("No wire-length repair (0 = off). It was 300 um, which is below the resizer's own threshold, so every")
      + C("harden printed RSZ-0065. Without it max cap and max slew are 0 at all 9 corners with this layout,")
      + C("but the max-cap margin is small: net24 (fanout24/Z, buf_3) carries 0.1955 of 0.2 pF at max_ss")
      + C("(4.5 fF margin). The same buffer violated (0.2043 pF) in a trial that only removed this limit from")
      + C("the previous config.")),
     (C("Repair/CTS dont-use (chip_flow_area h2). Fanout repair inserts the weakest buffer in the library:"),
      C("Repair/CTS dont-use. Fanout repair inserts the weakest buffer in the library:")),
     (C("mux2_1 allowed (chip_flow_area/min_drive x0). The PDK file this replaces (drc_exclude.cells) bans mux2_1"),
      C("mux2_1 allowed. The PDK file this replaces (drc_exclude.cells) bans mux2_1")),
     (C("Clock tree (chip_flow_area h2): clkbuf_4 sink buffers in clusters of <= 16 sinks, clkbuf_8 root,"),
      C("Clock tree: clkbuf_4 sink buffers in clusters of <= 16 sinks, clkbuf_8 root,")),
     (C("(MAX_FANOUT_CONSTRAINT): 314 sinks in 20 clusters, 23 clock buffers. h2 had fanout 20: 17 clusters of <= 20."),
      C("(MAX_FANOUT_CONSTRAINT): 314 sinks in 20 clusters, 23 clock buffers.")),
     (C("KLAYOUT_DRC_RUNSET - Tiny Tapeout's KLayout DRC as a flow step (user request; RUN_KLAYOUT_DRC 1 below)."),
      C("KLAYOUT_DRC_RUNSET - Tiny Tapeout's KLayout DRC as a flow step (RUN_KLAYOUT_DRC is 1 below).")),
     (C("Signoff checkers (pd_flow/postsignoff/flow_gate). A violation fails the harden only at the corners"),
      C("Signoff checkers. A violation fails the harden only at the corners")),
     (C("Max cap: the LibreLane default lists no corner (warn only). * fails on any corner (D13: max cap 0)."),
      C("Max cap: the LibreLane default lists no corner (warn only). * fails on any corner.")),
     (C("any of the 9 corners (D6: setup WNS >= 0 everywhere). Hold already defaults to * (all corners, D6)."),
      C("any of the 9 corners. Hold already defaults to * (all corners).")),
     (C("Max slew: * fails on any of the 9 corners (W1: no max-slew violation at signoff; was waived, D15)."),
      C("Max slew: * fails on any of the 9 corners (no max-slew violation at signoff).")),
     (C("W1 slow-corner max slew (pd_flow/postsignoff/waived/plan/PLAN_round2.txt and")
      + C("pd_flow/postsignoff/waived/plan/PLAN_round3.txt). The P&R estimate of wire cap is about 1/3 of the")
      + C("signoff (OpenRCX) value, so repair left nets over 3.0 ns at the ss corners (D15). PNR_SDC_FILE ="),
      C("Slow-corner max slew. The P&R estimate of wire cap is about 1/3 of the")
      + C("signoff (OpenRCX) value, so repair left nets over 3.0 ns at the ss corners. PNR_SDC_FILE =")),
     (C("include the set_loads (+1.1 to +1.7 % on t37; power__total comes from STAPostPNR, unchanged)."),
      C("include the set_loads (+1.1 to +1.7 % on a trial layout; power__total comes from STAPostPNR, unchanged).")),
     (C("W1 placement, 1351 instances: every standard cell of the RepairDesignPostGPL netlist at a legal site. It")
      + C("is the 17808ff harden's post-CTS placement, with the cells that step resized or added re-legalized at"),
      C("Placement, 1351 instances: every standard cell of the RepairDesignPostGPL netlist at a legal site. It")
      + C("is the previous layout's post-CTS placement, with the cells that step resized or added re-legalized at")),
     (C("position and detailed placement legalizes it, so another layout would ship. The gate's completeness")
      + C("check (pd_flow/postsignoff/waived/scripts/vtools_r3/check_mgp_handoff.py, P2) is what catches that.")
      + C("After any change that reaches synthesis or step 32, the set_loads above are invalid as well as this")
      + C("dictionary: re-fit both. Generator: pd_flow/postsignoff/waived/scripts/tetris/freeze.py with")
      + C("pd_flow/postsignoff/waived/placements/fz_r3d/freeze_args.json."),
      C("position and detailed placement legalizes it, so another layout would ship. No flow step catches")
      + C("that. Check a build against gds/tt_um_attention_head_gf.gds with gds/gds_notime_sha.py: the hash")
      + C("without timestamps must be 2b6f65fe97a2d3d605ad4be2b0fad8c562ce16c7e7589f6fba4c4ea06cb043bf.")
      + C("After any change that reaches synthesis or RepairDesignPostGPL, the set_loads above are invalid as")
      + C("well as this dictionary: both must be re-fitted. The generator, the fitting record and the")
      + C("verification record are on the physical-design branch (pd_flow/postsignoff/waived*/).")),
    ]
    for old, new in cfg: sub("src/config.json", old, new)
    # docs page header (an HTML comment; TT's docs job reads the page)
    sub("docs/info.md",
        "src/, info.yaml, test/top/test_top_qspi.py or python/src/attention_model.py in\n"
        "pd_flow/postsignoff/docs/SOURCES.md. Where older pages in docs/ disagree, the\n"
        "RTL in src/ is correct.\n",
        "src/, info.yaml, test/top/test_top_qspi.py or python/src/attention_model.py.\n"
        "Where this page and the RTL in src/ disagree, the RTL is correct.\n")
    # tests and model: docstring text only
    sub("test/top/test_top_qspi.py",
        "formal proof of src/, carried to the shipped netlist by the chip EQY; pd_flow/postsignoff/\n    gl_test). The value goes",
        "formal proof of src/, carried to the shipped netlist by an equivalence check). The value\n    goes")
    sub("python/src/attention_model.py", "Accuracy fixes, measured on SmolLM by python/smollm_compare.py:\n", "Accuracy fixes, measured on SmolLM:\n")
print("stage", stage, "applied")
