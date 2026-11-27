#!/usr/bin/env python3
"""Compare GDSII files record by record, ignoring the timestamps of BGNLIB and BGNSTR records (each holds two
dates: last modification and last access, 12 int16). Everything else must be byte-identical.
usage: gds_cmp.py <a.gds> <b.gds>     exit 0 = identical apart from timestamps"""
import hashlib
import sys

BGNLIB, BGNSTR, ENDLIB = 0x01, 0x05, 0x04

def records(path):
    data = open(path, "rb").read()
    out, i = [], 0
    while i + 4 <= len(data):
        n = int.from_bytes(data[i:i + 2], "big")
        if n < 4:
            break
        rt, payload = data[i + 2], data[i + 4:i + n]
        ts = rt in (BGNLIB, BGNSTR)
        out.append((data[i:i + 4], b"\0" * len(payload) if ts else payload, ts, payload if ts else b""))
        i += n
        if rt == ENDLIB:
            break
    return out, data[i:]

def digest(recs):
    h = hashlib.sha256()
    for head, payload, _, _ in recs:
        h.update(head + payload)
    return h.hexdigest()

a, ta = records(sys.argv[1])
b, tb = records(sys.argv[2])
nts = sum(1 for r in a if r[2])
dts = sum(1 for x, y in zip(a, b) if x[2] and y[2] and x[3] != y[3])
diff = [k for k, (x, y) in enumerate(zip(a, b)) if (x[0], x[1]) != (y[0], y[1])]
same = len(a) == len(b) and not diff and ta.strip(b"\0") == tb.strip(b"\0")
print(f"records {len(a)} vs {len(b)}; timestamp records {nts} ({dts} with different dates); "
      f"other differing records {len(diff)}; normalized sha256 {digest(a)[:16]} vs {digest(b)[:16]}; "
      + ("IDENTICAL apart from timestamps" if same else "DIFFERENT"))
sys.exit(0 if same else 1)
