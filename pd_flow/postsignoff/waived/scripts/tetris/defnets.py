"""DEF NETS parser and connectivity comparison (read-only helpers for the frozen-placement generator)."""
import re


def nets(path):
    """{net name: frozenset((inst, pin), ...)} from a DEF's NETS section (PIN connections appear as ('PIN', name))."""
    txt = open(path).read()
    sec = re.search(r"^NETS \d+ ;(.*?)^END NETS", txt, re.S | re.M).group(1)
    out = {}
    for st in sec.split(";"):
        m = re.match(r"\s*-\s+(\S+)(.*)", st, re.S)
        if not m:
            continue
        body = m.group(2).split('+')[0]
        conns = frozenset((i.replace('\\', ''), p) for i, p in re.findall(r"\(\s*(\S+)\s+(\S+)\s*\)", body))
        out[m.group(1).replace('\\', '')] = conns
    return out


def inst_pins(netmap):
    """{inst: {pin: frozenset(conns of its net)}}"""
    out = {}
    for n, cs in netmap.items():
        for i, p in cs:
            if i == 'PIN':
                continue
            out.setdefault(i, {})[p] = cs
    return out


def same_connectivity(a_pins, b_pins, inst):
    """True if inst has the same pins on nets with identical connection sets in both netlists."""
    pa, pb = a_pins.get(inst), b_pins.get(inst)
    return pa is not None and pb is not None and pa == pb
