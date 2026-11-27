#!/usr/bin/env python3
"""Stage 3: max-capacitance margin per corner from my independent STA's cap probe (<corner>.capprobe.rpt, written
by tools/sta_spef.tcl with WV_CAP_PROBE: every driver pin with its total load, SPEF-annotated).
The limit of a pin is min(MAX_CAPACITANCE_CONSTRAINT 0.2 pF from the signoff SDC, the Liberty max_capacitance of
that cell's output pin at the corner's library), the same limit OpenSTA applies in the flow's check.
usage: cap_margin.py <A2 out dir> <run_dir> [--top N]
"""
import os, re, sys, glob

LIBD = ('/Users/samuelzhang/ttsetup/pdk/ciel/gf180mcu/versions/54435919abffb937387ec956209f9cf5fd2dfbee/gf180mcuD/'
        'libs.ref/gf180mcu_fd_sc_mcu7t5v0/lib')
SDC_CAP = 0.2
CORNERS = ['nom_tt_025C_3v30', 'nom_ss_125C_3v00', 'nom_ff_n40C_3v60', 'min_tt_025C_3v30', 'min_ss_125C_3v00',
           'min_ff_n40C_3v60', 'max_tt_025C_3v30', 'max_ss_125C_3v00', 'max_ff_n40C_3v60']
_lib = {}


def lib_caps(pvt):
    """{cell: {pin: max_capacitance}} for output pins of one Liberty file."""
    if pvt in _lib:
        return _lib[pvt]
    t = open(os.path.join(LIBD, f'gf180mcu_fd_sc_mcu7t5v0__{pvt}.lib')).read()
    res = {}
    for cm in re.finditer(r'\n\s*cell\s*\(\s*"?(gf180mcu_fd_sc_mcu7t5v0__\w+)"?\s*\)', t):
        start = cm.end()
        nxt = t.find('\n  cell (', start)
        nxt2 = re.search(r'\n\s*cell\s*\(', t[start:])
        end = start + nxt2.start() if nxt2 else len(t)
        body = t[start:end]
        pins = {}
        for pm in re.finditer(r'\n\s*pin\s*\(\s*"?(\w+)"?\s*\)\s*\{', body):
            pb = body[pm.end():pm.end() + 4000]
            mc = re.search(r'max_capacitance\s*:\s*([0-9.eE+-]+)', pb.split('timing', 1)[0])
            if re.search(r'direction\s*:\s*"?output', pb.split('timing', 1)[0]) and mc:
                pins[pm.group(1)] = float(mc.group(1))
        res[cm.group(1)] = pins
    _lib[pvt] = res
    return res


def masters(nl):
    m = {}
    for x in re.finditer(r'^\s*(gf180mcu_fd_sc_mcu7t5v0__\w+)\s+(\\?\S+)\s*\(', open(nl).read(), re.M):
        m[x.group(2).lstrip('\\')] = x.group(1)
    return m


def main():
    out, run = sys.argv[1], sys.argv[2]
    top = int(sys.argv[sys.argv.index('--top') + 1]) if '--top' in sys.argv else 5
    nl = os.path.join(run, 'final', 'nl', 'tt_um_attention_head_gf.nl.v')
    ms = masters(nl)
    print(f'run {run}')
    print(f'{"corner":18s} {"pins":>5s} {"worst ratio":>11s}  {"pin":24s} {"cell":10s} {"cap pF":>9s} {"limit":>7s}  '
          f'{">0.95":>5s} {">0.90":>5s} {">0.80":>5s}')
    allrows = {}
    for c in CORNERS:
        p = os.path.join(out, f'{c}.capprobe.rpt')
        if not os.path.exists(p):
            print(f'{c:18s} no capprobe report'); continue
        pvt = c.split('_', 1)[1]
        lc = lib_caps(pvt)
        rows = []
        for l in open(p):
            m = re.match(r'^(\S+)/(\w+)\s+([0-9.]+)\s+([0-9.]+)\s+(-?[0-9.]+)', l)
            if not m:
                continue
            inst, pin, cap = m.group(1), m.group(2), float(m.group(4))
            cell = ms.get(inst)
            libcap = lc.get(cell, {}).get(pin) if cell else None
            lim = min(SDC_CAP, libcap) if libcap else SDC_CAP
            rows.append((cap / lim, inst + '/' + pin, (cell or 'port?').replace('gf180mcu_fd_sc_mcu7t5v0__', ''), cap, lim))
        rows.sort(reverse=True)
        allrows[c] = rows
        w = rows[0]
        n95 = sum(1 for r in rows if r[0] > 0.95); n90 = sum(1 for r in rows if r[0] > 0.90); n80 = sum(1 for r in rows if r[0] > 0.80)
        print(f'{c:18s} {len(rows):5d} {w[0]:11.4f}  {w[1]:24s} {w[2]:10s} {w[3]:9.6f} {w[4]:7.4f}  {n95:5d} {n90:5d} {n80:5d}')
    for c in ('max_ss_125C_3v00', 'max_tt_025C_3v30', 'max_ff_n40C_3v60'):
        if c in allrows:
            print(f'top {top} at {c}: ' + '; '.join(f'{r[1]} {r[2]} {r[3]:.6f}/{r[4]:.4f}={r[0]:.4f}' for r in allrows[c][:top]))


if __name__ == '__main__':
    main()
