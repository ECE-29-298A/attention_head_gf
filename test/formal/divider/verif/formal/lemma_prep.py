#!/usr/bin/env python3
"""Lint and translate a candidate-supplied seq_eq lemma file.

SPEC.md section 4, amendment A-1.

Lemma file format (SystemVerilog subset; anything else rejects the file):
  - comments (// and /* */) and blank lines;
  - statements  [label:] assert property ( <expression> ) ;
    where <expression> is a Boolean over hierarchical names of the two
    miter instances, gold.<name> (the golden) and cand.<name> (the
    candidate), e.g.
        l_q: assert property (cand.q_reg == gold.quotient);
    <name> may contain generate-block dots (gold.g_divisor.saved_divisor)
    and may be followed by a bit or part select. Constants, operators and
    $signed/$unsigned are allowed;
  - a configuration directive comment  // @config 00 | 11 | all  that
    applies to the following statements (default all), because the two
    configurations have different registers.
Rejected anywhere (word match, also inside the expression): assume,
restrict, anyconst, anyseq, anyinit, allconst, allseq, force, release,
initial, always, assign, cover, wire, reg, logic, module, include, define;
a backtick; '@', '##', '|->', '|=>' (no temporal operators); a single '='
(assignment). Every statement must reference at least one gold.* or
cand.* name.

Every lemma becomes an ASSERTION in the miter, checked from cycle 1 on
(after the cycle-0 reset edge), proven together with the port equality
a_eq. Nothing is ever assumed.

Usage:
  lemma_prep.py lint <file>
  lemma_prep.py gen  <file|none> <config 00|11> <widths.json> <out.vh>
                     <out_connect.ys>
    widths.json: Yosys write_json of the flattened miter (no lemmas), for
    the widths and signedness of the referenced nets; every referenced net
    must exist there.
"""
import json
import re
import sys

# Keywords rejected anywhere in the file (word match).
FORBIDDEN_KEYWORDS = [
    "assume", "restrict", "anyconst", "anyseq", "anyinit", "allconst",
    "allseq", "force", "release", "initial", "always", "assign", "cover",
    "wire", "reg", "logic", "module", "include", "define", "deassign", "fork",
    "task", "function",
]
# A hierarchical name in one of the two miter instances.
HIERARCHICAL_NAME = re.compile(
    r"\b(gold|cand)\.([A-Za-z_][\w$]*(?:\.[A-Za-z_][\w$]*)*)")
# One statement: [label:] assert property ( <expression> ).
STATEMENT = re.compile(
    r"^\s*(?:([A-Za-z_]\w*)\s*:\s*)?assert\s+property\s*\((.*)\)\s*$", re.S)
# A "// @config 00 | 11 | all" directive comment.
CONFIG_DIRECTIVE = re.compile(r"^\s*//\s*@config\s+(00|11|all)\s*$")
# The marker strip_comments() leaves for a directive.
CONFIG_MARKER = re.compile(r"\x00CONFIG (00|11|all)\x00")
CONFIG_STATEMENT = re.compile(r"^\s*\x00CONFIG (00|11|all)\x00\s*$")


def strip_comments(text):
    """Remove comments, keeping // @config directives as markers."""
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    lines = []
    for line in text.splitlines():
        directive = CONFIG_DIRECTIVE.match(line)
        if directive:
            lines.append(f"\x00CONFIG {directive.group(1)}\x00;")
            continue
        lines.append(re.sub(r"//.*", "", line))
    return "\n".join(lines)


# Review fix F2 (agent 2): a lemma expression is checked against a token
# WHITELIST, not only a keyword blacklist. Allowed: gold.*/cand.* names,
# numeric literals, $signed / $unsigned, pure operators, brackets and
# commas. Rejected: any other identifier (the miter's own
# first / seen / rst_n_in / clk / g_* / c_*, keywords such as
# s_eventually, disable, iff, inside, always_comb) and every
# side-effecting operator (++, --, =, op=, <<=, >>=, ...).
ALLOWED_TOKEN = re.compile(r"""\s+
  | (?P<hier>\b(?:gold|cand)\.[A-Za-z_][\w$]*(?:\.[A-Za-z_][\w$]*)*)
  | (?P<num>\d*\s*'[sS]?[bBoOdDhH]\s*[0-9a-fA-F_xXzZ?]+|\d[\d_]*)
  | (?P<sys>\$(?:signed|unsigned)\b)
  | (?P<op>===|!==|==|!=|<=|>=|&&|\|\||<<<|>>>|<<|>>|\*\*|~&|~\||~\^|\^~
         |[-+*/%&|^~!<>?:(){}\[\],])
""", re.X)


def expression_whitelist_errors(expression):
    """Return the whitelist violations in one lemma expression."""
    errors = []
    for operator in ("++", "--"):
        if operator in expression:
            errors.append(f"operator '{operator}' is not allowed")
    # A lone '=' is not a whitelisted token, so every assignment form is
    # rejected.
    position = 0
    while position < len(expression):
        token = ALLOWED_TOKEN.match(expression, position)
        if not token or token.end() == position:
            errors.append(f"token not allowed in a lemma expression: "
                          f"{expression[position:position + 20]!r}")
            break
        position = token.end()
    return errors


def parse(path):
    """Return (raw text, lemmas [(label, config, expression)], errors)."""
    raw_text = open(path).read()
    text = strip_comments(raw_text)
    errors = []
    body = CONFIG_MARKER.sub("", text)
    for keyword in FORBIDDEN_KEYWORDS:
        escaped = re.escape(keyword)
        if re.search(rf"(?<![\w$.]){escaped}\b|\${escaped}\b", body):
            errors.append(f"forbidden keyword '{keyword}'")
    for token in ("`", "@", "##", "|->", "|=>"):
        if token in body:
            errors.append(f"forbidden token '{token}'")
    if re.search(r"(?<![=!<>])=(?![=])", body):
        errors.append("single '=' (assignment) is not allowed")
    lemmas, config, statement_count = [], "all", 0
    for statement in text.split(";"):
        if not statement.strip():
            continue
        directive = CONFIG_STATEMENT.match(statement)
        if directive:
            config = directive.group(1)
            continue
        match = STATEMENT.match(statement)
        if not match:
            errors.append(f"not an 'assert property (...)' statement: "
                          f"{statement.strip()[:80]!r}")
            continue
        statement_count += 1
        label = match.group(1) or f"lemma_{statement_count}"
        expression = match.group(2)
        if not HIERARCHICAL_NAME.search(expression):
            errors.append(f"{label}: references no gold.* / cand.* name")
        for error in expression_whitelist_errors(expression):
            errors.append(f"{label}: {error}")
        lemmas.append((label, config, expression))
    labels = []
    for label, _, _ in lemmas:
        labels.append(label)
    if len(set(labels)) != len(labels):
        errors.append("duplicate lemma labels")
    return raw_text, lemmas, errors


def lint(path):
    """Print every rejection and a RESULT line; 0 if the file is clean."""
    _, lemmas, errors = parse(path)
    for error in errors:
        print("REJECT", error)
    print(f"RESULT lemma_lint statements={len(lemmas)} errors={len(errors)}")
    return 1 if errors else 0


def generate(path, config, widths_path, header_path, connect_path):
    """Write the lemma assertions and the Yosys connect script."""
    if path == "none":
        open(header_path, "w").write("// no lemma file\n")
        open(connect_path, "w").write("# no lemma file\n")
        print("RESULT lemma_gen lemmas=0 nets=0 errors=0")
        return 0
    _, lemmas, errors = parse(path)
    if errors:
        for error in errors:
            print("REJECT", error)
        print(f"RESULT lemma_gen lemmas=0 nets=0 errors={len(errors)}")
        return 1
    design = json.load(open(widths_path))
    top_names = []
    for module_name, module in design["modules"].items():
        if module.get("attributes", {}).get("top"):
            top_names.append(module_name)
    nets = design["modules"][top_names[0]]["netnames"]
    declarations, connections, assertions = [], [], []
    # Each referenced hierarchical name -> its local wire lw_<n>.
    local_wires = {}
    for label, lemma_config, expression in lemmas:
        if lemma_config not in ("all", config):
            continue

        def replace_name(match):
            """Return the local wire for one gold.* / cand.* reference."""
            full_name = f"{match.group(1)}.{match.group(2)}"
            if full_name not in nets:
                errors.append(f"{label}: net {full_name} does not exist in "
                              f"configuration {config}")
                return "1'b0"
            if full_name not in local_wires:
                wire_name = f"lw_{len(local_wires)}"
                local_wires[full_name] = wire_name
                net = nets[full_name]
                width = len(net["bits"])
                signed = "signed " if net.get("signed") else ""
                declarations.append(f"    wire {signed}[{width - 1}:0] "
                                    f"{wire_name};  // {full_name}")
                connections.append(f"connect -set {wire_name} "
                                   f"{full_name} divider_miter")
            return local_wires[full_name]
        translated = HIERARCHICAL_NAME.sub(replace_name, expression)
        assertions.append(f"        {label}: assert ({translated});")
    if errors:
        for error in errors:
            print("REJECT", error)
        print(f"RESULT lemma_gen lemmas=0 nets={len(local_wires)} "
              f"errors={len(errors)}")
        return 1
    header_lines = ["// generated by formal/lemma_prep.py from the candidate "
                    "lemma file (assertions only)"]
    header_lines += declarations
    header_lines.append("    always @* if (seen) begin")
    header_lines += assertions
    header_lines.append("    end")
    open(header_path, "w").write("\n".join(header_lines) + "\n")
    open(connect_path, "w").write("\n".join(connections) + "\n")
    print(f"RESULT lemma_gen config={config} lemmas={len(assertions)} "
          f"nets={len(local_wires)} errors=0")
    return 0


if __name__ == "__main__":
    if sys.argv[1] == "lint":
        sys.exit(lint(sys.argv[2]))
    sys.exit(generate(*sys.argv[2:7]))
