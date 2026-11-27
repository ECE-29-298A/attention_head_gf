"""Verifier stage 4: what CTS (step 34 -> 35) does in REF, n03 and r3d, and why r3d's CTS moves 81 cells.
usage: python3 cts_trace.py   (reads the run directories named below; writes nothing)"""
import re, collections
H = '/Users/samuelzhang/ttharden/'
T = 'tt_um_attention_head_gf.def'
LEF = ('/Users/samuelzhang/ttsetup/pdk/ciel/gf180mcu/versions/54435919abffb937387ec956209f9cf5fd2dfbee/gf180mcuD/'
       'libs.ref/gf180mcu_fd_sc_mcu7t5v0/lef/gf180mcu_fd_sc_mcu7t5v0.lef')
WID = {m.group(1).split('__')[-1]: float(m.group(2))
       for m in re.finditer(r'MACRO (\S+).*?SIZE ([\d.]+) BY ([\d.]+)', open(LEF).read(), re.S)}
def comps(p):
    t = open(p).read(); sec = t.split('\nCOMPONENTS', 1)[1].split('END COMPONENTS', 1)[0]; o = {}
    for m in re.finditer(r'^\s+- (\S+) (\S+)(.*?);', sec, re.M | re.S):
        st = re.search(r'\+ (PLACED|FIXED) \( (-?\d+) (-?\d+) \) (\w+)', m.group(3))
        if st: o[m.group(1)] = (m.group(2).split('__')[-1], st.group(1), int(st.group(2)), int(st.group(3)), st.group(4))
    return o
def rect(c):
    m, _, x, y, _ = c; return (x, y, x + int(round(WID[m] * 2000)), y + 7840)
def ov(a, b): return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
def sinks(run):
    nl = open(H + run + '/runs/wokwi/final/nl/tt_um_attention_head_gf.nl.v').read(); m = {}
    for x in re.finditer(r'(gf180mcu_fd_sc_mcu7t5v0__\w+)\s+(\\?\S+)\s*\((.*?)\);', nl, re.S):
        c = re.search(r'\.CLK\(([^()]*)\)', x.group(3))
        if c: m[x.group(2)] = c.group(1).strip()
    g = collections.defaultdict(set)
    for s, n in m.items(): g[n].add(s)
    return m, list(g.values())
REF35 = comps(H + 'orch_head_17808ff/runs/wokwi/35-openroad-cts/' + T)
refmap, refpart = sinks('orch_head_17808ff')
print('CTS step 34 -> 35 per run (moved = origin changed; distances in um)')
for tag, run in [('REF', 'orch_head_17808ff'), ('n03', 'wv_r2p_n03_arm'), ('r3a', 'wv_r3a'), ('r3c', 'wv_r3c'), ('r3d', 'wv_r3p_r3d_arm')]:
    R = H + run + '/runs/wokwi/'
    a = comps(R + '34-openroad-detailedplacement/' + T); b = comps(R + '35-openroad-cts/' + T)
    mv = [n for n in a if n in b and a[n][2:4] != b[n][2:4]]
    d = [(abs(a[n][2] - b[n][2]) + abs(a[n][3] - b[n][3])) / 2000 for n in mv]
    add = [n for n in b if n not in a]
    atref = [n for n in add if n in REF35 and REF35[n][2:4] == b[n][2:4]]
    direct = [n for n in mv if any(ov(rect(a[n]), rect(b[c])) for c in add)]
    m, part = sinks(run)
    kept = sum(max(len(c & r) for r in refpart) for c in part)
    print(f'  {tag:4s} moved {len(mv):3d} (max {max(d, default=0):5.2f}, total {sum(d):7.2f}); added {len(add)} '
          f'{dict(collections.Counter(b[n][0] for n in add))}; CTS cells at REF\'s site {len(atref)}/{len(add)}; '
          f'moved cells overlapped by a CTS cell {len(direct)}; sinks in their best-matching REF leaf cluster '
          f'{kept}/{len(m)}; _2091_ on {m.get("_2091_")}')
R = H + 'wv_r3p_r3d_arm/runs/wokwi/'
s33 = comps(R + '33-odb-manualglobalplacement/' + T)
refcts = [c for c in REF35 if c.startswith(('clkbuf_', 'clkload'))]
blocked = [c for c in refcts if any(ov(rect(REF35[c]), rect(s33[n])) for n in s33 if s33[n][1] == 'PLACED')]
print(f'r3d step-33 output (the dictionary applied): REF\'s {len(refcts)} CTS cell sites occupied by a cell: {len(blocked)}')
a = comps(R + '34-openroad-detailedplacement/' + T); b = comps(R + '35-openroad-cts/' + T)
mv = set(n for n in a if n in b and a[n][2:4] != b[n][2:4])
nl = open(R + 'final/nl/tt_um_attention_head_gf.nl.v').read(); nets = collections.defaultdict(set)
for x in re.finditer(r'(gf180mcu_fd_sc_mcu7t5v0__\w+)\s+(\\?\S+)\s*\((.*?)\);', nl, re.S):
    for p in re.finditer(r'\.(\w+)\(([^()]*)\)', x.group(3)): nets[p.group(2).strip()].add(x.group(2))
print('r3d near-limit nets (worst slew > 2.85 ns at max_ss, or cap ratio > 0.87) and their cells moved by CTS:')
for n in ['_0633_', '_0670_', '_0699_', 'net24', '_0292_', 'net33', 'net32']:
    print(f'  {n:7s} cells {len(nets[n]):2d}, moved by CTS {len(nets[n] & mv)} {sorted(nets[n] & mv)}')
