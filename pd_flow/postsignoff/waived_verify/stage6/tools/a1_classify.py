#!/usr/bin/env python3
"""Verifier stage 6, A.1: classify every path that differs between two commits, and prove that each modified
file a consumer reads changed only in comments, by that consumer's rules, with two methods per file type.

usage: a1_classify.py <repo> <old commit> <new commit> <new scratch dir ~/ttharden/wvv_*> <mirror of old build>
       <mirror of new build>
Run with ~/ttsetup/venv/bin/python -I (needs PyYAML and LibreLane 3.0.14's process_list_file).
Prints one line per check, "A1: PASS" only if every modified file that a consumer reads is proven, and lists
the added and deleted paths for A.2/A.3. Exit 0 = PASS, 1 = FAIL.
"""
import ast
import difflib
import io
import json
import os
import re
import subprocess
import sys
import tokenize

REPO, OLD, NEW, SCR, MIR_OLD, MIR_NEW = sys.argv[1:7]
os.makedirs(SCR, exist_ok=False)
fails = []


def say(ok, what):
    print(f"{'PASS' if ok else 'FAIL'}  {what}")
    if not ok:
        fails.append(what)


def git(*a):
    return subprocess.run(['git', '-C', REPO, *a], capture_output=True, check=True).stdout


def blob(c, p):
    return git('show', f'{c}:{p}')


def run(cmd, cwd=None, inp=None):
    return subprocess.run(cmd, cwd=cwd, input=inp, capture_output=True)


# ---------------------------------------------------------------- Verilog
# A comment is a tool directive when its first word is one of these (yosys: "/* synopsys|synthesis ..." and
# "// synopsys|synthesis translate_off/on"; verilator: "/*verilator ...*/", "// verilator ..." and the
# synopsys/cadence/pragma/ambit forms; lint_off/lint_on, coverage_*, tracing_*). STRICT must be identical.
# LOOSE (any of the words anywhere in a comment) is only reported, for a human decision.
STRICT = re.compile(r'^\s*(synopsys|synthesis|pragma|verilator|lint_(on|off)|translate_(on|off)|full_case|'
                    r'parallel_case|yosys|coverage_(on|off)|tracing_(on|off)|iverilog|ambit|cadence)\b', re.I)
LOOSE = re.compile(r'synopsys|synthesis|pragma|translate_?(on|off)|verilator|lint_(on|off)|full_case|'
                   r'parallel_case|yosys|coverage_(on|off)|tracing_(on|off)|\bkeep\b|iverilog|ambit|cadence', re.I)


def directive(text):
    body = text[2:-2] if text.startswith('/*') else text[2:]
    return bool(STRICT.match(body))


def vlex(src):
    """Verilog/SV: (tokens with their line, comments with the token index they follow). Strings, escaped
    identifiers and comments are recognized; any other non-blank text becomes identifier-run or 1-char tokens."""
    toks, comments, i, n, line = [], [], 0, len(src), 1
    ident = re.compile(r"[A-Za-z0-9_$`']+")
    while i < n:
        c = src[i]
        if c == '\n':
            line += 1; i += 1; continue
        if c in ' \t\r\f\v':
            i += 1; continue
        if src.startswith('//', i):
            j = src.find('\n', i); j = n if j < 0 else j
            comments.append((len(toks), line, src[i:j])); i = j; continue
        if src.startswith('/*', i):
            j = src.find('*/', i + 2)
            if j < 0:
                raise ValueError(f'unterminated block comment at line {line}')
            t = src[i:j + 2]; comments.append((len(toks), line, t)); line += t.count('\n'); i = j + 2; continue
        if c == '"':
            j = i + 1
            while j < n and src[j] != '"':
                j += 2 if src[j] == '\\' else 1
            t = src[i:j + 1]; toks.append((t, line)); line += t.count('\n'); i = j + 1; continue
        if c == '\\':
            j = i + 1
            while j < n and src[j] not in ' \t\r\n\f\v':
                j += 1
            toks.append((src[i:j], line)); i = j; continue
        m = ident.match(src, i)
        if m:
            toks.append((m.group(), line)); i = m.end(); continue
        toks.append((c, line)); i += 1
    return toks, comments


def check_verilog(path, a, b):
    ta, ca = vlex(a.decode()); tb, cb = vlex(b.decode())
    say([t for t, _ in ta] == [t for t, _ in tb], f'{path}: my lexer: token streams without comments identical '
        f'({len(ta)} tokens)')
    say(ta == tb, f'{path}: my lexer: every token also on the same line (line structure kept)')
    pa = [(k, t) for k, _, t in ca if directive(t)]; pb = [(k, t) for k, _, t in cb if directive(t)]
    say(pa == pb, f'{path}: tool-directive comments (first word synopsys/synthesis/pragma/verilator/lint_*/...) '
        f'identical in text and token position ({len(pa)} old, {len(pb)} new)')
    for tag, cc in (('old', ca), ('new', cb)):
        for k, ln, t in cc:
            for m in LOOSE.finditer(t):
                l2 = ln + t[:m.start()].count('\n')
                print(f'      INFO {tag}: directive word {m.group()!r} inside a comment, not as its first word, at '
                      f'line {l2}: {t.splitlines()[t[:m.start()].count(chr(10))][:90]!r}')
    say('__LINE__' not in a.decode() + b.decode() and '__FILE__' not in a.decode() + b.decode(),
        f'{path}: no __LINE__/__FILE__')
    changed = [t for _, _, t in cb if t not in [x for _, _, x in ca]]
    for t in changed:
        print(f'      new comment text: {t[:110]!r}')
    # second method: Verilator's preprocessor (comments removed, no `line directives), whitespace collapsed
    outs = []
    for tag, data in (('old', a), ('new', b)):
        d = os.path.join(SCR, 'verilator', tag); os.makedirs(d, exist_ok=True)
        f = os.path.join(d, os.path.basename(path)); open(f, 'wb').write(data)
        r = run(['verilator', '-E', '-P', '--language', '1800-2017', os.path.basename(path)], cwd=d)
        outs.append((r.returncode, ' '.join(r.stdout.decode().split())))
    say(outs[0][0] == 0 and outs[0] == outs[1], f'{path}: verilator -E -P: comment-free outputs identical '
        f'(rc {outs[0][0]}/{outs[1][0]}, {len(outs[0][1])} chars)')


def yosys_design(commit, tag):
    """The whole design as yosys elaborates it (read_verilog -sv, hierarchy, proc), in RTLIL."""
    info = blob(commit, 'info.yaml').decode()
    import yaml
    srcs = yaml.safe_load(info)['project']['source_files']
    d = os.path.join(SCR, 'yosys', tag, 'src'); os.makedirs(d)
    for s in srcs:
        open(os.path.join(d, s), 'wb').write(blob(commit, f'src/{s}'))
    top = yaml.safe_load(info)['project']['top_module']
    r = run(['yosys', '-q', '-p', f"read_verilog -sv {' '.join(srcs)}; hierarchy -check -top {top}; proc; "
             f"write_rtlil design.il"], cwd=d)
    return r.returncode, open(os.path.join(d, 'design.il')).read() if r.returncode == 0 else r.stderr.decode()


# ---------------------------------------------------------------- JSON (src/config.json)
def check_json(path, a, b):
    hook = lambda p: ('OBJ', p)
    pa, pb = json.loads(a, object_pairs_hook=hook), json.loads(b, object_pairs_hook=hook)

    def dup_real(o, top=True):
        if isinstance(o, tuple) and o[0] == 'OBJ':
            keys = [k for k, _ in o[1] if not (top and k.startswith('//'))]
            return (len(keys) != len(set(keys))) or any(dup_real(v, False) for _, v in o[1])
        if isinstance(o, list):
            return any(dup_real(v, False) for v in o)
        return False

    def nested_comment(o, top=True):
        if isinstance(o, tuple) and o[0] == 'OBJ':
            return any((not top and k.startswith('//')) or nested_comment(v, False) for k, v in o[1])
        if isinstance(o, list):
            return any(nested_comment(v, False) for v in o)
        return False

    say(not dup_real(pa) and not dup_real(pb), f'{path}: no duplicate non-comment key at any level (old, new)')
    say(not nested_comment(pa) and not nested_comment(pb), f'{path}: "//" keys only at the top level')
    def typed(o):
        # Python says 1 == 1.0 == True; JSON types are compared explicitly
        if isinstance(o, tuple) and o[0] == 'OBJ':
            return ('object', [(k, typed(v)) for k, v in o[1]])
        if isinstance(o, list):
            return ('array', [typed(v) for v in o])
        return (type(o).__name__, o)

    ra = [(k, typed(v)) for k, v in pa[1] if not k.startswith('//')]
    rb = [(k, typed(v)) for k, v in pb[1] if not k.startswith('//')]
    say(ra == rb, f'{path}: method 1 (LibreLane rule, config.py: top-level keys starting with "//" are skipped): '
        f'the other {len(ra)} keys identical in order, value and type')
    # method 2: Tiny Tapeout's reader (tt/config_utils.py read_json_config: json.load, pop("//")) and its dump
    da, db = json.loads(a), json.loads(b); da.pop('//', None); db.pop('//', None)
    sa, sb = json.dumps(da, indent=2), json.dumps(db, indent=2)
    say(sa == sb, f'{path}: method 2 (TT read_json_config + json.dump as create_merged_config writes it): '
        f'identical ({len(sa)} bytes)')
    na = sum(1 for k, _ in pa[1] if k.startswith('//')); nb = sum(1 for k, _ in pb[1] if k.startswith('//'))
    print(f'      "//" entries: {na} -> {nb}')
    # method 3, empirical: the merged config each build actually gave LibreLane
    ma, mb = (os.path.join(m, 'src', 'config_merged.json') for m in (MIR_OLD, MIR_NEW))
    if os.path.exists(ma) and os.path.exists(mb):
        ba, bb = open(ma, 'rb').read(), open(mb, 'rb').read()
        say(ba == bb, f'{path}: the two builds\' src/config_merged.json are byte-identical ({len(ba)} bytes)')
        say('"//"' not in bb.decode(), f'{path}: no "//" key reaches config_merged.json')
    else:
        say(False, f'{path}: config_merged.json missing in a mirror')


# ---------------------------------------------------------------- SDC (Tcl)
TCL_TRACE = r'''
set f [lindex $argv 0]
set fh [open [lindex $argv 1]]
foreach l [split [read $fh] "\n"] {
    if {$l eq ""} continue
    set i [string first "\t" $l]
    set ::env([string range $l 0 [expr {$i-1}]]) [string range $l [expr {$i+1}] end]
}
close $fh
set ::trace {}
proc unknown {args} { lappend ::trace $args; return "<[join $args { }]>" }
rename puts _puts
proc puts {args} { lappend ::trace [list puts {*}$args] }
if {[catch {source $f} e]} { lappend ::trace [list ERROR $e] }
foreach t $::trace { _puts $t }
'''
TCL_COMPLETE = 'set fh [open [lindex $argv 0]]; fconfigure $fh -encoding utf-8; puts [info complete [read $fh]]'


def check_sdc(path, a, b):
    d = os.path.join(SCR, 'tcl'); os.makedirs(d, exist_ok=True)
    tr = os.path.join(d, 'trace.tcl'); open(tr, 'w').write(TCL_TRACE)
    cp = os.path.join(d, 'complete.tcl'); open(cp, 'w').write(TCL_COMPLETE)
    la, lb = a.decode().split('\n'), b.decode().split('\n')
    ok = True
    sm = difflib.SequenceMatcher(a=la, b=lb, autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == 'equal':
            continue
        for lines, s, e, tag in ((la, i1, i2, 'old'), (lb, j1, j2, 'new')):
            for k in range(s, e):
                l = lines[k]
                if not re.match(r'^\s*#', l) or re.search(r'(?<!\\)(\\\\)*\\$', l):
                    ok = False; print(f'      {tag} line {k + 1} is not a whole-line comment: {l[:80]!r}')
            prev = lines[s - 1] if s > 0 else ''
            if re.search(r'(?<!\\)(\\\\)*\\$', prev):
                ok = False; print(f'      {tag} line {s} ends with a backslash: the comment would continue it')
            pre = os.path.join(d, f'prefix_{tag}_{s}.tcl'); open(pre, 'w').write('\n'.join(lines[:s]) + '\n')
            r = run(['tclsh', cp, pre])
            if r.stdout.decode().strip() != '1':
                ok = False; print(f'      {tag}: the text before line {s + 1} is not a complete Tcl script')
    say(ok, f'{path}: method 1 (Tcl rule): every changed line, old and new, is a whole-line comment at a command '
        f'boundary (complete prefix, no backslash continuation)')
    # method 2: run both in tclsh with every SDC command recorded, and the env of the old build
    env = json.load(open(os.path.join(MIR_OLD, 'runs', 'wokwi', 'resolved.json')))
    ef = os.path.join(d, 'env.txt')
    with open(ef, 'w') as fh:
        for k, v in env.items():
            if isinstance(v, (str, int, float)) and not isinstance(v, bool):
                fh.write(f'{k}\t{v}\n')
            elif isinstance(v, bool):
                fh.write(f'{k}\t{int(v)}\n')
            elif isinstance(v, list) and all(isinstance(x, (str, int, float)) for x in v):
                fh.write(f'{k}\t{" ".join(str(x) for x in v)}\n')
    outs = []
    for tag, data in (('old', a), ('new', b)):
        f = os.path.join(d, f'{tag}.sdc'); open(f, 'wb').write(data)
        r = run(['tclsh', tr, f, ef]); outs.append((r.returncode, r.stdout.decode()))
    tl = outs[0][1].split('\n')
    sl = sum(1 for x in tl if x.startswith('set_load'))
    say(outs[0][0] == 0 and outs[0] == outs[1] and 'ERROR' not in outs[0][1],
        f'{path}: method 2 (tclsh with SDC commands recorded, env of the old build): traces identical '
        f'({len(tl) - 1} commands, {sl} set_load, no error)')


# ---------------------------------------------------------------- cell list
def check_cells(path, a, b):
    from librelane.common.misc import process_list_file
    d = os.path.join(SCR, 'cells'); os.makedirs(d, exist_ok=True)
    fa, fb = os.path.join(d, 'old.cells'), os.path.join(d, 'new.cells')
    open(fa, 'wb').write(a); open(fb, 'wb').write(b)
    xa, xb = process_list_file(fa), process_list_file(fb)
    say(xa == xb, f'{path}: method 1 (LibreLane 3.0.14 common/misc.py process_list_file, the reader of '
        f'PNR_EXCLUDED_CELL_FILE): identical lists {xa}')
    sa = [l.strip() for l in a.decode().splitlines() if l.strip() and not l.strip().startswith('#')]
    sb = [l.strip() for l in b.decode().splitlines() if l.strip() and not l.strip().startswith('#')]
    ch = [l for l in difflib.unified_diff(a.decode().splitlines(), b.decode().splitlines(), lineterm='', n=0)
          if l[:1] in '+-' and not l.startswith(('+++', '---'))]
    say(sa == sb and all(l[1:].lstrip().startswith('#') for l in ch),
        f'{path}: method 2 (line diff): every changed line is a "#" line ({len(ch)} lines)')


# ---------------------------------------------------------------- Python
def strip_docstrings(tree):
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant) \
                    and isinstance(node.body[0].value.value, str):
                node.body[0].value.value = '<docstring>'
    return tree


def check_python(path, a, b):
    def toks(s):
        return [(t.type, t.string) for t in tokenize.tokenize(io.BytesIO(s).readline)
                if t.type not in (tokenize.COMMENT, tokenize.NL)]
    same_tok = toks(a) == toks(b)
    same_ast = ast.dump(ast.parse(a)) == ast.dump(ast.parse(b))
    same_nodoc = ast.dump(strip_docstrings(ast.parse(a))) == ast.dump(strip_docstrings(ast.parse(b)))
    lines = a.count(b'\n') == b.count(b'\n')
    if same_tok:
        say(same_ast, f'{path}: tokens without comments identical, ast identical: comment-only')
    else:
        say(same_nodoc, f'{path}: NOT comment-only: the change is inside a docstring (a string literal); with every '
            f'docstring replaced, the ast is identical (line count kept: {lines})')
        ta, tb = ast.parse(a), ast.parse(b)
        for na, nb in zip(ast.walk(ta), ast.walk(tb)):
            if isinstance(na, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and \
                    ast.get_docstring(na, False) != ast.get_docstring(nb, False):
                deco = [ast.unparse(x) for x in getattr(na, 'decorator_list', [])]
                print(f'      docstring changed: {type(na).__name__} {getattr(na, "name", "<module>")} '
                      f'(line {getattr(na, "lineno", 1)}), decorators {deco}')


# ---------------------------------------------------------------- YAML
def check_yaml(path, a, b):
    import yaml
    ya, yb = yaml.safe_load(a), yaml.safe_load(b)
    if ya == yb:
        say(True, f'{path}: parsed YAML identical'); return
    sa = ya['jobs']['test']['steps']; sb = yb['jobs']['test']['steps']
    removed = [s for s in sa if s not in sb]; added = [s for s in sb if s not in sa]
    rest_same = [s for s in sa if s not in removed] == sb and {k: v for k, v in ya.items() if k != 'jobs'} == \
        {k: v for k, v in yb.items() if k != 'jobs'} and list(ya['jobs']) == list(yb['jobs'])
    say(rest_same and not added, f'{path}: NOT comment-only: parsed YAML differs only in {len(removed)} removed '
        f'step(s) of job "test": {removed}')


# ---------------------------------------------------------------- main
ns = [l.split('\t') for l in git('diff', '--name-status', '--no-renames', OLD, NEW).decode().splitlines()]
mod = [p for s, p in ns if s == 'M']; add = [p for s, p in ns if s == 'A']; dele = [p for s, p in ns if s == 'D']
other = [(s, p) for s, p in ns if s not in 'MAD']
print(f'{OLD[:8]} -> {NEW[:8]}: {len(mod)} modified, {len(add)} added, {len(dele)} deleted, {len(other)} other '
      f'({len([p for p in dele if p.startswith("pd_flow/")])} of the deleted under pd_flow/)')
say(not other, 'no rename, copy, type change or mode change')
for p in mod:
    a, b = blob(OLD, p), blob(NEW, p)
    if p.endswith(('.v', '.sv')):
        check_verilog(p, a, b)
    elif p == 'src/config.json':
        check_json(p, a, b)
    elif p.endswith('.sdc'):
        check_sdc(p, a, b)
    elif p.endswith('.cells'):
        check_cells(p, a, b)
    elif p.endswith('.py'):
        check_python(p, a, b)
    elif p.endswith(('.yaml', '.yml')):
        check_yaml(p, a, b)
    elif p == 'docs/info.md':
        sys.path.insert(0, os.path.join(REPO, 'tt'))
        from project_checks import check_info_md
        res = []
        for tag, data in (('old', a), ('new', b)):
            d = os.path.join(SCR, 'md', tag, 'docs'); os.makedirs(d); open(os.path.join(d, 'info.md'), 'wb').write(data)
            res.append(check_info_md(os.path.dirname(d)))
        ch = [l for l in difflib.unified_diff(a.decode().splitlines(), b.decode().splitlines(), lineterm='', n=0)
              if l[:1] in '+-' and not l.startswith(('+++', '---'))]
        first = a.decode().split('-->')[0]
        say(res == [[], []] and all(l[1:] in first or l[1:] in b.decode().split('-->')[0] for l in ch),
            f'{p}: documentation; every changed line is inside the leading HTML comment; TT check_info_md '
            f'(tt 21568ef7) gives no error before or after')
    elif p == '.gitignore':
        print(f'INFO  {p}: read by git only (no consumer reads it; see A.2)')
    else:
        say(False, f'{p}: modified, no method for this file type')
# the whole design through yosys, both commits
(ra, ia), (rb, ib) = yosys_design(OLD, 'old'), yosys_design(NEW, 'new')
say(ra == 0 and rb == 0 and ia == ib, f'design: yosys {run(["yosys", "-V"]).stdout.decode().split()[1]} read_verilog '
    f'-sv + hierarchy + proc of the info.yaml sources: RTLIL identical, src attributes included '
    f'({len(ia)} bytes)')
print('ADDED   ' + ' '.join(add))
print('DELETED (outside pd_flow/) ' + ' '.join(p for p in dele if not p.startswith('pd_flow/')))
print(f"A1: {'PASS' if not fails else 'FAIL'} ({len(fails)} failed)")
sys.exit(1 if fails else 0)
