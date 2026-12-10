"""Reset-release (RDC) proof on the RTL's next-state function.

run_rdc.sh turns the flattened RTL into comb.v with yosys
`expose -evert-dff`: every register's Q is an input port `\\<reg>.q` and
its next value an output `\\<reg>.d`. This script unrolls it:

  s0 --rst--> s1 --rst--> s2 --rst--> s3
      3 reset cycles from any power-up state s0, any inputs, CS# high (the
      documented reset: rst_n low, CS# high, 3 clk)
  a = next(s3, rst_n=1, ena=1, inputs I)      reset releases at this edge
  b = next(s3, rst_n=0, ena=1, inputs I)      reset releases one edge later

1. Reset-determined bits D: the bits of s3 that are equal for every s0 and
   every input sequence. Found by repeated SAT: start with all bits, ask
   for two reset sequences whose s3 differ inside D, drop the bits that
   differ, until UNSAT. Every dropped bit has a witness that it is free
   after reset.
2. Release proof (gated): (a ^ b) & D == 0. A flop that resolves the
   asynchronous release of rst_n one cycle late takes its value from b,
   the others from a; since they agree on every reset-determined bit, any
   mix is the same state. The other bits hold power-up values after reset
   anyway; the formal power-up proof (pd_flow/postsignoff/gl_test/formal,
   branch physical-design) covers any values there.
3. Negative control (gated): the same proof over ALL bits must fail (pos
   and nibble run only out of reset), which shows the proof can see a
   difference.
"""
import os
import re
import subprocess
import sys

PORT_PATTERN = re.compile(
    r'^\s*(input|output)\s*(\[(\d+):0\])?\s*(\\\S+|\w+)\s*;', re.M)


def read_ports(source):
    """Return the ports of module comb as (direction, width, name)."""
    head = source[source.index('module comb('):]
    header = head[len('module comb('):head.index(');')]
    header_names = set()
    for name in header.replace('\n', ' ').split(','):
        header_names.add(name.strip())
    ports = []
    for match in PORT_PATTERN.finditer(head):
        if match.group(4) in header_names:
            width = int(match.group(3) or 0) + 1
            ports.append((match.group(1), width, match.group(4)))
    return ports


output_directory = sys.argv[1]
os.chdir(output_directory)
ports = read_ports(open('comb.v').read())
# Registers as (width, name): `\<name>.q` inputs, `\<name>.d` outputs.
state = []
next_state_names = set()
other_inputs = []
for direction, width, name in ports:
    if direction == 'input' and name.endswith('.q'):
        state.append((width, name[1:-2]))
    elif direction == 'output' and name.endswith('.d'):
        next_state_names.add(name[1:-2])
    elif direction == 'input':
        other_inputs.append(name)
state_names = set()
for _, name in state:
    state_names.add(name)
assert state and state_names == next_state_names
assert sorted(other_inputs) == ['clk', 'ena', 'rst_n', 'ui_in', 'uio_in']
# Bit offset of each register in the packed state vector.
offsets, state_width = [], 0
for width, name in state:
    offsets.append(state_width)
    state_width += width


def instance(name, state_in, state_out, reset_n, enable, ui, uio):
    """Return one instance of comb mapping state_in to state_out."""
    connections = []
    for offset, (width, register) in zip(offsets, state):
        connections.append(f'.\\{register}.q '
                           f'({state_in}[{offset + width - 1}:{offset}])')
    for offset, (width, register) in zip(offsets, state):
        connections.append(f'.\\{register}.d '
                           f'({state_out}[{offset + width - 1}:{offset}])')
    connections += [f'.rst_n({reset_n})', f'.ena({enable})',
                    f'.ui_in({ui})', f'.uio_in({uio})', ".clk(1'b0)"]
    return f'  comb {name} (\n    ' + ',\n    '.join(connections) + ');\n'


def chip_select_high(ui):
    """Return ui with bit 2 (CS#) forced high."""
    return f"{{{ui}[7:3],1'b1,{ui}[1:0]}}"


def write_harness(mask):
    """Write rdc.v, whose properties use the bit set `mask` as D."""
    mask_bits = ''
    for bit in reversed(range(state_width)):
        mask_bits += '1' if bit in mask else '0'
    verilog = (
        f'module rdc(input [{state_width - 1}:0] s0, t0, '
        f'input [7:0] u1,u2,u3,uA,v1,v2,v3,vA,x1,x2,x3,y1,y2,y3,\n'
        f'  input e1,e2,e3,f1,f2,f3, output det, ok, '
        f'output [{state_width - 1}:0] ddiff, diff);\n'
        f'  wire [{state_width - 1}:0] s1,s2,s3,t1,t2,t3,a,b;\n')
    # Two independent reset sequences, s and t.
    for cycle in (1, 2, 3):
        verilog += instance(f'rs{cycle}', f's{cycle - 1}', f's{cycle}',
                            "1'b0", f'e{cycle}',
                            chip_select_high(f'u{cycle}'), f'v{cycle}')
        verilog += instance(f'rt{cycle}', f't{cycle - 1}', f't{cycle}',
                            "1'b0", f'f{cycle}',
                            chip_select_high(f'x{cycle}'), f'y{cycle}')
    # Reset released at this edge (a) or the next (b).
    verilog += instance('ra', 's3', 'a', "1'b1", "1'b1",
                        chip_select_high('uA'), 'vA')
    verilog += instance('rb', 's3', 'b', "1'b0", "1'b1",
                        chip_select_high('uA'), 'vA')
    verilog += (f"  wire [{state_width - 1}:0] D = "
                f"{state_width}'b{mask_bits};\n"
                "  assign ddiff = s3 ^ t3;\n  assign diff = a ^ b;\n"
                "  assign det = (ddiff & D) == 0;\n"
                "  assign ok = (diff & D) == 0;\nendmodule\n")
    open('rdc.v', 'w').write(verilog)


def prove(property_name):
    """Prove `det` or `ok` with yosys sat.

    Returns None if it holds; else the counterexample's bit vector of
    ddiff (det) or diff (ok), LSB first.
    """
    output = subprocess.run(
        ['yosys', '-p', 'read_verilog comb.v rdc.v; prep -top rdc; '
                        'flatten; opt -fast; '
                        f'sat -prove {property_name} 1 -set-def-inputs '
                        f'-show-outputs'],
        capture_output=True, text=True).stdout
    if 'SAT proof finished - no model found: SUCCESS!' in output:
        return None
    signal = 'ddiff' if property_name == 'det' else 'diff'
    model = re.search(r'\\' + signal + r'\s+--\s+--\s+([01]+)', output)
    assert model, 'yosys sat gave neither a proof nor a model'
    return model.group(1)[::-1]


def named_bits(bits):
    """Name the set bits of a state vector, register by register."""
    descriptions = []
    for offset, (width, register) in zip(offsets, state):
        set_bits = []
        for bit in range(width):
            if bits[offset + bit] == '1':
                set_bits.append(bit)
        if set_bits:
            descriptions.append(f'{register}{set_bits}')
    return '; '.join(descriptions)


print(f'next-state function: {len(state)} registers, {state_width} bits')
# 1. Shrink D until no two reset sequences differ inside it.
determined_bits, rounds = set(range(state_width)), 0
while True:
    write_harness(determined_bits)
    counterexample = prove('det')
    rounds += 1
    if counterexample is None:
        break
    differing_bits = set()
    for bit in determined_bits:
        if counterexample[bit] == '1':
            differing_bits.add(bit)
    determined_bits -= differing_bits
print(f'reset-determined bits: {len(determined_bits)} of {state_width} '
      f'({rounds} SAT rounds)')
for offset, (width, register) in zip(offsets, state):
    determined_count = 0
    for bit in range(offset, offset + width):
        if bit in determined_bits:
            determined_count += 1
    if determined_count:
        print(f'  {register:34s} {determined_count:3d}/{width}')
failures = []
# 2. The release proof over D.
counterexample = prove('ok')
if counterexample is None:
    print('PASS  release proof: every reset-determined bit is the same '
          'whether reset releases at this edge or the next')
else:
    print('FAIL  release proof: differs in', named_bits(counterexample))
    failures.append('release')
# 3. Negative control: over all bits the proof must fail.
write_harness(set(range(state_width)))
counterexample = prove('ok')
if counterexample is None:
    print('FAIL  negative control: the all-bits version proved, so the '
          'proof cannot see a difference')
    failures.append('negctl')
else:
    print('PASS  negative control: the all-bits version fails as it must, '
          'in', named_bits(counterexample))
print('== RDC', 'FAIL' if failures else 'PASS')
sys.exit(1 if failures else 0)
