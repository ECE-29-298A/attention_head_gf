"""Round 2: break each targeted check in memory (validator source untouched) and require that its self-test turns
BAD and no other self-test changes. Extra: (a) disable the drive rule for the REAL netlist only, to show that
ALL_OK on the shipped v2 depends on it being run there; (b) re-run the drive rule on the v1 (superseded) bundle."""
import sys, os, types, json, copy
LP = "/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/modules/max_reg/layout_plan"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
sys.path.insert(0, LP); sys.path.insert(0, LP + "/tools")
SRC = open(LP + "/validate_placement.py").read()
def load(src):
    m = types.ModuleType("vp_mut"); m.__file__ = LP + "/validate_placement.py"
    exec(compile(src, LP + "/validate_placement.py", "exec"), m.__dict__); return m
MUT = {
 "overlap": ('if (rr, k) in occ: E("geometry", f"overlap', 'if False: E("geometry", f"overlap'),
 "off-grid": ('E("geometry", f"{r[\'inst\']} off the site/row grid")', 'None'),
 "orientation vs row parity": ('if r[key] not in (native, G.mirror(native)): E(', 'if False: E('),
 "tap overlap (b_m shifted -4 sites)": ('if as_ < t1 and t0 < as_ + ww: E("tap"', 'if False: E("tap"'),
 "outside rows 1..37 (b_m shifted +16 rows)": ('E("outside_core", f"{r[\'inst\']} outside rows', 'E("geometry", f"{r[\'inst\']} outside rows'),
 "compare chain broken": ('if r0 is None or not (r1 - r0 == 1 or skip):', 'if False:'),
 "chain input moved off A1": ('if z != f"c[{i}]": E("intent"', 'if False: E("intent"'),
 "oai21 gt moved off A1": ('if ld["pins"]["A1"] != "gt":', 'if False:'),
 "slow chain cell (aoi222_1) substituted": ('if _SLEW.get(c["master"], 99) >= limit:', 'if False:'),
 "b_m instance names swapped": ('if t != "dffq_1" or not m or int(m.group(1)) != c["bit"]:', 'if False:'),
 "v1 SE: one driver on 22 SE pins": ('if fo > lim["fanout"]:', 'if False:'),
 "SE driver too weak for its load (fanout legal)": ('if tr >= tmax:', 'if False:'),
}
G = __import__("gen_placement"); cen = G.census(); ctx = G.chip_context()
man = json.load(open(os.path.join(OUT, "MANIFEST.json")))
nl_names = G.parse_netlist(os.path.normpath(os.path.join(LP, man["inputs"]["names_netlist"][0])))
base = load(SRC)
ref = {n: ok for n, ok, f in base.selftests(OUT, cen, ctx, nl_names)}
print("unmutated:", sum(ref.values()), "/", len(ref), "ok")
allgood = all(ref.values())
for case, (old, new) in MUT.items():
    assert SRC.count(old) == 1, (case, SRC.count(old))
    st = {n: (ok, f) for n, ok, f in load(SRC.replace(old, new)).selftests(OUT, cen, ctx, nl_names)}
    others = [n for n in st if n != case and st[n][0] != ref[n]]
    good = (not st[case][0]) and not others; allgood &= good
    print("%-48s -> %s others_changed=%s" % (case, "BAD (depends on its check)" if not st[case][0] else "STILL OK (not dependent)", others))
print("ALL_DEPEND" if allgood else "SOME_SELFTESTS_INDEPENDENT_OF_THEIR_CHECK")
# (b) drive rule on the v1 bundle as hardened
v1 = LP + "/superseded/v1_se22/out/a_sdff/placement.json"
if os.path.exists(v1):
    errs = []; base.drive_rule(json.load(open(v1))["cells"], json.load(open(LP + "/superseded/v1_se22/census.json")) if os.path.exists(LP + "/superseded/v1_se22/census.json") else cen,
                               lambda k, m: errs.append(f"[{k}] {m}"))
    print("v1 bundle drive rule:", errs[:3])
# (c) real-netlist path: worst nets on v2 as the validator computes them
w = base.drive_rule(json.load(open(OUT + "/a_sdff/placement.json"))["cells"], cen, lambda k, m: print("ERR", k, m))
print("v2 worst:", [(round(t, 2), n, f, c) for t, n, i, m, f, c, wu in w[:6]])
