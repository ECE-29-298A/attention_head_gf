#!/usr/bin/env python3
"""Tier C (diagnostic only): per-module equivalence, golden vs candidate.

For every module (with the parameter values) used in the golden's shipped
hierarchy, find the candidate module with the same base name and the same
parameter values and prove sequential equivalence of the two modules (all
ports, every cycle) from an all-zero initial state on both sides, using
`miter -equiv` + SBY `abc scorr; dc2; scorr; pdr`. Submodules are flattened into
the module under test, so a change inside a child shows up in its parents too.

Verdicts: PASS, FAIL (counterexample), UNKNOWN (no proof in time), SKIP (module
renamed/removed, parameters or ports changed). This tier never gates: it only
helps localise a Tier A/B failure. Note the weaker semantics (shared zero
initial state, no reset assumption, ports instead of pins).

usage: tier_c.py WORKDIR GOLD_FILES CAND_FILES GOLD_TOP CAND_TOP
"""
import os
import re
import subprocess
import sys
import time

YOSYS = os.environ.get("YOSYS", "yosys")
PYTHON = os.environ.get("PYTHON", sys.executable)
SBY = os.environ.get("SBY", "sby")
TIMEOUT = int(os.environ.get("FREEZE_C_TIMEOUT", "60"))
SOLVER = os.environ.get("FREEZE_SMT_SOLVER", "z3")


def sby_cmd():
    try:
        with open(SBY) as f:
            if "python" in f.readline():
                return [PYTHON, SBY]
    except OSError:
        pass
    return [SBY]


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def ys_quote(path):
    return '"' + path.replace('"', '\\"') + '"'


def elaborate(work, tag, files, top, incdir):
    script = os.path.join(work, f"{tag}_hier.ys")
    with open(script, "w") as f:
        f.write(f"read_verilog -sv -I {ys_quote(incdir)} " + " ".join(ys_quote(p) for p in files) + "\n")
        f.write(f"hierarchy -check -top {top}\nproc\nsetattr -unset init w:*\nmemory\n"
                f"async2sync\ndffunmap\nopt_clean\nwrite_rtlil {tag}_hier.il\n"
                f"tee -q -o {tag}_mods.txt ls\n")
    r = run([YOSYS, "-q", "-s", os.path.basename(script)], cwd=work)
    if r.returncode:
        return None
    mods = []
    for line in open(os.path.join(work, f"{tag}_mods.txt")):
        line = line.strip()
        if line and not line.endswith("modules:"):
            mods.append(line)
    return mods


def norm(name):
    """'$paramod\\ripple_add\\N=s32'0..010110' -> ('ripple_add', (('N', 22),))"""
    if not name.startswith("$paramod"):
        return name, ()
    parts = name.split("\\")[1:]
    base, params = parts[0], []
    for p in parts[1:]:
        k, _, v = p.partition("=")
        m = re.match(r"s?(\d+)'([01xz]+)$", v)
        params.append((k, int(m.group(2), 2) if m and set(m.group(2)) <= {"0", "1"} else v))
    return base, tuple(sorted(params))


def main():
    work, gfiles, cfiles, gtop, ctop = sys.argv[1:6]
    os.makedirs(work, exist_ok=True)
    gfiles = [l.strip() for l in open(gfiles) if l.strip()]
    cfiles = [l.strip() for l in open(cfiles) if l.strip()]
    gmods = elaborate(work, "gold", gfiles, gtop, os.environ.get("FREEZE_GOLD_INC", "."))
    cmods = elaborate(work, "cand", cfiles, ctop, os.environ.get("FREEZE_SRC", "."))
    if gmods is None:
        print("[tier C] golden elaboration failed")
        return
    if cmods is None:
        print("[tier C] candidate elaboration failed: all modules SKIP")
        cmods = []
    cmap = {}
    for m in cmods:
        cmap.setdefault(norm(m), m)
    results = []
    for gm in gmods:
        key = norm(gm)
        label = key[0] + ("" if not key[1] else
                          "(" + ",".join(f"{k}={v}" for k, v in key[1]) + ")")
        if gm == gtop:
            key = (ctop, ())
        cm = cmap.get(key) if gm != gtop else (ctop if ctop in cmods else None)
        if cm is None:
            results.append((label, "SKIP", "no candidate module with this name/parameters", 0))
            continue
        idx = len(results)
        d = os.path.join(work, f"m{idx}")
        os.makedirs(d, exist_ok=True)
        ys = os.path.join(d, "build.ys")
        with open(ys, "w") as f:
            f.write(f"read_rtlil ../gold_hier.il\nhierarchy -top {gm}\nflatten\n"
                    f"setundef -undriven -anyseq\nsetundef -anyseq\nsetundef -init -zero\n"
                    f"rename {gm} freeze_gold_m\nwrite_rtlil gold_m.il\ndesign -reset\n"
                    f"read_rtlil ../cand_hier.il\nhierarchy -top {cm}\nflatten\n"
                    f"setundef -undriven -anyseq\nsetundef -anyseq\nsetundef -init -zero\n"
                    f"rename {cm} freeze_cand_m\nwrite_rtlil cand_m.il\ndesign -reset\n"
                    f"read_rtlil gold_m.il\nread_rtlil cand_m.il\n"
                    f"miter -equiv -flatten -make_assert freeze_gold_m freeze_cand_m freeze_miter_m\n"
                    f"hierarchy -top freeze_miter_m\nwrite_rtlil miter_m.il\n")
        r = run([YOSYS, "-q", "-s", "build.ys"], cwd=d)
        if r.returncode:
            why = "ports differ" if "miter" in (r.stderr + r.stdout) else "build failed"
            results.append((label, "SKIP", why, 0))
            continue
        with open(os.path.join(d, "m.sby"), "w") as f:
            f.write(f"[options]\nmode prove\ntimeout {TIMEOUT}\naigsmt {SOLVER}\n\n[engines]\n"
                    f"abc scorr; dc2; scorr; pdr\n\n[script]\n"
                    f"read_rtlil miter_m.il\nprep -top freeze_miter_m\n\n[files]\nmiter_m.il\n")
        t0 = time.time()
        r = run(sby_cmd() + ["-f", "m.sby"], cwd=d)
        dt = time.time() - t0
        out = r.stdout
        if "DONE (PASS" in out:
            v = "PASS"
        elif "DONE (FAIL" in out:
            v = "FAIL"
        else:
            v = "UNKNOWN"
        results.append((label, v, "" if v != "FAIL" else f"trace in {d}/m/engine_*", dt))
    print("[tier C] per-module equivalence (diagnostic, does not gate):")
    for label, v, why, dt in results:
        print(f"[tier C]   {v:7s} {label:40s} {dt:5.1f} s  {why}")


if __name__ == "__main__":
    main()
