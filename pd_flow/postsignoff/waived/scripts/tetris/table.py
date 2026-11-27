#!/usr/bin/env python3
"""One line per trial from trials/<tag>/summary.json (measured), area delta against the 17808ff reference."""
import json, os, sys
WV = '/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/postsignoff/waived'
REF = 43295.9
print(f"{'tag':16s} {'rc':>2s} {'area':>9s} {'d':>7s} {'slew mx/nm/mn':>13s} {'9c':>3s} {'cap':>3s} {'fo':>3s} {'setup':>7s} {'hold':>6s} {'drc':>3s} {'lvs':>3s} {'ant':>3s} {'R65':>3s} chk")
for t in sys.argv[1:]:
    d = os.path.join(WV, 'trials', t)
    try: s = json.load(open(os.path.join(d, 'summary.json')))
    except Exception: print(f'{t:16s} no summary'); continue
    rc = open(os.path.join(d, 'rc')).read().strip() if os.path.exists(os.path.join(d, 'rc')) else '?'
    sl = s['slew']; a = s['area_stdcell']
    nine = sum(1 for k, v in sl.items() if k != 'overall' and v == 0)
    chk = ''
    for f in ('check_mgp.txt', 'check_frozen.txt'):
        p = os.path.join(d, f)
        if os.path.exists(p): chk = open(p).read().strip().split('->')[-1].strip()
    g = lambda k: s.get(k)
    print(f"{t:16s} {rc:>2s} {a:9.1f} {a - REF:+7.1f} {str(sl.get('max_ss_125C_3v00'))+'/'+str(sl.get('nom_ss_125C_3v00'))+'/'+str(sl.get('min_ss_125C_3v00')):>13s} "
          f"{nine:>3d} {str(s['cap']['overall']):>3s} {str(s['fanout']['overall']):>3s} {(g('setup_ws_min') or 0):7.3f} {(g('hold_ws_min') or 0):6.4f} "
          f"{str(g('route__drc_errors')):>3s} {str(g('design__lvs_error__count')):>3s} {str(g('antenna__violating__nets')):>3s} {str(g('flow__warnings__count:RSZ-0065')):>3s} {chk}")
