#!/usr/bin/env python3
"""Stage-2 mechanism checks for the W1 plan (read-only on every run directory). Prints five sections:
  1. set_load value of each of the 30 nets vs that net's RCX capacitance (max SPEF) on REF and on the candidate;
  2. resized instances of the candidate vs REF, split into drivers of a set_load net and everything else;
  3. EST-0026 in the post-GRT repair step vs the number of overflow-removal iterations of that step's final
     global_route, for every trial that has the step;
  4. CTS: sinks, dummy loads, leaf (flops, dummies) histogram from the final netlist, REF / candidate / E1;
  5. t27 vs t30: instance masters and connectivity, placement differences, first diverging step (DEF hash).
usage: mechanism_checks.py   (paths are fixed below; all inputs are read-only)
"""
import collections, glob, hashlib, json, os, re, statistics

H = os.path.expanduser('~/ttharden')
REF = f'{H}/orch_head_17808ff'
CAND = f'{H}/wv_t37_rehearsal'
LEF = ('/Users/samuelzhang/ttsetup/pdk/ciel/gf180mcu/versions/54435919abffb937387ec956209f9cf5fd2dfbee/gf180mcuD/'
       'libs.ref/gf180mcu_fd_sc_mcu7t5v0/lef/gf180mcu_fd_sc_mcu7t5v0.lef')
TOP = 'tt_um_attention_head_gf'
FILL = re.compile(r'__(fill|fillcap|endcap|filltie|antenna)')


def loads(mirror):
    sdc = open(f'{mirror}/src/w1_pnr.sdc').read()
    out = {}
    for m in re.finditer(r'^set_load\s+([\d.]+)\s+\[get_nets\s+(?:\{([^}]+)\}|(\S+?))\]\s*$', sdc, re.M):
        out[(m.group(2) or m.group(3)).strip().replace('\\', '')] = float(m.group(1))
    return out


def netlist(mirror):
    nl = open(f'{mirror}/runs/wokwi/final/nl/{TOP}.nl.v').read()
    out, drv = {}, {}
    for m, n, b in re.findall(r'(gf180mcu_fd_sc_mcu7t5v0__\w+)\s+(\\?\S+)\s*\((.*?)\);', nl, re.S):
        pins = dict((p, x.strip().replace('\\', '').strip()) for p, x in re.findall(r'\.(\w+)\(([^()]*)\)', b))
        name = n.replace('\\', '')
        out[name] = (m.replace('gf180mcu_fd_sc_mcu7t5v0__', ''), pins)
        for p in ('Z', 'ZN', 'Q'):
            if p in pins:
                drv[pins[p]] = name
    return out, drv


def spef_caps(path):
    t = open(path).read()
    head = t.split('*NAME_MAP', 1)[1]
    head = head.split('*PORTS', 1)[0] if '*PORTS' in head else head.split('*D_NET', 1)[0]
    nm = {}
    for l in head.split('\n'):
        p = l.split(None, 1)
        if len(p) == 2 and p[0].startswith('*'):
            nm[p[0]] = p[1].strip().replace('\\', '')
    unit = re.search(r'^\*C_UNIT\s+([\d.]+)\s+(\w+)', t, re.M).group(2)
    assert unit == 'PF', unit
    return {nm.get(m.group(1), m.group(1)): float(m.group(2)) for m in re.finditer(r'^\*D_NET\s+(\S+)\s+([\d.eE+-]+)', t, re.M)}


def sec1():
    print('== 1. set_load (from', CAND + '/src/w1_pnr.sdc) vs RCX net capacitance, max corner SPEF, pF')
    L = loads(CAND)
    cr = spef_caps(f'{REF}/runs/wokwi/final/spef/max/{TOP}.max.spef')
    cc = spef_caps(f'{CAND}/runs/wokwi/final/spef/max/{TOP}.max.spef')
    print(f'{"net":28s} {"set_load":>9s} {"REF RCX":>9s} {"cand RCX":>9s} {"cand/load":>9s}')
    rat = []
    for n, v in sorted(L.items()):
        r, c = cr.get(n), cc.get(n)
        rat.append(c / v)
        print(f'{n:28s} {v:9.6f} {r:9.6f} {c:9.6f} {c / v:9.3f}')
    under = [n for n in L if cc[n] > L[n] * 1.0001]
    print(f'nets {len(L)}; set_load - REF RCX: min {min(L[n] - cr[n] for n in L):+.4f} max {max(L[n] - cr[n] for n in L):+.4f} pF')
    print(f'cand RCX / set_load: min {min(rat):.3f} median {statistics.median(rat):.3f} max {max(rat):.3f}; '
          f'{len(under)} nets carry more RCX cap on the candidate than the P&R steps were told')


def sec2():
    print('\n== 2. resized instances, candidate vs REF (final netlists)')
    L = loads(CAND)
    a, _ = netlist(REF)
    b, db = netlist(CAND)
    area = {m.group(1): float(m.group(2)) * float(m.group(3))
            for m in re.finditer(r'MACRO gf180mcu_fd_sc_mcu7t5v0__(\w+).*?SIZE ([\d.]+) BY ([\d.]+)', open(LEF).read(), re.S)}
    res = [n for n in a if n in b and a[n][0] != b[n][0] and not FILL.search('__' + a[n][0])]
    on, off = [], []
    for n in sorted(res):
        outs = [v for k, v in b[n][1].items() if k in ('Z', 'ZN', 'Q')]
        row = (n, a[n][0], b[n][0], outs, area[b[n][0]] - area[a[n][0]])
        (on if any(o in L for o in outs) else off).append(row)
    print(f'resized {len(res)}: {len(on)} drive a set_load net ({sum(r[4] for r in on):+.4f} um2), '
          f'{len(off)} drive other nets or none ({sum(r[4] for r in off):+.4f} um2)')
    for r in off:
        print(f'   outside the 30 nets: {r[0]} {r[1]} -> {r[2]} drives {r[3]} {r[4]:+.4f}')
    new = [(n, b[n][0]) for n in b if n not in a and not FILL.search('__' + b[n][0])]
    gone = [(n, a[n][0]) for n in a if n not in b and not FILL.search('__' + a[n][0])]
    print(f'   added {new} ({sum(area[m] for _, m in new):+.4f} um2), removed {gone}')
    kept = [n for n in L if not any(n in r[3] for r in on)]
    print(f'   set_load nets whose driver kept its master: {[(n, db.get(n), b[db[n]][0]) for n in kept]}')


def sec3():
    print('\n== 3. EST-0026 vs overflow-removal iterations of the final global_route in RepairDesignPostGRT')
    for t in sorted(glob.glob(f'{H}/wv_t*/runs/wokwi')):
        logs = glob.glob(f'{t}/*-openroad-repairdesignpostgrt/*.log')
        if not logs:
            continue
        lines = open(logs[0], errors='replace').read().split('\n')
        g = [i for i, l in enumerate(lines) if l.startswith('+ global_route')]
        if len(g) < 2:
            continue
        it1 = sum('GRT-0102' in l for l in lines[g[0]:g[-1]])
        it2 = sum('GRT-0102' in l for l in lines[g[-1]:])
        e_before = sum('EST-0026' in l for l in lines[:g[-1]])
        e_final = sum('EST-0026' in l for l in lines[g[-1]:])
        first = next((i for i, l in enumerate(lines) if 'EST-0026' in l), None)
        prev = lines[first - 1][:45] if first else ''
        print(f'{t.split("/")[-3]:22s} first GRT iters {it1}  final GRT iters {it2}  EST-0026 final GRT {e_final:5d} '
              f'(before it {e_before})  {prev}')


def sec4():
    print('\n== 4. CTS dummy loads and leaf histogram (final netlist)')
    for r in (REF, CAND, f'{H}/wv_t34_w3it', f'{H}/wvv_e1'):
        log = open(glob.glob(f'{r}/runs/wokwi/*-openroad-cts/*.log')[0], errors='replace').read()
        sinks = re.search(r'CTS-0099\]\s+Sinks (\d+)', log).group(1)
        dum = re.search(r'CTS-0207\]\s+Dummy loads inserted (\d+)', log).group(1)
        b, _ = netlist(r)
        fan = collections.defaultdict(lambda: [0, 0])
        for n, (m, pins) in b.items():
            for p, net in pins.items():
                if p in ('CLK',) or (n.startswith('clkload') and p == 'I'):
                    fan[net][0 if p == 'CLK' else 1] += 1
        drv = {pins.get('Z') or pins.get('ZN'): n for n, (m, pins) in b.items() if n.startswith('clkbuf_')}
        hist = collections.Counter(tuple(fan[net]) for net in fan if net in drv)
        print(f'{r.split("/")[-1]:20s} sinks {sinks} dummies {dum} leaf (flops, dummies): {dict(sorted(hist.items()))}')


def sec5():
    print('\n== 5. t27_cl80 vs t30_cl85')
    a, _ = netlist(f'{H}/wv_t30_cl85')
    b, _ = netlist(f'{H}/wv_t27_cl80')
    a = {n: v for n, v in a.items() if not FILL.search('__' + v[0])}
    b = {n: v for n, v in b.items() if not FILL.search('__' + v[0])}
    print(f'non-fill instances {len(a)} / {len(b)}; differing in master or connectivity: '
          f'{sum(1 for n in set(a) | set(b) if a.get(n) != b.get(n))}')

    def place(t):
        d = open(f'{H}/{t}/runs/wokwi/final/def/{TOP}.def').read()
        return {n: (x, y, o) for n, m, x, y, o in
                re.findall(r'^\s+- (\S+) (\S+) .*?\+ (?:PLACED|FIXED|FIRM) \( (\d+) (\d+) \) (\w+)', d, re.M)
                if not FILL.search(m)}
    pa, pb = place('wv_t30_cl85'), place('wv_t27_cl80')
    print(f'placed non-fill instances {len(pa)}; at a different location or orientation: {sum(1 for n in pa if pa[n] != pb.get(n))}')
    for s in ('32-openroad-repairdesignpostgpl', '35-openroad-cts', '39-openroad-globalrouting', '41-openroad-repairdesignpostgrt'):
        h = []
        for t in ('wv_t30_cl85', 'wv_t27_cl80'):
            txt = ''.join(l for l in open(glob.glob(f'{H}/{t}/runs/wokwi/{s}/*.def')[0]) if not l.startswith('#') and 'DATE' not in l)
            h.append(hashlib.sha256(txt.encode()).hexdigest()[:12])
        print(f'   {s:36s} t30 {h[0]}  t27 {h[1]}  {"same" if h[0] == h[1] else "DIFFER"}')
    for t in ('wv_t30_cl85', 'wv_t27_cl80'):
        m = json.load(open(f'{H}/{t}/runs/wokwi/final/metrics.json'))
        print(f'   {t}: max_ss slew violations {m["design__max_slew_violation__count__corner:max_ss_125C_3v00"]}, '
              f'stdcell area {m["design__instance__area__stdcell"]}')


if __name__ == '__main__':
    sec1(); sec2(); sec3(); sec4(); sec5()
