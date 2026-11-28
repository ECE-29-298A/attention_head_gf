#!/usr/bin/env python3
"""Verifier stage 6: controls for a1_classify.py. Each control is the real ca67175f version of the modified files with
one mutation; a1_classify.py must FAIL exactly the expected checks (or PASS, for the positive controls).

usage: a1_controls.py <repo> <a1_classify.py> <new scratch dir ~/ttharden/wvv_*> <old build mirror>
"""
import os
import re
import shutil
import subprocess
import sys

REPO, TOOL, SCR, MIR = sys.argv[1:5]
OLD, NEW = '25c9e22f', 'ca67175f43da947a71d7129eb935e3280c1f3ee4'
os.makedirs(SCR, exist_ok=False)
R = os.path.join(SCR, 'repo')


def git(*a, cwd=R):
    return subprocess.run(['git', '-C', cwd, *a], capture_output=True, check=True).stdout


mod = [l.split('\t')[1] for l in git('diff', '--name-status', '--no-renames', OLD, NEW, cwd=REPO).decode().splitlines()
       if l.startswith('M\t')]
import yaml
srcs = ['src/' + s for s in yaml.safe_load(git('show', f'{OLD}:info.yaml', cwd=REPO))['project']['source_files']]
files = sorted(set(mod) | set(srcs) | {'info.yaml'})
os.makedirs(R)
git('init', '-q', '-b', 'base')
git('config', 'user.email', 'verifier@localhost'); git('config', 'user.name', 'verifier')
for p in files:
    os.makedirs(os.path.dirname(os.path.join(R, p)) or R, exist_ok=True)
    open(os.path.join(R, p), 'wb').write(git('show', f'{OLD}:{p}', cwd=REPO))
os.symlink(os.path.join(REPO, 'tt'), os.path.join(R, 'tt'))
open(os.path.join(R, '.git', 'info', 'exclude'), 'a').write('tt\n')
git('add', '-A'); git('commit', '-q', '-m', 'old = 25c9e22f versions')
# fake mirrors: the old build's merged config and resolved config, the same in both
mo, mn = os.path.join(SCR, 'mir_old'), os.path.join(SCR, 'mir_new')
for m in (mo, mn):
    os.makedirs(os.path.join(m, 'src')); os.makedirs(os.path.join(m, 'runs', 'wokwi'))
    shutil.copy(os.path.join(MIR, 'src', 'config_merged.json'), os.path.join(m, 'src'))
    shutil.copy(os.path.join(MIR, 'runs', 'wokwi', 'resolved.json'), os.path.join(m, 'runs', 'wokwi'))


def sub(pat, rep, count=1, flags=0):
    def f(s):
        n = len(re.findall(pat, s, flags))
        assert n >= 1, f'pattern not found: {pat!r}'
        return re.sub(pat, rep, s, count=count, flags=flags)
    return f


# (name, file, mutation of the ca67175f text, checks that must FAIL (substrings), or [] = everything PASSes)
CTL = [
    ('none', None, None, []),
    ('v_token', 'src/exp_lut.v', sub(r"8'd199;", "8'd198;"),
     ['exp_lut.v: my lexer: token streams', 'exp_lut.v: my lexer: every token', 'exp_lut.v: verilator', 'design: yosys']),
    ('v_line_shift', 'src/ripple_add.v', sub(r'Used twice in mac_unit', 'Used twice\nin mac_unit'),
     ['ripple_add.v: my lexer: every token', 'design: yosys']),
    ('v_directive', 'src/max_reg.v', sub(r'/\*\nEvery time', '/*verilator lint_off WIDTH*/ /*\nEvery time'),
     ['max_reg.v: tool-directive', 'max_reg.v: verilator']),
    ('v_translate_off', 'src/ripple_add.v', sub(r'/\*\nUsed twice', '/* synthesis translate_off */ /*\nUsed twice'),
     ['ripple_add.v: tool-directive', 'design: yosys']),
    ('j_value', 'src/config.json', sub(r'"CLOCK_PERIOD": 100\b', '"CLOCK_PERIOD": 101'),
     ['config.json: method 1', 'config.json: method 2']),
    ('j_type', 'src/config.json', sub(r'"CLOCK_PERIOD": 100\b', '"CLOCK_PERIOD": 100.0'),
     ['config.json: method 1', 'config.json: method 2']),
    ('j_bool', 'src/config.json', sub(r'"RUN_LINTER": 1\b', '"RUN_LINTER": true'),
     ['config.json: method 1', 'config.json: method 2']),
    ('j_nested_value', 'src/config.json', sub(r'"_0969_": \{"location": \[238\.0,', '"_0969_": {"location": [238.56,'),
     ['config.json: method 1', 'config.json: method 2']),
    ('j_duplicate', 'src/config.json', sub(r'\n(\s*)"CLOCK_PERIOD": 100,', r'\n\1"CLOCK_PERIOD": 99,\n\1"CLOCK_PERIOD": 100,'),
     ['config.json: no duplicate', 'config.json: method 1']),
    ('j_new_comment_key', 'src/config.json', sub(r'\n(\s*)"CLOCK_PERIOD": 100,', r'\n\1"//": "a new comment",\n\1"CLOCK_PERIOD": 100,'),
     []),
    ('j_comment_key_lookalike', 'src/config.json', sub(r'\n(\s*)"CLOCK_PERIOD": 100,', r'\n\1"/ /x": 1,\n\1"CLOCK_PERIOD": 100,'),
     ['config.json: method 1', 'config.json: method 2']),
    ('s_backslash', 'src/w1_pnr.sdc', sub(r'(# Everything above is LibreLane[^\n]*)', r'\1 \\'),
     ['w1_pnr.sdc: method 1']),
    ('s_value', 'src/w1_pnr.sdc', sub(r'set_load 0\.005373', 'set_load 0.005374'),
     ['w1_pnr.sdc: method 1', 'w1_pnr.sdc: method 2']),
    ('s_hidden_command', 'src/w1_pnr.sdc', sub(r'(# Everything above is LibreLane[^\n]*)', r'\1\nset_load 1 [get_nets {_9999_}]'),
     ['w1_pnr.sdc: method 1', 'w1_pnr.sdc: method 2']),
    ('s_semicolon_in_comment', 'src/w1_pnr.sdc', sub(r'(# Everything above is LibreLane[^\n]*)', r'\1; set_load 1 [get_nets {_9999_}]'),
     []),
    ('c_new_cell', 'src/pnr_exclude_md.cells', lambda s: s + 'gf180mcu_fd_sc_mcu7t5v0__mux2_1\n',
     ['pnr_exclude_md.cells: method 1', 'pnr_exclude_md.cells: method 2']),
    ('c_indented_comment', 'src/pnr_exclude_md.cells', lambda s: '   # an indented comment\n' + s, []),
    ('p_code', 'test/top/test_top_qspi.py', sub(r'for i in range\(16\):', 'for i in range(15):'),
     ['test_top_qspi.py']),
    ('p_docstring_to_code', 'python/src/attention_model.py', sub(r'^"""', 'X = """', flags=re.M),
     ['attention_model.py']),
    ('y_step', '.github/workflows/test.yaml', sub(r'python test/divider/run.py', 'python test/divider/run.py || true'),
     ['test.yaml']),
    ('md_body', 'docs/info.md', sub(r'\n## ', '\n## X ', count=1), ['info.md']),
]
summary = []
for name, path, fn, expect in CTL:
    git('checkout', '-q', '-B', f'ctl_{name}', 'base')
    for p in mod:
        open(os.path.join(R, p), 'wb').write(git('show', f'{NEW}:{p}', cwd=REPO))
    if path:
        s = open(os.path.join(R, path), encoding='utf-8').read()
        open(os.path.join(R, path), 'w', encoding='utf-8').write(fn(s))
    git('add', '-A'); git('commit', '-q', '--allow-empty', '-m', name)
    r = subprocess.run([sys.executable, '-I', TOOL, R, 'base', f'ctl_{name}', os.path.join(SCR, f'run_{name}'), mo, mn],
                       capture_output=True)
    out = r.stdout.decode() + r.stderr.decode()
    open(os.path.join(SCR, f'run_{name}.txt'), 'w').write(out)
    failed = [l[6:] for l in out.splitlines() if l.startswith('FAIL  ')]
    got_ok = all(any(e in f for f in failed) for e in expect) and \
        all(any(e in f for e in expect) for f in failed) and (r.returncode == (1 if expect else 0))
    if 'Traceback' in out:
        got_ok = False
    summary.append(got_ok)
    print(f"{'OK  ' if got_ok else 'BAD '} {name:26s} rc={r.returncode} expected FAIL {expect or 'none'}")
    for f in failed:
        print(f'        FAIL {f[:150]}')
    if 'Traceback' in out:
        print('        ' + out[-600:].replace('\n', '\n        '))
print(f"A1 CONTROLS: {'PASS' if all(summary) else 'FAIL'} ({sum(summary)}/{len(summary)} as expected)")
sys.exit(0 if all(summary) else 1)
