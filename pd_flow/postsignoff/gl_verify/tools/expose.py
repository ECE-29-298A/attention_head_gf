#!/usr/bin/env python3
"""Copy a netlist (Yosys view) and expose internal nets of tt_um_attention_head_gf as extra output ports.

usage: expose.py <in_fv.v> <out.v> name=net [name=net ...]
  net is written as in the netlist without the backslash (e.g. core.state[0], _0164_).
Only the top module text is changed: ports `name` are appended and driven by `assign name = \\net ;`.
"""
import re
import sys

src, dst = sys.argv[1], sys.argv[2]
pairs = [a.split("=", 1) for a in sys.argv[3:]]
s = open(src).read()
m = re.search(r"module tt_um_attention_head_gf\s*\(", s)
assert m, "top module not found"
names = ", ".join(n for n, _ in pairs)
s = s[:m.end()] + names + ",\n    " + s[m.end():]
end = s.index("endmodule", m.end())
decl = "".join(f" output {n};\n assign {n} = " + (f"\\{net} " if not re.fullmatch(r"[A-Za-z_]\w*", net) else net) + ";\n"
               for n, net in pairs)
s = s[:end] + decl + s[end:]
open(dst, "w").write(s)
print(f"exposed {len(pairs)} nets")
