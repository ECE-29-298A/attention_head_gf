#!/usr/bin/env python3
"""Compare two LibreLane runs/wokwi trees (read-only).

usage: compare_runs.py <shipped runs/wokwi> <new runs/wokwi> <out.txt>

Key views (must be identical): synthesized netlist (06-yosys-synthesis/*.nl.v), post-PnR netlist
(final/nl, final/pnl), DEF (final/def), GDS (final/gds) with BGNLIB/BGNSTR timestamp fields zeroed.
Then every file under final/ is hashed raw, as an informational table.
Exit 0 only if every key view matches.
"""
import glob
import hashlib
import os
import re
import struct
import sys

MASKS = [
    (re.compile(rb'^timestamp \d+$', re.M), b'timestamp <T>'),                      # magic .mag
    (re.compile(rb'\(DATE "[^"]*"\)'), b'(DATE "<T>")'),                           # SDF
    (re.compile(rb'^\*DATE "[^"]*"', re.M), b'*DATE "<T>"'),                        # SPEF
]


def masked_sha(path, root):
    """sha256 after masking timestamps and the mirror directory name (informational only)."""
    if path.endswith(".gds"):
        return gds_sha_no_time(path)[0]
    data = open(path, "rb").read()
    for rx, rep in MASKS:
        data = rx.sub(rep, data)
    mirror = os.path.dirname(os.path.dirname(os.path.abspath(root))).encode()  # .../<mirror>
    data = data.replace(mirror + b"/", b"<MIRROR>/")
    return hashlib.sha256(data).hexdigest()


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def gds_sha_no_time(path):
    """sha256 of the GDS stream with the 12 date shorts of BGNLIB (0x0102) and BGNSTR (0x0502) zeroed."""
    data = bytearray(open(path, "rb").read())
    i, n, zeroed = 0, len(data), 0
    while i + 4 <= n:
        ln, rtype = struct.unpack(">HH", data[i:i + 4])
        if ln < 4:
            if ln == 0:  # padding after ENDLIB
                break
            raise ValueError(f"bad GDS record length {ln} at {i}")
        if rtype in (0x0102, 0x0502):
            assert ln == 28, (rtype, ln)
            data[i + 4:i + 28] = bytes(24)
            zeroed += 1
        i += ln
    return hashlib.sha256(bytes(data)).hexdigest(), zeroed


def main():
    a, b, out = sys.argv[1:4]
    lines, ok = [], True

    def key(label, pa, pb, fn=sha):
        nonlocal ok
        if not (os.path.isfile(pa) and os.path.isfile(pb)):
            lines.append(f"MISSING  {label}: {pa if not os.path.isfile(pa) else pb}")
            ok = False
            return
        ha, hb = fn(pa), fn(pb)
        extra = ""
        if isinstance(ha, tuple):
            extra = f" (timestamp records zeroed: {ha[1]} / {hb[1]})"
            ha, hb = ha[0], hb[0]
        same = ha == hb
        ok &= same
        lines.append(f"{'SAME' if same else 'DIFF'}     {label}: {ha}{'' if same else '  vs  ' + hb}{extra}")

    syn_a = sorted(glob.glob(os.path.join(a, "*-yosys-synthesis", "*.nl.v")))
    syn_b = sorted(glob.glob(os.path.join(b, "*-yosys-synthesis", "*.nl.v")))
    lines.append("== key views")
    if len(syn_a) != 1 or len(syn_b) != 1:
        lines.append(f"MISSING  synthesized netlist: {syn_a} {syn_b}")
        ok = False
    else:
        key("synthesized netlist " + os.path.relpath(syn_a[0], a), syn_a[0], syn_b[0])
    for sub in ("nl", "pnl", "def"):
        for pa in sorted(glob.glob(os.path.join(a, "final", sub, "*"))):
            rel = os.path.relpath(pa, a)
            key(rel, pa, os.path.join(b, rel))
    for pa in sorted(glob.glob(os.path.join(a, "final", "gds", "*.gds"))):
        rel = os.path.relpath(pa, a)
        rb = os.path.join(b, rel)
        if os.path.isfile(rb):
            lines.append(f"info     {rel} raw: {sha(pa)} vs {sha(rb)} (raw differs only if timestamps differ)")
        key(rel + " ignoring timestamps", pa, os.path.join(b, rel), gds_sha_no_time)

    lines.append("")
    lines.append("== every file under final/ (raw sha256; informational)")
    fa = {os.path.relpath(p, a) for p in glob.glob(os.path.join(a, "final", "**", "*"), recursive=True) if os.path.isfile(p)}
    fb = {os.path.relpath(p, b) for p in glob.glob(os.path.join(b, "final", "**", "*"), recursive=True) if os.path.isfile(p)}
    nsame = 0
    for rel in sorted(fa | fb):
        if rel not in fa or rel not in fb:
            lines.append(f"ONLY-{'NEW' if rel in fb else 'SHIPPED'} {rel}")
            continue
        if sha(os.path.join(a, rel)) == sha(os.path.join(b, rel)):
            nsame += 1
        else:
            same_m = masked_sha(os.path.join(a, rel), a) == masked_sha(os.path.join(b, rel), b)
            lines.append(f"DIFF {rel}  -> {'same after masking timestamps/mirror path' if same_m else 'STILL DIFFERENT after masking'}")
    lines.append(f"{nsame} of {len(fa | fb)} files byte-identical")
    lines.append("")
    lines.append(f"KEY VIEWS: {'ALL IDENTICAL' if ok else 'MISMATCH'}")
    text = "\n".join(lines) + "\n"
    open(out, "w").write(text)
    sys.stdout.write(text)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
