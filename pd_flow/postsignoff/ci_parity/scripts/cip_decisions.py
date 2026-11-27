#!/usr/bin/env python3
"""Check a run's final/metrics.json against the user's signoff decisions.

  D13  max-cap violations 0 at every one of the 9 corners
  D6   setup and hold worst slack >= 0 at every corner; route DRC, Magic DRC,
       illegal overlap, LVS errors and antenna violations all 0
  D2   max-slew and max-fanout violation counts not above the baseline band
       (381 and 11, the baseline harden's design-wide counts)

Usage: cip_decisions.py RUN_DIR [--label L] [--json OUT.json]
Exit 0 if every decision holds, 1 otherwise.
"""
import argparse, json, os, sys

CORNERS = ['nom_tt_025C_3v30', 'nom_ss_125C_3v00', 'nom_ff_n40C_3v60',
           'min_tt_025C_3v30', 'min_ss_125C_3v00', 'min_ff_n40C_3v60',
           'max_tt_025C_3v30', 'max_ss_125C_3v00', 'max_ff_n40C_3v60']
SLEW_BAND, FANOUT_BAND = 381, 11


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('run'); ap.add_argument('--label', default=None); ap.add_argument('--json')
    a = ap.parse_args()
    m = json.load(open(os.path.join(a.run, 'final', 'metrics.json')))
    checks = []

    def add(dec, name, val, ok, rule):
        checks.append({'decision': dec, 'check': name, 'value': val, 'rule': rule, 'pass': bool(ok)})

    for c in CORNERS:
        v = m.get(f'design__max_cap_violation__count__corner:{c}')
        add('D13', f'max-cap violations {c}', v, v == 0, '== 0')
    v = m.get('design__max_cap_violation__count')
    add('D13', 'max-cap violations (design)', v, v == 0, '== 0')
    for c in CORNERS:
        s = m.get(f'timing__setup__ws__corner:{c}')
        h = m.get(f'timing__hold__ws__corner:{c}')
        add('D6', f'setup WS {c} (ns)', s, s is not None and s >= 0, '>= 0')
        add('D6', f'hold WS {c} (ns)', h, h is not None and h >= 0, '>= 0')
    for k in ['route__drc_errors', 'magic__drc_error__count', 'magic__illegal_overlap__count',
              'design__lvs_error__count', 'antenna__violating__nets', 'antenna__violating__pins',
              'route__antenna_violation__count']:
        v = m.get(k)
        add('D6', k, v, v == 0, '== 0')
    v = m.get('design__max_slew_violation__count')
    add('D2', 'max-slew violations (design)', v, v is not None and v <= SLEW_BAND, f'<= {SLEW_BAND}')
    v = m.get('design__max_fanout_violation__count')
    add('D2', 'max-fanout violations (design)', v, v is not None and v <= FANOUT_BAND, f'<= {FANOUT_BAND}')
    ok = all(c['pass'] for c in checks)
    res = {'run': os.path.abspath(a.run), 'label': a.label,
           'area_stdcell_um2': m.get('design__instance__area__stdcell'),
           'all_pass': ok, 'checks': checks}
    print(f"run {res['run']}  std-cell area {res['area_stdcell_um2']} um2  -> {'ALL PASS' if ok else 'FAIL'}")
    print('| Decision | Check | Value | Rule | Pass |')
    print('|---|---|---:|---|---|')
    for c in checks:
        v = c['value']
        vs = f'{v:.4f}' if isinstance(v, float) else str(v)
        print(f"| {c['decision']} | {c['check']} | {vs} | {c['rule']} | {'yes' if c['pass'] else '**NO**'} |")
    if a.json:
        json.dump(res, open(a.json, 'w'), indent=1)
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
