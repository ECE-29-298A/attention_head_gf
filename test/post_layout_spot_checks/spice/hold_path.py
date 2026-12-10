"""SPICE hold check of the tightest hold path.

The path is _2128_ -> _2108_ (core.mac.ring), a dffq_1 driving a dffq_1
directly. STA slack 0.116 ns at max_ff_n40C_3v60, after 0.25 ns clock
uncertainty.

usage: hold_path.py <out_dir> <ngspice_dir> <dffq_1.spice> pvt
       hold_path.py <out_dir> <ngspice_dir> <dffq_1.spice> mc <corner> <N>
                    <global 0|1>

The deck: launch flop clocked at 5 ns and 20 ns; its D changes at 10 ns,
so its Q switches just after the 20 ns edge; the capture flop's clock is
the same edge delayed by `skew`. The capture flop must keep the OLD value.
Bisection finds the critical skew (the smallest that makes the capture
flop take the new value). The margin is the critical skew minus STA's
effective skew on this path (capture minus launch clock arrival, less the
reconvergence-pessimism credit). The cell netlists are the library's
schematics, with no layout parasitics: they switch faster than the
Liberty model, which is the pessimistic direction for hold.
Gated: every margin > 0; in mc mode, no sample fails at the STA skew.
"""
import os
import re
import statistics
import subprocess
import sys
import tempfile
from multiprocessing import Pool

OUTPUT_DIRECTORY, NGSPICE_DIRECTORY, FLOP_NETLIST = (sys.argv[1], sys.argv[2],
                                                     sys.argv[3])
TEMPORARY_DIRECTORY = os.path.join(OUTPUT_DIRECTORY, 'tmp')
# name: (model lib, temperature C, VDD, clock slew ns at the flops,
#        STA effective skew ns or None = use ff's)
CORNERS = {
    'max_ff_n40C_3v60': ('ff', -40, 3.6, 0.31, 0.131 - 0.0665),
    'nom_tt_025C_3v30': ('typical', 25, 3.3, 0.49, 0.2066 - 0.1069),
    'max_ss_125C_3v00': ('ss', 125, 3.0, 0.94, 0.4138 - 0.2105),
    'fs_n40C_3v60': ('fs', -40, 3.6, 0.31, None),
    'sf_n40C_3v60': ('sf', -40, 3.6, 0.31, None),
    'ff_125C_3v60': ('ff', 125, 3.6, 0.31, None),
    'ff_n40C_3v00': ('ff', -40, 3.0, 0.31, None),
}
MEASUREMENT = re.compile(r'^(q2end|q1end|tck2q)\s*=\s*([-+0-9.eE]+)', re.M)


def deck(model_library, temperature, supply, slew, skew, falling_data, seed,
         global_variation, mismatch):
    """Return the ngspice deck of the launch -> capture flop pair."""
    if falling_data:
        data_before, data_after = supply, 0
    else:
        data_before, data_after = 0, supply
    seed_option = '.options seed=' + str(seed) if seed is not None else ''
    edge = 'fall' if falling_data else 'rise'
    return f"""* hold path: launch dffq_1 -> capture dffq_1
.include {NGSPICE_DIRECTORY}/design.ngspice
.param sw_stat_global={global_variation} sw_stat_mismatch={mismatch}
.lib {NGSPICE_DIRECTORY}/sm141064.ngspice {model_library}
.include {FLOP_NETLIST}
{seed_option}
.temp {temperature}
VDD vdd 0 {supply}
VSS vss 0 0
VD d1 0 PWL(0 {data_before} 10n {data_before} 10.2n {data_after})
VC1 ck1 0 PULSE(0 {supply} 5n {slew}n {slew}n 5n 15n)
VC2 ck2 0 PULSE(0 {supply} {5 + skew:.5f}n {slew}n {slew}n 5n 15n)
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
meas tran tck2q trig v(ck1) val={supply / 2} rise=2 targ v(q1) val={supply / 2} {edge}=1
quit
.endc
.end
"""  # noqa: E501 (one SPICE statement per line)


def simulate(model_library, temperature, supply, slew, skew, falling_data,
             seed=None, global_variation=0, mismatch=0):
    """Run one deck.

    Returns (capture took the new value, launch clk->Q in s).
    """
    with tempfile.NamedTemporaryFile('w', suffix='.sp', delete=False,
                                     dir=TEMPORARY_DIRECTORY) as deck_file:
        deck_file.write(deck(model_library, temperature, supply, slew, skew,
                             falling_data, seed, global_variation, mismatch))
    output = subprocess.run(['ngspice', '-b', deck_file.name],
                            capture_output=True, text=True).stdout
    os.unlink(deck_file.name)
    measurements = {}
    for name, value in MEASUREMENT.findall(output):
        measurements[name] = float(value)
    launch_final = 0 if falling_data else supply
    assert abs(measurements['q1end'] - launch_final) < supply / 4, (
        f'launch flop did not switch: {measurements}')
    capture_old = supply if falling_data else 0
    took_new_value = abs(measurements['q2end'] - capture_old) > supply / 2
    return took_new_value, measurements.get('tck2q')


def critical_skew(job):
    """Critical skew in ns (bisection to 2 ps), and clk->Q at zero skew."""
    (model_library, temperature, supply, slew, falling_data, seed,
     global_variation, mismatch) = job

    def fails_at(skew):
        """Return whether the capture flop takes the new value."""
        return simulate(model_library, temperature, supply, slew, skew,
                        falling_data, seed, global_variation, mismatch)[0]

    low, high = 0.0, 2.0
    if fails_at(low):
        return -1.0, None
    assert fails_at(high), 'no failure even at 2 ns skew'
    while high - low > 0.002:
        middle = (low + high) / 2
        if fails_at(middle):
            high = middle
        else:
            low = middle
    clock_to_q = simulate(model_library, temperature, supply, slew, 0,
                          falling_data, seed, global_variation, mismatch)[1]
    return (low + high) / 2, clock_to_q


def main():
    """Run the PVT or Monte Carlo check and print the report."""
    os.makedirs(TEMPORARY_DIRECTORY, exist_ok=True)
    workers = os.cpu_count() or 4
    ff_skew = CORNERS['max_ff_n40C_3v60'][4]
    failures = []
    if sys.argv[4] == 'pvt':
        jobs, rows = [], []
        for name, (model_library, temperature, supply, slew,
                   skew) in CORNERS.items():
            for falling_data in (True, False):
                jobs.append((model_library, temperature, supply, slew,
                             falling_data, None, 0, 0))
                rows.append((name, falling_data,
                             ff_skew if skew is None else skew))
        with Pool(workers) as pool:
            results = pool.map(critical_skew, jobs)
        print(f"{'corner':18s} {'data':5s} {'clk->Q ps':>9s} "
              f"{'critical skew ps':>16s} {'STA skew ps':>11s} "
              f"{'margin ps':>9s}")
        for (name, falling_data, skew), (critical, clock_to_q) in zip(
                rows, results):
            margin = (critical - skew) * 1000
            data_edge = 'fall' if falling_data else 'rise'
            if clock_to_q:
                clock_to_q_ps = clock_to_q * 1e12
            else:
                clock_to_q_ps = float('nan')
            print(f"{name:18s} {data_edge:5s} {clock_to_q_ps:9.0f} "
                  f"{critical * 1000:16.0f} {skew * 1000:11.0f} "
                  f"{margin:9.0f}")
            if margin <= 0:
                failures.append(f'{name} {data_edge}: margin {margin:.0f} ps')
    else:
        corner = sys.argv[5]
        sample_count = int(sys.argv[6])
        global_variation = int(sys.argv[7])
        model_library, temperature, supply, slew, skew = CORNERS[corner]
        skew = ff_skew if skew is None else skew
        jobs = []
        for seed in range(1, sample_count + 1):
            for falling_data in (True, False):
                jobs.append((model_library, temperature, supply, slew,
                             falling_data, seed, global_variation, 1))
        with Pool(workers) as pool:
            results = pool.map(critical_skew, jobs)
        critical_skews_ps = []
        for critical, _ in results:
            critical_skews_ps.append(critical * 1000)
        failing_count = 0
        for critical in critical_skews_ps:
            if critical <= skew * 1000:
                failing_count += 1
        mean = statistics.mean(critical_skews_ps)
        deviation = statistics.stdev(critical_skews_ps)
        variation = "on" if global_variation else "off"
        print(f'MC {corner} (models {model_library}, global variation '
              f'{variation}, mismatch on): {sample_count} samples x '
              f'rising/falling data = {len(critical_skews_ps)} bisections')
        print(f'  critical skew ps: mean {mean:.1f}, sd {deviation:.1f}, '
              f'min {min(critical_skews_ps):.1f}, '
              f'max {max(critical_skews_ps):.1f}')
        print(f'  margin over the STA skew {skew * 1000:.0f} ps: worst sample '
              f'{min(critical_skews_ps) - skew * 1000:.1f} ps, '
              f'mean - 4.5 sd {mean - 4.5 * deviation - skew * 1000:.1f} ps; '
              f'samples failing at the STA skew: '
              f'{failing_count}/{len(critical_skews_ps)}')
        if failing_count:
            failures.append(f'{failing_count} samples fail')
        if deviation == 0:
            failures.append('no spread: the statistical models are not '
                            'active')
    for failure in failures:
        print('FAIL', failure)
    print('== SPICE', 'FAIL' if failures else 'PASS')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
