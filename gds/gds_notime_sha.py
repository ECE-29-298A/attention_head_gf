#!/usr/bin/env python3
"""sha256 of a GDSII stream with the timestamps zeroed: the 12 int16 dates of every BGNLIB (0x01) and
BGNSTR (0x05) record. Every other byte, including record order, is hashed as is.
usage: gds_notime_sha.py <file.gds> [...]   prints '<sha256>  <records>  <timestamp records>  <file>'"""
import hashlib, struct, sys

def notime_sha(path):
    data = open(path, 'rb').read()
    h, i, n, nts = hashlib.sha256(), 0, 0, 0
    while i < len(data):
        (length,) = struct.unpack('>H', data[i:i + 2])
        if length < 4:
            if length == 0 and not data[i:].strip(b'\0'):
                break  # zero padding after ENDLIB
            raise SystemExit(f'{path}: bad record length {length} at byte {i}')
        rec = bytearray(data[i:i + length])
        if rec[2] in (0x01, 0x05) and length == 28:
            rec[4:28] = bytes(24)
            nts += 1
        h.update(rec)
        i += length
        n += 1
    return h.hexdigest(), n, nts

for p in sys.argv[1:]:
    sha, n, nts = notime_sha(p)
    print(f'{sha}  {n}  {nts}  {p}')
