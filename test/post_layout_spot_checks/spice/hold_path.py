"""SPICE hold check of the tightest hold path: _2128_ -> _2108_ (core.mac.ring), a dffq_1 driving a dffq_1
directly. STA slack 0.116 ns at max_ff_n40C_3v60, after 0.25 ns clock uncertainty.

usage: hold_path.py <out_dir> <ngspice_dir> <dffq_1.spice> pvt
       hold_path.py <out_dir> <ngspice_dir> <dffq_1.spice> mc <corner> <N> <global 0|1>

The deck: launch flop clocked at 5 ns and 20 ns; its D changes at 10 ns, so its Q switches just after the
20 ns edge; the capture flop's clock is the same edge delayed by `skew`. The capture flop must keep the OLD
value. Bisection finds the critical skew (the smallest that makes the capture flop take the new value). The
margin is the critical skew minus STA's effective skew on this path (capture minus launch clock arrival,
less the reconvergence-pessimism credit). The cell netlists are the library's schematics, with no layout
parasitics: they switch faster than the Liberty model, which is the pessimistic direction for hold.
Gated: every margin > 0; in mc mode, no sample fails at the STA skew.
"""
import os
import re
import statistics
import subprocess
import sys
import tempfile
from multiprocessing import Pool

OUT, NGSPICE, DFF = sys.argv[1], sys.argv[2], sys.argv[3]
TMP = os.path.join(OUT, 'tmp')
# name: (model lib, temp C, VDD, clock slew ns at the flops, STA effective skew ns or None = use ff's)
CORNERS = {
    'max_ff_n40C_3v60': ('ff', -40, 3.6, 0.31, 0.131 - 0.0665),
    'nom_tt_025C_3v30': ('typical', 25, 3.3, 0.49, 0.2066 - 0.1069),
    'max_ss_125C_3v00': ('ss', 125, 3.0, 0.94, 0.4138 - 0.2105),
    'fs_n40C_3v60': ('fs', -40, 3.6, 0.31, None),
    'sf_n40C_3v60': ('sf', -40, 3.6, 0.31, None),
    'ff_125C_3v60': ('ff', 125, 3.6, 0.31, None),
    'ff_n40C_3v00': ('ff', -40, 3.0, 0.31, None),
}


def deck(lib, temp, vdd, slew, skew, fall, seed, glob, mm):
    d0, d1 = (vdd, 0) if fall else (0, vdd)
    return f"""* hold path: launch dffq_1 -> capture dffq_1
.include {NGSPICE}/design.ngspice
.param sw_stat_global={glob} sw_stat_mismatch={mm}
.lib {NGSPICE}/sm141064.ngspice {lib}
.include {DFF}
{'.options seed=' + str(seed) if seed is not None else ''}
.temp {temp}
VDD vdd 0 {vdd}
VSS vss 0 0
VD d1 0 PWL(0 {d0} 10n {d0} 10.2n {d1})
VC1 ck1 0 PULSE(0 {vdd} 5n {slew}n {slew}n 5n 15n)
VC2 ck2 0 PULSE(0 {vdd} {5 + skew:.5f}n {slew}n {slew}n 5n 15n)
XL d1 ck1 q1 vdd vdd vss vss gf180mcu_fd_sc_mcu7t5v0__dffq_1
XC q1 ck2 q2 vdd vdd vss vss gf180mcu_fd_sc_mcu7t5v0__dffq_1
* q1: 2.86 fF net in STA, less the capture D pin; q2: a light load
Cw q1 0 1.8f
Cl q2 0 3f
.tran 2p 30n
.control
run
meas tran q2end find v(q2) at=29n
meas tran q1end find v(q1) at=29n
meas tran tck2q trig v(ck1) val={vdd / 2} rise=2 targ v(q1) val={vdd / 2} {'fall' if fall else 'rise'}=1
quit
.endc
.end
"""


def simulate(lib, temp, vdd, slew, skew, fall, seed=None, glob=0, mm=0):
    """(capture took the new value, launch clk->Q in s)."""
    with tempfile.NamedTemporaryFile('w', suffix='.sp', delete=False, dir=TMP) as f:
        f.write(deck(lib, temp, vdd, slew, skew, fall, seed, glob, mm))
    out = subprocess.run(['ngspice', '-b', f.name], capture_output=True, text=True).stdout
    os.unlink(f.name)
    m = {k: float(v) for k, v in re.findall(r'^(q2end|q1end|tck2q)\s*=\s*([-+0-9.eE]+)', out, re.M)}
    assert abs(m['q1end'] - (0 if fall else vdd)) < vdd / 4, f'launch flop did not switch: {m}'
    return abs(m['q2end'] - (vdd if fall else 0)) > vdd / 2, m.get('tck2q')


def critical(job):
    """Critical skew in ns (bisection to 2 ps), and clk->Q at zero skew."""
    lib, temp, vdd, slew, fall, seed, glob, mm = job
    lo, hi = 0.0, 2.0
    if simulate(lib, temp, vdd, slew, lo, fall, seed, glob, mm)[0]:
        return -1.0, None
    assert simulate(lib, temp, vdd, slew, hi, fall, seed, glob, mm)[0], 'no failure even at 2 ns skew'
    while hi - lo > 0.002:
        mid = (lo + hi) / 2
        if simulate(lib, temp, vdd, slew, mid, fall, seed, glob, mm)[0]:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2, simulate(lib, temp, vdd, slew, 0, fall, seed, glob, mm)[1]


def main():
    os.makedirs(TMP, exist_ok=True)
    workers = os.cpu_count() or 4
    ff_skew = CORNERS['max_ff_n40C_3v60'][4]
    fail = []
    if sys.argv[4] == 'pvt':
        jobs, rows = [], []
        for name, (lib, temp, vdd, slew, skew) in CORNERS.items():
            for fall in (True, False):
                jobs.append((lib, temp, vdd, slew, fall, None, 0, 0))
                rows.append((name, fall, ff_skew if skew is None else skew))
        with Pool(workers) as p:
            res = p.map(critical, jobs)
        print(f"{'corner':18s} {'data':5s} {'clk->Q ps':>9s} {'critical skew ps':>16s} {'STA skew ps':>11s} {'margin ps':>9s}")
        for (name, fall, skew), (crit, t) in zip(rows, res):
            margin = (crit - skew) * 1000
            print(f"{name:18s} {'fall' if fall else 'rise':5s} {t * 1e12 if t else float('nan'):9.0f} "
                  f"{crit * 1000:16.0f} {skew * 1000:11.0f} {margin:9.0f}")
            if margin <= 0:
                fail.append(f'{name} {"fall" if fall else "rise"}: margin {margin:.0f} ps')
    else:
        corner, n, glob = sys.argv[5], int(sys.argv[6]), int(sys.argv[7])
        lib, temp, vdd, slew, skew = CORNERS[corner]
        skew = ff_skew if skew is None else skew
        jobs = [(lib, temp, vdd, slew, fall, seed, glob, 1) for seed in range(1, n + 1) for fall in (True, False)]
        with Pool(workers) as p:
            res = p.map(critical, jobs)
        crits = [c * 1000 for c, _ in res]
        bad = sum(c <= skew * 1000 for c in crits)
        mean, sd = statistics.mean(crits), statistics.stdev(crits)
        print(f'MC {corner} (models {lib}, global variation {"on" if glob else "off"}, mismatch on): {n} samples x '
              f'rising/falling data = {len(crits)} bisections')
        print(f'  critical skew ps: mean {mean:.1f}, sd {sd:.1f}, min {min(crits):.1f}, max {max(crits):.1f}')
        print(f'  margin over the STA skew {skew * 1000:.0f} ps: worst sample {min(crits) - skew * 1000:.1f} ps, '
              f'mean - 4.5 sd {mean - 4.5 * sd - skew * 1000:.1f} ps; samples failing at the STA skew: {bad}/{len(crits)}')
        if bad:
            fail.append(f'{bad} samples fail')
        if sd == 0:
            fail.append('no spread: the statistical models are not active')
    for x in fail:
        print('FAIL', x)
    print('== SPICE', 'FAIL' if fail else 'PASS')
    return 1 if fail else 0


if __name__ == '__main__':
    sys.exit(main())
