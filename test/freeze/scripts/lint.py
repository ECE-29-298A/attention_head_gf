#!/usr/bin/env python3
"""Candidate lint (gate): constructs whose sim and synthesis semantics differ.

Tier A checks synthesis semantics; these would let the simulation (cocotb,
Tier B) diverge from silicon without Tier A noticing.
  - an explicit non-edge sensitivity list, e.g. `always @(a)` (yosys
    ignores it)
  - `initial` blocks and reg/logic declaration initialisers (silicon has
    none)
  - `ifdef`/`ifndef`/`elsif` on tool macros (SYNTHESIS, YOSYS, __ICARUS__,
    ...)
  - a blocking assignment (`=`) inside an edge-triggered always block: a
    register read by another block then races in simulation, and a chain
    of blocking assignments collapses register stages
  - a delay (`#5`, `assign #1`, `x <= #1 y`): synthesis ignores it
  - synthesis pragmas in comments (`synopsys translate_off`, `full_case`,
    `parallel_case`, `pragma ...`) and the full_case/parallel_case
    attributes: yosys and the simulator would read different RTL
The golden (ca67175f) has none of these.
Usage: lint.py FILE...  (exit 1 on findings)
"""
import re
import sys

TOOL_MACROS = (r"(SYNTHESIS|YOSYS|FORMAL|__ICARUS__|VERILATOR|COCOTB_SIM"
               r"|SIMULATION|SIM|GL_TEST|ICARUS)")
# (pattern, reason) pairs matched on the comment-free text.
RULES = [
    (re.compile(r"\balways\s*@\s*\((?![\s*]*\))"
                r"(?![^)]*\b(posedge|negedge)\b)[^)]*\)"),
     "explicit non-edge sensitivity list (use always @* / always_comb)"),
    (re.compile(r"\balways\s*@\s*(?![\s(*])\w"),
     "sensitivity list without parentheses"),
    (re.compile(r"\binitial\b"),
     "initial block (silicon has no initial values)"),
    (re.compile(r"\b(reg|logic|bit)\b(\s+signed)?(\s*\[[^\]]*\])?\s+\w+"
                r"(\s*\[[^\]]*\])*\s*=(?!=)"),
     "register declaration with an initialiser (silicon has no initial "
     "values)"),
    (re.compile(r"`(ifdef|ifndef|elsif)\s+" + TOOL_MACROS + r"\b"),
     "tool-dependent `ifdef (simulation and synthesis would see different "
     "RTL)"),
    (re.compile(r"\(\*[^)]*\b(full_case|parallel_case)\b[^)]*\*\)"),
     "full_case/parallel_case attribute (synthesis and simulation differ)"),
]
# Pragmas live in comments, so they are matched on the raw text.
PRAGMA = re.compile(
    r"(//|/\*)\s*(synopsys|synthesis|pragma|cadence|ambit)\b[^\n]*", re.I)
# A pragma that changes what synthesis reads.
HARMFUL_PRAGMA = re.compile(
    r"translate_(off|on)|full_case|parallel_case|synthesis_off"
    r"|synthesis_on", re.I)
# A delay: `#` + number not preceded by a module/identifier name (a
# positional parameter override such as `ripple_add #22 u (...)` is not a
# delay).
DELAY = re.compile(r"#\s*[0-9]")
# Keywords that may come right before a delay.
DELAY_KEYWORDS = {
    "assign", "begin", "else", "wire", "reg", "logic", "tri", "wand", "wor",
    "force", "deassign", "release", "repeat", "forever", "always",
    "always_ff", "always_comb", "always_latch", "final", "fork", "join",
    "do", "return",
}
EDGE_ALWAYS = re.compile(
    r"\balways_ff\b|\balways\s*@\s*\([^)]*\b(posedge|negedge)\b[^)]*\)")
BLOCKING_ASSIGNMENT = re.compile(r"(?<![<>=!])=(?!=)")
# Tokens that open or close a statement block, and the statement end.
BLOCK_TOKEN = re.compile(
    r"\b(begin|end|case|casez|casex|endcase|fork|join)\b|;")
FOLLOWED_BY_ELSE = re.compile(r"\s*else\b")
PARENTHESIS_DEPTH_CHANGE = {"(": 1, ")": -1}


def blank_out(match):
    """Replace a match by spaces, keeping its newlines."""
    return re.sub(r"[^\n]", " ", match.group(0))


def strip_comments_and_strings(text):
    """Remove comments and string literals, keeping line structure."""
    return re.sub(r'//[^\n]*|/\*.*?\*/|"(\\.|[^"\\\n])*"', blank_out, text,
                  flags=re.S)


def matching_parenthesis_end(text, open_index):
    """Return the index just after the ')' matching text[open_index]."""
    depth, index = 0, open_index
    while index < len(text):
        depth += PARENTHESIS_DEPTH_CHANGE.get(text[index], 0)
        index += 1
        if depth == 0:
            break
    return index


def statement_end(text, start):
    """End index of the statement that starts at text[start:].

    begin/end, case/endcase and fork/join aware.
    """
    first_character = re.compile(r"\S").search(text, start)
    if not first_character:
        return len(text)
    start = first_character.start()
    if text.startswith("@", start):
        # always_ff @(...) <statement>
        after_sensitivity = matching_parenthesis_end(text,
                                                     text.index("(", start))
        return statement_end(text, after_sensitivity)
    depth = 0
    for token in BLOCK_TOKEN.finditer(text, start):
        word = token.group(0)
        if word in ("begin", "case", "casez", "casex", "fork"):
            depth += 1
        elif word in ("end", "endcase", "join"):
            depth -= 1
            if depth <= 0:
                # `end else ...` continues an if statement.
                followed_by_else = FOLLOWED_BY_ELSE.match(text, token.end())
                if depth == 0 and followed_by_else:
                    continue
                if depth <= 0:
                    return token.end()
        elif word == ";" and depth == 0:
            if FOLLOWED_BY_ELSE.match(text, token.end()):
                continue
            return token.end()
    return len(text)


def blank_parameter_defaults(match):
    """Blank a parameter/localparam default (not a register initialiser)."""
    return " " * len(match.group(0))


def lint_file(path, report):
    """Lint one file, calling report(path, text, pos, why, snippet)."""
    raw_text = open(path, errors="replace").read()
    for pragma in PRAGMA.finditer(raw_text):
        if HARMFUL_PRAGMA.search(pragma.group(0)):
            report(path, raw_text, pragma.start(),
                   "synthesis pragma in a comment (yosys and the simulator "
                   "would read different RTL)", pragma.group(0))
    text = strip_comments_and_strings(raw_text)
    # parameter/localparam defaults are not register initialisers.
    text = re.sub(r"\b(parameter|localparam)\b[^;=]*=",
                  blank_parameter_defaults, text)
    for pattern, reason in RULES:
        for match in pattern.finditer(text):
            report(path, text, match.start(), reason, match.group(0))
    for delay in DELAY.finditer(text):
        before = text[:delay.start()].rstrip()
        previous = re.search(r"([A-Za-z_][\w$]*|\S)$", before)
        previous_token = previous.group(1) if previous else ""
        if (re.match(r"[A-Za-z_]", previous_token)
                and previous_token not in DELAY_KEYWORDS):
            # Positional parameter override: `mod #3 inst (...)`.
            continue
        report(path, text, delay.start(), "delay (synthesis ignores it)",
               text[delay.start():delay.start() + 20])
    for always in EDGE_ALWAYS.finditer(text):
        body_start = always.end()
        body_end = statement_end(text, body_start)
        body = text[body_start:body_end]
        # A for-loop header (`for (i = 0; i < 8; i = i + 1)`) is not a
        # register write: blank it, last header first.
        for_headers = list(re.finditer(r"\bfor\s*\(", body))
        for for_header in reversed(for_headers):
            header_end = matching_parenthesis_end(body, for_header.end() - 1)
            body = (body[:for_header.start()]
                    + " " * (header_end - for_header.start())
                    + body[header_end:])
        for assignment in BLOCKING_ASSIGNMENT.finditer(body):
            report(path, text, body_start + assignment.start(),
                   "blocking assignment in an edge-triggered always block "
                   "(use <=)",
                   body[max(0, assignment.start() - 25):
                        assignment.start() + 20])


def main():
    """Lint every file on the command line; exit 1 on any finding."""
    finding_count = 0

    def report(path, text, position, reason, snippet):
        """Print one finding with its line number."""
        nonlocal finding_count
        line = text.count("\n", 0, position) + 1
        print(f"[lint] {path}:{line}: {reason}: "
              f"{' '.join(snippet.split())[:60]}")
        finding_count += 1

    for path in sys.argv[1:]:
        lint_file(path, report)
    sys.exit(1 if finding_count else 0)


if __name__ == "__main__":
    main()
