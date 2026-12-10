"""Reset-release (RDC) proof on the RTL's next-state function.

run_rdc.sh turns the flattened RTL into comb.v with yosys `expose -evert-dff`: every register's Q is an
input port `\\<reg>.q` and its next value an output `\\<reg>.d`. This script unrolls it:

  s0 --rst--> s1 --rst--> s2 --rst--> s3      3 reset cycles from any power-up state s0, any inputs,
                                               CS# high (the documented reset: rst_n low, CS# high, 3 clk)
  a = next(s3, rst_n=1, ena=1, inputs I)      reset releases at this edge
  b = next(s3, rst_n=0, ena=1, inputs I)      reset releases one edge later

1. Reset-determined bits D: the bits of s3 that are equal for every s0 and every input sequence. Found by
   repeated SAT: start with all bits, ask for two reset sequences whose s3 differ inside D, drop the bits
   that differ, until UNSAT. Every dropped bit has a witness that it is free after reset.
2. Release proof (gated): (a ^ b) & D == 0. A flop that resolves the asynchronous release of rst_n one
   cycle late takes its value from b, the others from a; since they agree on every reset-determined bit,
   any mix is the same state. The other bits hold power-up values after reset anyway; the formal power-up
   proof (pd_flow/postsignoff/gl_test/formal, branch physical-design) covers any values there.
3. Negative control (gated): the same proof over ALL bits must fail (pos and nibble run only out of reset),
   which shows the proof can see a difference.
"""
import os
import re
import subprocess
import sys

out = sys.argv[1]
os.chdir(out)
src = open('comb.v').read()
head = src[src.index('module comb('):]
names = {x.strip() for x in head[len('module comb('):head.index(');')].replace('\n', ' ').split(',')}
ports = [(m.group(1), int(m.group(3) or 0) + 1, m.group(4)) for m in
         re.finditer(r'^\s*(input|output)\s*(\[(\d+):0\])?\s*(\\\S+|\w+)\s*;', head, re.M) if m.group(4) in names]
state = [(w, n[1:-2]) for d, w, n in ports if d == 'input' and n.endswith('.q')]
assert state and {n for _, n in state} == {n[1:-2] for d, w, n in ports if d == 'output' and n.endswith('.d')}
assert sorted(n for d, w, n in ports if d == 'input' and not n.endswith('.q')) == ['clk', 'ena', 'rst_n', 'ui_in', 'uio_in']
offs, W = [], 0
for w, n in state:
    offs.append(W)
    W += w


def inst(name, sin, sout, rst, ena, ui, uio):
    c = [f'.\\{n}.q ({sin}[{o + w - 1}:{o}])' for o, (w, n) in zip(offs, state)]
    c += [f'.\\{n}.d ({sout}[{o + w - 1}:{o}])' for o, (w, n) in zip(offs, state)]
    c += [f'.rst_n({rst})', f'.ena({ena})', f'.ui_in({ui})', f'.uio_in({uio})', ".clk(1'b0)"]
    return f'  comb {name} (\n    ' + ',\n    '.join(c) + ');\n'


def cs_high(u):
    return f"{{{u}[7:3],1'b1,{u}[1:0]}}"


def write(mask):
    bits = ''.join('1' if b in mask else '0' for b in reversed(range(W)))
    v = (f'module rdc(input [{W - 1}:0] s0, t0, input [7:0] u1,u2,u3,uA,v1,v2,v3,vA,x1,x2,x3,y1,y2,y3,\n'
         f'  input e1,e2,e3,f1,f2,f3, output det, ok, output [{W - 1}:0] ddiff, diff);\n'
         f'  wire [{W - 1}:0] s1,s2,s3,t1,t2,t3,a,b;\n')
    for i in (1, 2, 3):
        v += inst(f'rs{i}', f's{i - 1}', f's{i}', "1'b0", f'e{i}', cs_high(f'u{i}'), f'v{i}')
        v += inst(f'rt{i}', f't{i - 1}', f't{i}', "1'b0", f'f{i}', cs_high(f'x{i}'), f'y{i}')
    v += inst('ra', 's3', 'a', "1'b1", "1'b1", cs_high('uA'), 'vA')
    v += inst('rb', 's3', 'b', "1'b0", "1'b1", cs_high('uA'), 'vA')
    v += (f"  wire [{W - 1}:0] D = {W}'b{bits};\n  assign ddiff = s3 ^ t3;\n  assign diff = a ^ b;\n"
          "  assign det = (ddiff & D) == 0;\n  assign ok = (diff & D) == 0;\nendmodule\n")
    open('rdc.v', 'w').write(v)


def prove(prop):
    """None if prop holds; else the counterexample's bit vector of ddiff (det) or diff (ok), LSB first."""
    r = subprocess.run(['yosys', '-p', 'read_verilog comb.v rdc.v; prep -top rdc; flatten; opt -fast; '
                        f'sat -prove {prop} 1 -set-def-inputs -show-outputs'], capture_output=True, text=True).stdout
    if 'SAT proof finished - no model found: SUCCESS!' in r:
        return None
    m = re.search(r'\\' + ('ddiff' if prop == 'det' else 'diff') + r'\s+--\s+--\s+([01]+)', r)
    assert m, 'yosys sat gave neither a proof nor a model'
    return m.group(1)[::-1]


def named(bits):
    return '; '.join(f'{n}{[i for i in range(w) if bits[o + i] == "1"]}' for o, (w, n) in zip(offs, state)
                     if any(bits[o + i] == '1' for i in range(w)))


print(f'next-state function: {len(state)} registers, {W} bits')
D, rounds = set(range(W)), 0
while True:
    write(D)
    cx = prove('det')
    rounds += 1
    if cx is None:
        break
    D -= {i for i in D if cx[i] == '1'}
print(f'reset-determined bits: {len(D)} of {W} ({rounds} SAT rounds)')
for o, (w, n) in zip(offs, state):
    k = sum(1 for i in range(o, o + w) if i in D)
    if k:
        print(f'  {n:34s} {k:3d}/{w}')
fail = []
cx = prove('ok')
if cx is None:
    print('PASS  release proof: every reset-determined bit is the same whether reset releases at this edge or the next')
else:
    print('FAIL  release proof: differs in', named(cx))
    fail.append('release')
write(set(range(W)))
cx = prove('ok')
if cx is None:
    print('FAIL  negative control: the all-bits version proved, so the proof cannot see a difference')
    fail.append('negctl')
else:
    print('PASS  negative control: the all-bits version fails as it must, in', named(cx))
print('== RDC', 'FAIL' if fail else 'PASS')
sys.exit(1 if fail else 0)
