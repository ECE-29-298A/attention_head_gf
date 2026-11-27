#!/usr/bin/env python3
"""Build a LAYERS_RC override that changes only global-route-based estimates at the slow corners.

usage: make_lrc.py <out.json> <scale> [extra_set_json]
  - SIGNAL_WIRE_RC_LAYERS = CLOCK_WIRE_RC_LAYERS = [Metal5]; Metal5 gets, at every corner, exactly the RC that
    LibreLane's set_wire_rc averages today over Metal2..Metal5 (DumpRCValues "Signal Avg": 0.27516234 ohm/um,
    6.4324e-05 pF/um). Placement-based estimates (post-GPL repair, CTS) are therefore unchanged. The design
    never routes on Metal5 (RT_MAX_LAYER Metal4), so Metal5's value never enters a global-route estimate.
  - Metal1..Metal4 at *_tt_* and *_ff_*: the nominal tech-LEF values (what every corner uses today).
  - Metal1..Metal4 at max_ss/nom_ss/min_ss: <scale> x the per-layer RCX fit of the reference run
    (analysis/ref_17808ff/layer_cap_fit.json, no-via fit); resistance = that corner's tech-LEF RPERSQ / width.
"""
import json, sys
out, scale = sys.argv[1], float(sys.argv[2])
extra = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
fit = json.load(open('/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/postsignoff/waived/analysis/ref_17808ff/layer_cap_fit.json'))
AVG = {"res": 0.27516234, "cap": 6.4324e-05}
NOM = {"Metal1": {"res": 0.3913043, "cap": 9.2e-05}, "Metal2": {"res": 0.3214286, "cap": 8.4e-05},
       "Metal3": {"res": 0.3214286, "cap": 7.84e-05}, "Metal4": {"res": 0.3214286, "cap": 7.756e-05}}
RPSQ = {'max': 0.104, 'nom': 0.090, 'min': 0.076}
lrc = {}
for grp in ['*_tt_*', '*_ff_*']:
    lrc[grp] = dict(NOM, Metal5=AVG)
for kind in ['max', 'nom', 'min']:
    f = fit[f'{kind}_ss_125C_3v00']['novia']
    c2, c3, c4 = (float('%.4g' % (scale * f[k])) for k in ('M2', 'M3', 'M4'))
    r1, rn = round(RPSQ[kind] / 0.23, 7), round(RPSQ[kind] / 0.28, 7)
    lrc[f'{kind}_ss_*'] = {"Metal1": {"res": r1, "cap": c2}, "Metal2": {"res": rn, "cap": c2},
                           "Metal3": {"res": rn, "cap": c3}, "Metal4": {"res": rn, "cap": c4}, "Metal5": AVG}
s = {"SIGNAL_WIRE_RC_LAYERS": ["Metal5"], "CLOCK_WIRE_RC_LAYERS": ["Metal5"], "LAYERS_RC": lrc}
s.update(extra)
json.dump({"set": s}, open(out, 'w'), indent=1)
print(json.dumps(lrc['max_ss_*']))
