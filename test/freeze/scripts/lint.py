#!/usr/bin/env python3
"""Candidate lint (gate): source constructs whose simulation and synthesis
semantics differ. Tier A checks synthesis semantics; these would let the
simulation (cocotb, Tier B) diverge from silicon without Tier A noticing.
  - an explicit non-edge sensitivity list, e.g. `always @(a)` (yosys ignores it)
  - `initial` blocks and reg/logic declaration initialisers (silicon has none)
  - `ifdef`/`ifndef`/`elsif` on tool macros (SYNTHESIS, YOSYS, __ICARUS__, ...)
  - a blocking assignment (`=`) inside an edge-triggered always block: a
    register read by another block then races in simulation, and a chain of
    blocking assignments collapses register stages
  - a delay (`#5`, `assign #1`, `x <= #1 y`): synthesis ignores it
  - synthesis pragmas in comments (`synopsys translate_off`, `full_case`,
    `parallel_case`, `pragma ...`) and the full_case/parallel_case attributes:
    yosys and the simulator would read different RTL
The golden (ca67175f) has none of these. Usage: lint.py FILE...  (exit 1 on findings)
"""
import re
import sys

TOOL_MACROS = r"(SYNTHESIS|YOSYS|FORMAL|__ICARUS__|VERILATOR|COCOTB_SIM|SIMULATION|SIM|GL_TEST|ICARUS)"
RULES = [
    (re.compile(r"\balways\s*@\s*\((?![\s*]*\))(?![^)]*\b(posedge|negedge)\b)[^)]*\)"),
     "explicit non-edge sensitivity list (use always @* / always_comb)"),
    (re.compile(r"\balways\s*@\s*(?![\s(*])\w"), "sensitivity list without parentheses"),
    (re.compile(r"\binitial\b"), "initial block (silicon has no initial values)"),
    (re.compile(r"\b(reg|logic|bit)\b(\s+signed)?(\s*\[[^\]]*\])?\s+\w+(\s*\[[^\]]*\])*\s*=(?!=)"),
     "register declaration with an initialiser (silicon has no initial values)"),
    (re.compile(r"`(ifdef|ifndef|elsif)\s+" + TOOL_MACROS + r"\b"),
     "tool-dependent `ifdef (simulation and synthesis would see different RTL)"),
    (re.compile(r"\(\*[^)]*\b(full_case|parallel_case)\b[^)]*\*\)"),
     "full_case/parallel_case attribute (synthesis and simulation differ)"),
]
# pragmas live in comments, so they are matched on the raw text
PRAGMA = re.compile(r"(//|/\*)\s*(synopsys|synthesis|pragma|cadence|ambit)\b[^\n]*", re.I)
# a delay: `#` + number not preceded by a module/identifier name (a positional
# parameter override such as `ripple_add #22 u (...)` is not a delay)
DELAY = re.compile(r"#\s*[0-9]")
DELAY_KW = {"assign", "begin", "else", "wire", "reg", "logic", "tri", "wand", "wor", "force",
            "deassign", "release", "repeat", "forever", "always", "always_ff", "always_comb",
            "always_latch", "final", "fork", "join", "do", "return"}
EDGE_ALWAYS = re.compile(r"\balways_ff\b|\balways\s*@\s*\([^)]*\b(posedge|negedge)\b[^)]*\)")
BLOCKING = re.compile(r"(?<![<>=!])=(?!=)")


def strip(text):
    # remove comments and string literals, keep line structure
    def blank(m):
        return re.sub(r"[^\n]", " ", m.group(0))
    return re.sub(r'//[^\n]*|/\*.*?\*/|"(\\.|[^"\\\n])*"', blank, text, flags=re.S)


def stmt_end(text, i):
    """End index of the statement that starts at text[i:] (begin/end aware)."""
    m = re.compile(r"\S").search(text, i)
    if not m:
        return len(text)
    i = m.start()
    if text.startswith("@", i):          # always_ff @(...) <stmt>
        depth, j = 0, text.index("(", i)
        while j < len(text):
            depth += {"(": 1, ")": -1}.get(text[j], 0)
            j += 1
            if depth == 0:
                break
        return stmt_end(text, j)
    tok = re.compile(r"\b(begin|end|case|casez|casex|endcase|fork|join)\b|;")
    depth = 0
    for t in tok.finditer(text, i):
        w = t.group(0)
        if w in ("begin", "case", "casez", "casex", "fork"):
            depth += 1
        elif w in ("end", "endcase", "join"):
            depth -= 1
            if depth <= 0:
                # `end else ...` continues an if statement
                nxt = re.compile(r"\s*else\b").match(text, t.end())
                if depth == 0 and nxt:
                    continue
                if depth <= 0:
                    return t.end()
        elif w == ";" and depth == 0:
            nxt = re.compile(r"\s*else\b").match(text, t.end())
            if nxt:
                continue
            return t.end()
    return len(text)


bad = 0


def report(path, text, pos, why, snippet):
    global bad
    line = text.count("\n", 0, pos) + 1
    print(f"[lint] {path}:{line}: {why}: {' '.join(snippet.split())[:60]}")
    bad += 1


for path in sys.argv[1:]:
    raw = open(path, errors="replace").read()
    for m in PRAGMA.finditer(raw):
        if re.search(r"translate_(off|on)|full_case|parallel_case|synthesis_off|synthesis_on", m.group(0), re.I):
            report(path, raw, m.start(), "synthesis pragma in a comment (yosys and the simulator would read different RTL)", m.group(0))
    text = strip(raw)
    # parameter/localparam defaults are not register initialisers
    text = re.sub(r"\b(parameter|localparam)\b[^;=]*=", lambda m: " " * len(m.group(0)), text)
    for rx, why in RULES:
        for m in rx.finditer(text):
            report(path, text, m.start(), why, m.group(0))
    for m in DELAY.finditer(text):
        before = text[:m.start()].rstrip()
        prev = re.search(r"([A-Za-z_][\w$]*|\S)$", before)
        p = prev.group(1) if prev else ""
        if re.match(r"[A-Za-z_]", p) and p not in DELAY_KW:
            continue  # positional parameter override: `mod #3 inst (...)`
        report(path, text, m.start(), "delay (synthesis ignores it)", text[m.start():m.start() + 20])
    for m in EDGE_ALWAYS.finditer(text):
        body_start = m.end()
        body_end = stmt_end(text, body_start)
        body = text[body_start:body_end]
        # a for-loop header (`for (i = 0; i < 8; i = i + 1)`) is not a register write
        for f in list(re.finditer(r"\bfor\s*\(", body))[::-1]:
            depth, j = 0, f.end() - 1
            while j < len(body):
                depth += {"(": 1, ")": -1}.get(body[j], 0)
                j += 1
                if depth == 0:
                    break
            body = body[:f.start()] + " " * (j - f.start()) + body[j:]
        for b in BLOCKING.finditer(body):
            report(path, text, body_start + b.start(),
                   "blocking assignment in an edge-triggered always block (use <=)",
                   body[max(0, b.start() - 25):b.start() + 20])
sys.exit(1 if bad else 0)
