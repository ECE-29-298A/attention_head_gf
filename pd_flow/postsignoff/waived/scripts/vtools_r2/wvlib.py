#!/usr/bin/env python3
"""Shared readers for the waived-item verifier (stage 1). Read-only on every input.

Readers (each written for this flow's files, LibreLane 3.0.14 / OpenROAD dcf36133 / OpenSTA 2.7.0):
  read_checks_rpt(path)   -> report_check_types tables (max slew / max capacitance / max fanout) and the
                             "max slew/fanout/cap violation count N" lines of <run>/55-*/<corner>/checks.rpt
  read_netlist(path)      -> instances {name: (cell, {pin: net})}, ports {name: dir}, assigns
  read_liberty(path)      -> {cell: {'area': a, 'pins': {pin: {'dir', 'cap', 'max_cap'}}}}
  read_spef(path)         -> {net: total_cap_pF} (D_NET totals; PIN_CAP NONE, so wire + coupling only),
                             plus {net: [conn pins]} from *CONN
  read_def_nets(path)     -> {net: {'conns': [(inst|PIN, pin)], 'len_um': routed length}}
Names are unescaped to the plain hierarchical form used by OpenSTA reports (core.state[0]).
"""
import os
import re

CORNERS = ['nom_tt_025C_3v30', 'nom_ss_125C_3v00', 'nom_ff_n40C_3v60', 'min_tt_025C_3v30', 'min_ss_125C_3v00',
           'min_ff_n40C_3v60', 'max_tt_025C_3v30', 'max_ss_125C_3v00', 'max_ff_n40C_3v60']


# ----------------------------------------------------------------------------------------------- checks.rpt
_ROW = re.compile(r'^(\S+)\s+([-0-9.eE+]+)\s+([-0-9.eE+]+)\s+(?:([-0-9.eE+]+)\s+)?\((VIOLATED|MET)\)\s*$')
_CNT = re.compile(r'^max (slew|fanout|cap) violation count (\d+)\s*$')


def read_checks_rpt(path, whole_file=False):
    """Return {'slew': [(pin, limit, value, slack)], 'cap': [...], 'fanout': [...],
               'counts': {'slew': n, 'fanout': n, 'cap': n}, 'section_found': bool}.
    whole_file=True: the file is a bare report_check_types output (no flow header), parse all of it."""
    out = {'slew': [], 'cap': [], 'fanout': [], 'counts': {}, 'section_found': False}
    table = None
    in_section = whole_file
    with open(path, encoding='utf8', errors='replace') as f:
        for raw in f:
            line = raw.rstrip('\n')
            if 'report_check_types -max_slew -max_cap -max_fanout -violators' in line:
                in_section = True
                out['section_found'] = True
                table = None
                continue
            m = _CNT.match(line.strip())
            if m:
                out['counts'][m.group(1)] = int(m.group(2))
                continue
            if not in_section:
                continue
            s = line.strip()
            if s.startswith('report_parasitic_annotation') or s.startswith('check_setup'):
                in_section = False
                table = None
                continue
            if s == 'max slew':
                table = 'slew'
                continue
            if s in ('max capacitance', 'max cap'):
                table = 'cap'
                continue
            if s == 'max fanout':
                table = 'fanout'
                continue
            if table is None:
                continue
            m = _ROW.match(s)
            if m and m.group(5) == 'VIOLATED':
                # the fanout table leaves the slack column empty: slack = limit - value then
                slack = float(m.group(4)) if m.group(4) is not None else float(m.group(2)) - float(m.group(3))
                out[table].append((m.group(1), float(m.group(2)), float(m.group(3)), slack))
    return out


# ----------------------------------------------------------------------------------------------- Verilog netlist
def _vtokens(text):
    """Tokenizer for a flat structural netlist: escaped identifiers keep their text without the backslash."""
    text = re.sub(r'/\*.*?\*/', ' ', text, flags=re.S)
    text = re.sub(r'//[^\n]*', ' ', text)
    i, n = 0, len(text)
    toks = []
    while i < n:
        c = text[i]
        if c.isspace():
            i += 1
        elif c == '\\':
            j = i + 1
            while j < n and not text[j].isspace():
                j += 1
            toks.append(('id', text[i + 1:j]))
            i = j
        elif c.isalpha() or c == '_' or c == '$':
            j = i + 1
            while j < n and (text[j].isalnum() or text[j] in '_$'):
                j += 1
            toks.append(('id', text[i:j]))
            i = j
        elif c.isdigit() or c == "'":
            j = i + 1
            while j < n and (text[j].isalnum() or text[j] in "'_"):
                j += 1
            toks.append(('num', text[i:j]))
            i = j
        else:
            toks.append(('p', c))
            i += 1
    return toks


def read_netlist(path):
    text = open(path, encoding='utf8').read()
    toks = _vtokens(text)
    insts, ports, assigns = {}, {}, []
    i, n = 0, len(toks)

    def expr(j):
        """Parse a net expression starting at j: id, id[idx], constant. Returns (string, next j)."""
        k, v = toks[j]
        if k == 'num':
            return v, j + 1
        if k == 'id':
            s = v
            j += 1
            if j < n and toks[j] == ('p', '['):
                # bit select (escaped ids already carry their brackets inside the name)
                idx = []
                j += 1
                while toks[j] != ('p', ']'):
                    idx.append(toks[j][1])
                    j += 1
                s = f'{s}[{"".join(idx)}]'
                j += 1
            return s, j
        if (k, v) == ('p', '{'):
            depth, parts = 1, ['{']
            j += 1
            while depth:
                parts.append(toks[j][1])
                if toks[j] == ('p', '{'):
                    depth += 1
                elif toks[j] == ('p', '}'):
                    depth -= 1
                j += 1
            return ''.join(parts), j
        raise ValueError(f'unexpected token {toks[j]} at {j}')

    while i < n:
        k, v = toks[i]
        if k == 'id' and v in ('module',):
            # module name ( ports ) ;
            while toks[i] != ('p', ';'):
                i += 1
            i += 1
            continue
        if k == 'id' and v in ('input', 'output', 'inout', 'wire'):
            kind = v
            j = i + 1
            rng = None
            if toks[j] == ('p', '['):
                a = toks[j + 1][1]
                b = toks[j + 3][1]
                rng = (int(a), int(b))
                j += 5
            names = []
            while toks[j] != ('p', ';'):
                if toks[j][0] == 'id':
                    names.append(toks[j][1])
                j += 1
            if kind != 'wire':
                for nm in names:
                    if rng:
                        lo, hi = min(rng), max(rng)
                        for b in range(lo, hi + 1):
                            ports[f'{nm}[{b}]'] = kind
                    else:
                        ports[nm] = kind
            i = j + 1
            continue
        if k == 'id' and v == 'assign':
            lhs, j = expr(i + 1)
            assert toks[j] == ('p', '='), toks[j]
            rhs, j = expr(j + 1)
            assigns.append((lhs, rhs))
            while toks[j] != ('p', ';'):
                j += 1
            i = j + 1
            continue
        if k == 'id' and v == 'endmodule':
            i += 1
            continue
        if k == 'id' and i + 2 < n and toks[i + 1][0] == 'id' and toks[i + 2] == ('p', '('):
            cell, name = v, toks[i + 1][1]
            j = i + 3
            conns = {}
            while toks[j] != ('p', ')'):
                if toks[j] == ('p', '.'):
                    pin = toks[j + 1][1]
                    assert toks[j + 2] == ('p', '('), (name, toks[j:j + 4])
                    if toks[j + 3] == ('p', ')'):
                        j += 4
                    else:
                        net, j = expr(j + 3)
                        assert toks[j] == ('p', ')'), (name, toks[j])
                        conns[pin] = net
                        j += 1
                elif toks[j] == ('p', ','):
                    j += 1
                else:
                    raise ValueError(f'bad connection list at {name}: {toks[j]}')
            insts[name] = (cell, conns)
            j += 1
            assert toks[j] == ('p', ';'), (name, toks[j])
            i = j + 1
            continue
        i += 1
    return insts, ports, assigns


# ----------------------------------------------------------------------------------------------- Liberty
def _ltokens(text):
    text = re.sub(r'/\*.*?\*/', ' ', text, flags=re.S)
    text = text.replace('\\\n', ' ')
    return re.findall(r'"[^"]*"|[A-Za-z0-9_.+\-!&|^*]+|[{}();:,]', text)


def read_liberty(path, cache_dir=None):
    """Cell area, pin direction, pin capacitance and output max_capacitance. Tokenizer + brace walk."""
    import json
    if cache_dir:
        st = os.stat(path)
        key = os.path.join(cache_dir, f'{os.path.basename(path)}.{st.st_size}.{int(st.st_mtime)}.json')
        if os.path.exists(key):
            return json.load(open(key))
    toks = _ltokens(open(path, encoding='utf8', errors='replace').read())
    cells = {}
    stack = []  # (group_name, arg)
    i, n = 0, len(toks)
    cur_cell = cur_pin = None
    while i < n:
        t = toks[i]
        if t == '}':
            g = stack.pop()
            if g[0] == 'cell':
                cur_cell = None
            elif g[0] == 'pin' and cur_cell is not None:
                cur_pin = None
            i += 1
            continue
        if i + 1 < n and toks[i + 1] == '(':
            # group header name ( args ) {   or   complex attr name ( args ) ;
            j = i + 2
            args = []
            while toks[j] != ')':
                if toks[j] != ',':
                    args.append(toks[j].strip('"'))
                j += 1
            if j + 1 < n and toks[j + 1] == '{':
                name = t
                arg = args[0] if args else ''
                stack.append((name, arg))
                if name == 'cell':
                    cur_cell = arg
                    cells[cur_cell] = {'area': None, 'pins': {}}
                elif name == 'pin' and cur_cell is not None and len(stack) >= 2 and stack[-2][0] == 'cell':
                    cur_pin = arg
                    cells[cur_cell]['pins'][cur_pin] = {'dir': None, 'cap': None, 'max_cap': None}
                i = j + 2
                continue
            i = j + 1
            if i < n and toks[i] == ';':
                i += 1
            continue
        if i + 2 < n and toks[i + 1] == ':':
            val = toks[i + 2].strip('"')
            depth_ok_pin = cur_pin is not None and stack and stack[-1][0] == 'pin'
            depth_ok_cell = cur_cell is not None and stack and stack[-1][0] == 'cell'
            if depth_ok_cell and t == 'area':
                cells[cur_cell]['area'] = float(val)
            elif depth_ok_pin:
                p = cells[cur_cell]['pins'][cur_pin]
                if t == 'direction':
                    p['dir'] = val
                elif t == 'capacitance':
                    p['cap'] = float(val)
                elif t == 'max_capacitance':
                    p['max_cap'] = float(val)
            i += 3
            if i < n and toks[i] == ';':
                i += 1
            continue
        i += 1
    if cache_dir:
        os.makedirs(cache_dir, exist_ok=True)
        json.dump(cells, open(key, 'w'))
    return cells


# ----------------------------------------------------------------------------------------------- SPEF
def _spef_unescape(s):
    return re.sub(r'\\(.)', r'\1', s)


def read_spef(path):
    name_map = {}
    totals, conns = {}, {}
    cur = None
    section = None
    with open(path, encoding='utf8', errors='replace') as f:
        for raw in f:
            line = raw.strip()
            if not line:
                continue
            if line.startswith('*NAME_MAP'):
                section = 'map'
                continue
            if line.startswith('*PORTS'):
                section = 'ports'
                continue
            if line.startswith('*D_NET'):
                section = 'dnet'
                parts = line.split()
                nm = parts[1]
                nm = name_map.get(nm, nm)
                cur = _spef_unescape(nm)
                totals[cur] = float(parts[2])
                conns[cur] = []
                continue
            if section == 'map' and line.startswith('*') and ' ' in line:
                k, v = line.split(None, 1)
                name_map[k] = v.strip()
                continue
            if section == 'dnet':
                if line.startswith('*CONN'):
                    section = 'conn'
                continue
            if section == 'conn':
                if line.startswith('*CAP') or line.startswith('*RES') or line.startswith('*END'):
                    section = 'dnet_body'
                    continue
                parts = line.split()
                if parts[0] in ('*I', '*P'):
                    pin = parts[1]
                    if parts[0] == '*I':
                        inst, p = pin.rsplit(':', 1)
                        inst = _spef_unescape(name_map.get(inst, inst))
                        conns[cur].append((inst, p, parts[2]))
                    else:
                        conns[cur].append(('PIN', _spef_unescape(name_map.get(pin, pin)), parts[2]))
                continue
            if section == 'dnet_body' and line.startswith('*END'):
                section = None
                cur = None
    return totals, conns


# ----------------------------------------------------------------------------------------------- DEF NETS
def read_def_nets(path):
    """Connections and routed wire length (sum of Manhattan segment lengths of ROUTED/NEW wires; vias and
    RECT patches have no length). Units from the DEF UNITS line."""
    dbu = None
    nets = {}
    in_nets = False
    cur = None
    buf = []

    def flush(stmt):
        stmt = ' '.join(stmt)
        m = re.match(r'-\s+(\S+)\s+(.*)$', stmt)
        if not m:
            return
        name = re.sub(r'\\(.)', r'\1', m.group(1))
        body = m.group(2)
        cpart = body.split('+')[0]
        conns = re.findall(r'\(\s*(\S+)\s+(\S+)\s*\)', cpart)
        length = 0.0
        # wires: split at ROUTED / NEW
        for seg in re.split(r'\+\s*ROUTED|\bNEW\b|\+\s*FIXED|\+\s*COVER', body)[1:]:
            seg = seg.split('+')[0]
            if 'RECT' in seg:
                continue
            pts = re.findall(r'\(\s*([-\d*]+)\s+([-\d*]+)(?:\s+[-\d]+)?\s*\)', seg)
            px = py = None
            for x, y in pts:
                x = px if x == '*' else int(x)
                y = py if y == '*' else int(y)
                if px is not None:
                    length += abs(x - px) + abs(y - py)
                px, py = x, y
        nets[name] = {'conns': [(re.sub(r'\\(.)', r'\1', a), b) for a, b in conns], 'len_dbu': length}

    with open(path, encoding='utf8', errors='replace') as f:
        for raw in f:
            line = raw.strip()
            if line.startswith('UNITS DISTANCE MICRONS'):
                dbu = int(line.split()[3])
            if line.startswith('NETS '):
                in_nets = True
                continue
            if line.startswith('END NETS'):
                if buf:
                    flush(buf)
                in_nets = False
                continue
            if not in_nets:
                continue
            if line.startswith('- '):
                if buf:
                    flush(buf)
                buf = [line]
            else:
                buf.append(line)
            if line.endswith(';'):
                flush(buf)
                buf = []
    for v in nets.values():
        v['len_um'] = v.pop('len_dbu') / dbu
    return nets


def unescape_report_name(s):
    return s.replace('\\', '')
