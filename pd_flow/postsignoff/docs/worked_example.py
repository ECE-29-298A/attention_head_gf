"""Worked example for docs/info.md, computed only with the repo's reference model.
Case: test/top/test_top_qspi.py lines 245-246 (end_to_end_flash_and_host, third query):
q=[1,0,0,0], K=[[0,0,0,0],[1,0,0,0]], V=[[-128,0,127,1],[127,1,-128,-1]], shift=0, chunk 0."""
import sys
sys.path.insert(0, sys.argv[1])
from attention_model import (chip_attention, config_frame, decode_result_frame, tape,
                             v_planes, dot, exp_weight, EXP_TABLE, divide_round)

def pad(r): return list(r) + [0] * (64 - len(r))
q = pad([1, 0, 0, 0])
K = [pad([0, 0, 0, 0]), pad([1, 0, 0, 0])]
V = [pad([-128, 0, 127, 1]), pad([127, 1, -128, -1])]
N, shift, chunk = 2, 0, 0
img = tape(q, K, V, [chunk], 8)
print("tape length", len(img))
print("config frame", hex(config_frame(N, shift, 0)), format(config_frame(N, shift, 0), "016b"))
S = [dot(q, k) for k in K]; M = max(S)
print("scores", S, "max", M)
W = [exp_weight(M, s, 64, shift) for s in S]; L = sum(W)
print("weights", W, "L", L)
O = [sum(w * v[i] for w, v in zip(W, V)) for i in range(8)]
print("O", O)
res = chip_attention(q, K, [r[0:8] for r in V], score_shift=shift)
print("chip_attention", res)
print("as value (code/16)", [r / 16 for r in res])
frames = [((r & 0xFFF) << 4) for r in res]
print("result frames", [hex(f) for f in frames], "decoded", [decode_result_frame(f) for f in frames])
print("v_planes token0", [hex(b) for b in v_planes(V[0][0:8])])
print("v_planes token1", [hex(b) for b in v_planes(V[1][0:8])])
# Offsets of each block in the tape
print("pass1 row0[0:4]", [hex(b) for b in img[0:4]], "row1[0:4]", [hex(b) for b in img[128:132]])
print("pass2 start", 256, [hex(b) for b in img[256:260]], "v0 at", 256+128, [hex(b) for b in img[384:392]])
print("pass2 token1 row at", 392, [hex(b) for b in img[392:396]], "v1 at", 520, [hex(b) for b in img[520:528]])
print("nonzero bytes", [(i, hex(b)) for i, b in enumerate(img) if b])
print("EXP_TABLE", EXP_TABLE)
print("fresh-run clocks est: tape bytes*8 =", len(img) * 8)
