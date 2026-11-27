#!/usr/bin/env python3
"""Hash a GDSII stream with timestamp records zeroed.

BGNLIB (0x01) and BGNSTR (0x05) carry 12 int16 modification/access time fields;
they are replaced by zeros. Every other record (structure names, layers,
coordinates, properties, strings) is hashed byte for byte, in stream order.
Usage: gdsnorm.py FILE...   -> prints "<normalized sha256>  <raw sha256>  <records>  FILE"
"""
import hashlib, struct, sys

def norm_hash(path):
    raw = hashlib.sha256()
    h = hashlib.sha256()
    n = 0
    with open(path, 'rb') as f:
        data = f.read()
    raw.update(data)
    i = 0
    L = len(data)
    while i + 4 <= L:
        ln, rt, dt = struct.unpack('>HBB', data[i:i+4])
        if ln < 4:
            # padding (zeros) after ENDLIB
            break
        rec = data[i:i+ln]
        if rt in (0x01, 0x05):
            rec = rec[:4] + b'\x00' * (ln - 4)
        h.update(rec)
        n += 1
        i += ln
        if rt == 0x04:  # ENDLIB
            break
    return h.hexdigest(), raw.hexdigest(), n

if __name__ == '__main__':
    for p in sys.argv[1:]:
        nh, rh, n = norm_hash(p)
        print(f"{nh}  {rh}  {n}  {p}")
