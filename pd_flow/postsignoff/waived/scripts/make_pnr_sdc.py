#!/usr/bin/env python3
"""Write a PnR-only SDC (base.sdc + per-net set_load) and a byte-identical signoff copy of base.sdc.

usage: make_pnr_sdc.py <out_dir> <spec.json> [extra_set_json]
spec.json: {"nets": {"<net name>": <load in pF>, ...}, "note": "<one line>"}
Writes
  <out_dir>/w1_pnr.sdc       LibreLane 3.0.14 scripts/base.sdc, byte for byte, followed by one
                             `set_load <pF> [get_nets {<escaped name>}]` line per net
  <out_dir>/w1_signoff.sdc   LibreLane 3.0.14 scripts/base.sdc, byte for byte (sha256 printed)
  <out_dir>/edits.json       {"set": {"PNR_SDC_FILE": "dir::w1_pnr.sdc", "SIGNOFF_SDC_FILE": "dir::w1_signoff.sdc", ...}}
OpenSTA gives a net's set_load precedence over its parasitics (estimated or extracted): the PnR steps see a lumped
wire capacitance of the given value on exactly these nets; every other net is unchanged. Signoff (STAPostPNR) reads
SIGNOFF_SDC_FILE, which is base.sdc itself.
"""
import hashlib
import json
import os
import sys

BASE = '/Users/samuelzhang/ttharden/wv_tools/librelane_src/scripts/base.sdc'
BASE_SHA = '34c8f331c366db51a78ed8a0d2a7bbac3b6c1cfe0277a04c6aca9ba4948e7f78'
out, spec = sys.argv[1], json.load(open(sys.argv[2]))
extra = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
base = open(BASE, 'rb').read()
assert hashlib.sha256(base).hexdigest() == BASE_SHA, 'base.sdc changed'
os.makedirs(out, exist_ok=True)


def esc(n):
    return n.replace('[', '\\[').replace(']', '\\]')


lines = ['', '# ---- PnR-only (pd_flow/postsignoff/waived W1). Everything above is LibreLane 3.0.14 scripts/base.sdc.',
         '# ' + spec.get('note', ''),
         '# set_load on a net replaces its estimated wire parasitics in the PnR steps (OpenSTA: set_load has',
         '# precedence over parasitics). Signoff uses SIGNOFF_SDC_FILE = base.sdc unchanged.']
for n, c in sorted(spec['nets'].items()):
    lines.append(f'set_load {c:.6f} [get_nets {{{esc(n)}}}]')
pnr = base + ('\n'.join(lines) + '\n').encode()
open(os.path.join(out, 'w1_pnr.sdc'), 'wb').write(pnr)
open(os.path.join(out, 'w1_signoff.sdc'), 'wb').write(base)
s = {"PNR_SDC_FILE": "dir::w1_pnr.sdc", "SIGNOFF_SDC_FILE": "dir::w1_signoff.sdc"}
s.update(extra)
json.dump({"set": s}, open(os.path.join(out, 'edits.json'), 'w'), indent=1)
print(f'{len(spec["nets"])} nets; signoff sha256 {hashlib.sha256(base).hexdigest()}; pnr sha256 {hashlib.sha256(pnr).hexdigest()}')
