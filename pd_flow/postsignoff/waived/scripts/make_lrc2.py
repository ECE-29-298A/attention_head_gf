#!/usr/bin/env python3
"""Build a LAYERS_RC override that leaves placement-based estimates exactly as today and calibrates
global-route-based estimates at the three slow corners to the signoff RCX.

usage: make_lrc2.py <out.json> <scale> [extra_set_json]

Today (no LAYERS_RC) LibreLane runs `set_wire_rc -signal/-clock -layers {Metal2 Metal3 Metal4 Metal5}`, which
averages the horizontal layers (Metal3, Metal5) and the vertical layers (Metal2, Metal4) of the nominal tech LEF:
  H: 0.22889610 ohm/um, 4.7868e-05 pF/um      V: 0.32142857 ohm/um, 8.078e-05 pF/um
This override sets SIGNAL_WIRE_RC_LAYERS = CLOCK_WIRE_RC_LAYERS = [Metal4, Metal5] and gives, at EVERY corner,
Metal5 (horizontal, never routed: RT_MAX_LAYER is Metal4) exactly today's H average and Metal4 (vertical) exactly
today's V average, so post-GPL repair and CTS see today's placement estimates.
Global-route estimates use the per-layer values of the layers the routes are on:
  *_tt_*, *_ff_*            Metal1..Metal3 = nominal tech LEF (as today)
  max_ss_*, nom_ss_*, min_ss_*   Metal1..Metal3 = <scale> x the per-layer RCX fit of the reference run
                                 (analysis/ref_17808ff/layer_cap_fit.json, no-via fit; Metal1 takes Metal2's value);
                                 resistance = that corner's tech-LEF RPERSQ / width.
Metal4 is held at today's V average at every corner (it carries 2.6 % of the routed length in the reference).
"""
import json, sys
out, scale = sys.argv[1], float(sys.argv[2])
extra = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
fit = json.load(open('/Users/samuelzhang/Desktop/2B ECE/attention_head_gf/pd_flow/postsignoff/waived/analysis/ref_17808ff/layer_cap_fit.json'))
H = {"res": 0.2288961, "cap": 4.7868e-05}
V = {"res": 0.3214286, "cap": 8.078e-05}
NOM = {"Metal1": {"res": 0.3913043, "cap": 9.2e-05}, "Metal2": {"res": 0.3214286, "cap": 8.4e-05},
       "Metal3": {"res": 0.3214286, "cap": 7.84e-05}}
RPSQ = {'max': 0.104, 'nom': 0.090, 'min': 0.076}
lrc = {}
for grp in ['*_tt_*', '*_ff_*']:
    lrc[grp] = dict(NOM, Metal4=V, Metal5=H)
for kind in ['max', 'nom', 'min']:
    f = fit[f'{kind}_ss_125C_3v00']['novia']
    c2, c3 = (float('%.4g' % (scale * f[k])) for k in ('M2', 'M3'))
    r1, rn = round(RPSQ[kind] / 0.23, 7), round(RPSQ[kind] / 0.28, 7)
    lrc[f'{kind}_ss_*'] = {"Metal1": {"res": r1, "cap": c2}, "Metal2": {"res": rn, "cap": c2},
                           "Metal3": {"res": rn, "cap": c3}, "Metal4": V, "Metal5": H}
s = {"SIGNAL_WIRE_RC_LAYERS": ["Metal4", "Metal5"], "CLOCK_WIRE_RC_LAYERS": ["Metal4", "Metal5"], "LAYERS_RC": lrc}
s.update(extra)
json.dump({"set": s}, open(out, 'w'), indent=1)
print(json.dumps(lrc['max_ss_*']))
