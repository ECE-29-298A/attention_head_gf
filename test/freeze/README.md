# Behavioural freeze (golden ca67175f, `submission` RTL)

This directory is a self-contained regression that fails on any change in the
pin-level behaviour of the shipped RTL, compared with the snapshot taken at
git `ca67175f` (the signed-off `submission` design: SPI target host interface,
Q/K/V streamed from a quad SPI flash tape, 8 outputs per run). It passes on cleanups that keep behaviour, such as renames,
restyles, regrouped `always` blocks, a different hierarchy, or deleted dead
logic. It does not use `test/tb.v`, `test/Makefile`,
`python/`, `build/`, `pd_flow/` or any other test.

```
test/freeze/run_freeze.sh                 # candidate = ./src, list/top from ./info.yaml
test/freeze/run_freeze.sh /path/to/src    # or FREEZE_SRC=/path/to/src
FREEZE_INFO=/path/info.yaml ...           # candidate list/top (default <src>/../info.yaml)
FREEZE_TIERS="A" ...                      # run a subset (default "A B C"; a subset never PASSes, exit 3)
PYTHON=/usr/local/bin/python3 ...         # interpreter for python-script installs of sby/eqy
FREEZE_A_TIMEOUT=1200 ...                 # Tier A proof timeout in s (default 300)
FREEZE_SERIAL=1 ...                       # run Tier B after Tier A instead of in parallel
```

## How to use while refactoring

Run it after every edit, from the repo root:

```
test/freeze/run_freeze.sh      # about 45 s on an idle 12-core M-series laptop (285 CPU-s); 2-4 min in CI
```

Edit `src/` and `info.yaml` freely: rename files and modules, restyle, move
logic between modules, delete non-shipped files. The source list and top
module are read from `info.yaml`. The top's ports (`ui_in`, `uo_out`, `uio_in`,
`uio_out`, `uio_oe`, `ena`, `clk`, `rst_n`) must stay. Measured on this design,
each of these passes all tiers in the normal time: renaming signals, modules
and files; `.sv` to Verilog-2005 `.v`; `always_ff` to `always @(posedge clk)`;
localparams for constants; a `typedef enum` with the golden's state values;
reordered ports and declarations; split or merged `always` blocks; `ripple_add`
inlined as `+`; a new submodule; deleted `_unused` wires, `default_nettype`
lines, lint pragmas and the `fsm_encoding` attribute; comments and whitespace
stripped; ternaries as `case`/`if`; De Morgan rewrites; and all of them at
once. Keep each register's encoding (state values, bit order, polarity): a
renumbered state machine is equivalent but ends as Tier A `NOT PROVEN` (see
Known limitations). Tier B runs in parallel
with Tier A. The run ends with one line per tier and `== FREEZE PASS` or
`== FREEZE FAIL`. On a FAIL the last lines name the failing tier, its log and
its traces.

| result | meaning | what to do |
| --- | --- | --- |
| manifest FAIL | `test/freeze/golden/` was edited | restore it (`git checkout test/freeze/golden`) |
| lint FAIL | a construct whose simulation and synthesis differ | rewrite the construct named in the message |
| Tier A `REAL DIFFERENCE: counterexample ...` | the pins differ; the failing check, the first failing cycle and the VCD path are printed | open the VCD (`gold.*` vs `cand.*`) or use Tier C to find the module |
| Tier A `front end failed` / `unsupported` / `interface` | the candidate does not elaborate, uses latches, a second clock or negedge flops, or changed the top's ports | fix the RTL; the yosys error is printed |
| Tier A `NOT PROVEN within N s` | no counterexample, but no proof either. Most real datapath changes (a LUT entry, a lost `$signed`, a swapped data bit, a rounding change) end exactly like this, because the first result is thousands of cycles deep; so does an equivalent edit the proof cannot match | treat it as a possible change. Check Tier B and Tier C; if both are clean, split the edit into smaller steps, or retry with `FREEZE_A_TIMEOUT=1200`. Never bypass it. See Known limitations |
| Tier B `MISMATCH at trace line N` | the pins differ in simulation; the golden and candidate lines are printed | `diff` the two trace files named in the log; the first field is the cycle |
| Tier B `tb_freeze.v differs` / `drifted ... same simulator` | the testbench or the golden trace changed, not your RTL | restore `test/freeze/sim/`, or refresh the hashes after review |
| Tier B `GOLDEN disagrees with the reference model` / `worked example` | a testbench or simulator problem, not your RTL | restore `test/freeze/sim/`; check the iverilog version |
| Tier B `candidate does not compile` | iverilog rejects the candidate (Tier A uses yosys, which accepts more) | fix the construct iverilog names; keep the sources readable by both tools |

To localise a FAIL: Tier C checks each module (same base name and parameter
values) separately and prints PASS, FAIL, UNKNOWN or SKIP. FAIL or UNKNOWN
names a module whose ports behave differently. SKIP only means that the module
was renamed or its ports changed, so it was not compared. If Tier C is clean
and Tier A or B fails, the change is usually in the glue between modules (for
example `project.v`). Small steps make failures easy to localise.

The script exits 0 only if all four of these pass:

1. the golden check: `golden/` matches `golden/MANIFEST.sha256` and, whenever
   git commit `ca67175f` is reachable, byte-matches `git show ca67175f:<path>`
   (CI fetches full history and sets `FREEZE_REQUIRE_GIT_ANCHOR=1`, so there
   the git anchor is mandatory; the manifest alone can be edited together with
   the golden),
2. the candidate lint (`scripts/lint.py`, see below),
3. Tier A (formal),
4. Tier B (simulation).

If `FREEZE_TIERS` leaves out Tier A or Tier B, the result is INCOMPLETE (exit 3),
never PASS. The candidate may not be, or read files from, `test/freeze/golden`.

Tier C is a diagnostic and never changes the exit code. The summary prints
PASS, FAIL or SKIP for each tier. Logs, traces and counterexample VCDs are
written to `test/freeze/build/`, which git ignores.

Tools: yosys and yosys-abc, sby, iverilog/vvp, and an SMT solver. The solver
is yices if found, otherwise bitwuzla, otherwise z3. Set `FREEZE_SMT_SOLVER`
to choose one. CI uses `.github/workflows/freeze.yaml` with the pinned OSS CAD
Suite build `2026-11-01` (yosys 0.70+286, Icarus 14.0 devel, bundled python 3.11).

## Layout

| path | content |
| --- | --- |
| `golden/src/`, `golden/info.yaml` | byte-exact `git show ca67175f:<file>` copies of the 7 shipped sources and info.yaml |
| `golden/MANIFEST.sha256` | sha256 of every golden file. It is checked first on every run, and any edit or extra file fails loudly |
| `scripts/common.sh` | tool discovery, the info.yaml source-list parser and the manifest check |
| `scripts/tier_a.sh`, `formal/freeze_model.py` | Tier A pipeline: netlist transforms, FF matching, miter generation |
| `formal/contract.v` | the contract's host-behaviour monitor (which cycles and pins are compared) |
| `formal/shiftx_x.v` | front-end techmap: out-of-range part-select bits become `x` (then arbitrary) |
| `formal/a3_signals.txt`, `formal/a3_helpers.vh`, `formal/gen_a3.py` | golden-only lemma A3 (see below) |
| `scripts/tier_b.sh`, `sim/tb_freeze.v`, `sim/golden_traces.sha256` | Tier B testbench, runner and committed golden trace hashes |
| `sim/cov_freeze.v` | Tier B golden-only coverage and reference-model monitor |
| `formal/tier_c.py` | Tier C per-module diagnostic |
| `.gitattributes` | no end-of-line conversion under `test/freeze/` (byte-exact golden and testbench hashes on any checkout) |

## Contract: what "behaviour" means

Pins (docs/info.md): `ui[0]` SCK, `ui[1]` MOSI, `ui[2]` CS# of the host SPI
target; `uo[0]` MISO, `uo[1]` DRDY, `uo[7:2]` = 0; `uio` is the TT QSPI Pmod:
`[0]` flash CS#, `[1]` IO0 (driven only for command and address), `[2]` IO1,
`[3]` flash SCK, `[4]` IO2, `[5]` IO3, `[7:6]` RAM CS# (held high).

- **Observables.** `uo_out[7:0]`, `uio_out[7:0]` and `uio_oe[7:0]` are sampled
  once in every clock cycle, after that cycle's inputs are applied.
  Combinational paths from the inputs to these pins therefore count.
- **Inputs.** `ui_in`, all 8 bits of `uio_in` (including the bits the design
  does not use), `ena` and `rst_n` are arbitrary in every cycle. `clk` is the
  only clock.
- **Initial state.** Every flip-flop of both designs starts with an arbitrary
  value, and golden and candidate are independent of each other. Initial
  values written in the source are removed, because silicon has none. So
  dropping a reset, or letting an uninitialised value reach a pin, is a
  behaviour change.
- **`x` and undriven nets.** Each `x` literal and each undriven net is an
  arbitrary value in every cycle (`setundef -anyseq`), chosen separately for
  each design.
- **Assumption (the only one).** The core is held in reset (`rst_n` low, or
  `ena` low) in cycles 0, 1 and 2. Why: the SCK and CS# synchronizers
  (`sck_sync`, `cs_sync`, 3 flops each) have no reset and are cleared only by
  clocking in pin values. With a shorter reset their power-up values can make
  a CS# "rising edge" that starts a run in cycle 1 or 2 (docs/info.md: "hold
  `rst_n` low for at least 3 rising `clk` edges").
- **What is compared** (`formal/contract.v` decides, from the pins and from
  golden internals; lemma A3 proves its decisions do not depend on the power-up
  state, so they are a function of the input sequence alone):
  - `uo_out[7:2]`, `uio_out[7:4]`, `uio_out[2]`, `uio_oe[7:2]`, `uio_oe[0]`:
    every cycle (constant in the golden).
  - `uo_out[1:0]` (DRDY, MISO), `uio_out[3]` (flash SCK), `uio_out[0]` (flash
    CS#), `uio_oe[1]`: every cycle from cycle 1, while the host behaviour is
    supported (below). Cycle 0 is excluded: every register is reset
    synchronously, so the pins still show the power-up state in cycle 0.
  - `uio_out[1]` (IO0 value): as above, and only from the cycle after the
    first run start. It is decoded from `core.pos`, a counter with no reset that
    is cleared by the first run start; before that `uio_oe[1]` is 0 (the pin is
    not driven).
  - **Supported host behaviour.** Comparison pauses at a run start (a CS#
    rise accepted while the core is idle and not in reset) that (a) comes
    before 9 config bits were shifted in from cycle 3 on (`config_chain` has
    no reset: its unwritten bits would set N, `shift` and `cont`), or (b) has
    `cont = 1` before any pass-1 maximum was loaded since power-up (`max_reg`
    has no reset; a continue run uses M). It resumes in the cycle after the
    next core reset (`rst_n` or `ena` low at a clock edge), which puts every
    reset register back; from there (a) and (b) count again from zero (9 new
    config bits, a new pass-1 maximum) and `uio_out[1]` waits for the next run
    start. The documented protocol (a 16-bit config frame first; `cont = 1`
    only after a fresh run; after a reset a fresh run) never does (a) or (b).
    Everything else is compared: reset or `ena` drops at any time, frames of
    any length, frames while busy or while DRDY is high, SCK while CS# is
    high, any N and `shift`, continue runs after an abort or with another N,
    and pin timing outside the documented minimums.
- **Init-dependent windows.** In the cycles and pins that are not compared
  above (cycle 0; `uio_out[1]` before the first run start, and after a resume
  before the next run start) the contract is
  "the candidate shows SOME golden behaviour": its pins equal those of the
  golden started from `ψ(b)`, the golden power-up state matched to the
  candidate's (see Tier A). From an unsupported start to the next core reset
  only the constant pins are checked.
  The strictest contract this RTL satisfies: with any weaker assumption or a
  wider comparison the golden is not equivalent to itself.

## Tier A: formal (acceptance basis)

Notation: `G(a)` and `C(b)` are the golden and the candidate started from
initial states `a` and `b`. `≡` means equal on the compared pins and cycles of
the contract (the monitor of `contract.v` runs on the golden), for every input
sequence that meets the reset assumption and every x/undriven choice. The goal
is `∀a,b: C(b) ≡ G(a)`, plus the window rule. It is proved as three facts.

- **A3 (golden only).** `∀a,a': G(a) ≡ G(a')`, and the contract monitor gives
  the same decisions for both. Two golden copies run with independent initial
  states and independent x values, each with its own monitor. Relational helper
  invariants over golden internals (`formal/a3_helpers.vh`) make this
  3-inductive (sby smtbmc, about 5 to 15 s). Examples: once a run has started,
  the two copies hold the same `core.pos`; in token 0's bit-7 V pass, ring slot
  j is equal once its component has been loaded. The helpers name golden
  signals only, and the golden is frozen, so they do not constrain the
  candidate's structure.
- **Main miter.** `∀b: G(ψ(b)) ≡ C(b)`. The candidate's initial state `b` is
  completely free. The golden's initial state is a function `ψ` of `b`: each
  golden flip-flop bit starts with the initial value of the candidate bit it
  was matched to, or with 0 if it has no match. Matching uses lockstep
  simulation signatures from all-0 and all-1 starts (`freeze_model.py match`),
  so it does not depend on names, hierarchy or structure. The monitor reads
  golden internals that `tier_a.sh` exposes as ports of the golden model
  (`freeze_model.py` `ENVIRONMENT_SIGNALS`).
- **Power-up window.** `∀b`: in cycle 0, and for `uio_out[1]` before the first
  run start, `C(b)` equals `G(ψ(b))` (a second miter, `miter_window.sv`, SBY
  task `window`).

Together these give `G(a) ≡ G(ψ(b)) ≡ C(b)` for all `a` and `b`. This holds
for **any** `ψ`, so a poor match can make the proof slow or unsuccessful but
can never make it unsound. (The window check is the one place where the match
decides the verdict, not just the speed: an equivalent candidate must keep the
golden's registers that reach those pins (`core.state`, `core.flash_open`,
`core.spi_sck`, the divider `result`, `core.pos`) in a form the signature match
pairs bit for bit, which any rename or regroup does.) Both copies are flattened
separately, so names, hierarchy, module boundaries and expression structure do
not matter. The miter compares the pins only.

Front-end rules (both copies): `assert`/`assume`/`cover` and `$display` in the
RTL are removed (an `assume` would otherwise constrain the miter); initial
values are removed, and a RAM (a memory with write ports) with initial contents
is rejected (ROM tables are fine); the candidate top must be named
`tt_um_attention_head_gf` and have exactly the golden's ports (name, direction,
width); after flattening only posedge-`clk` `$dff` cells and combinational
cells are accepted (`freeze_model.py` whitelist), so latches, other clocks,
tri-states, formal cells (`$anyseq`, `$initstate`, ...) and blackbox
instances are a FAIL. An out-of-range bit of a variable part-select
(`v[i]`, `v[i +: 3]` with `i` past the end; a `$shiftx` cell) is made an
explicit `x` by `formal/shiftx_x.v` before `setundef`, so it too is an
arbitrary value per cycle; without that, yosys folds it to a constant and such
a candidate could PASS. Other undefined results (division by zero, `$pmux`
with several selects active) are modelled as yosys defines them, not as `x`;
Tier B (4-state) is what catches those.

The main miter is checked in two ways:

- **BMC.** `abc bmc3`, depth 20, from cycle 0. It gives quick counterexamples
  with VCD traces.
- **Unbounded proof.** An SBY `prove` portfolio:
  - `abc scorr; dc2; scorr; pdr`
  - `abc tempor -F 1; scorr; dc2; scorr; pdr`. Temporal decomposition starts
    after the first cycle. The BMC covers cycle 0 for this branch.

A run start needs a 9-bit config frame through the 2-flop synchronizer, so the
first flash command bit is about 40 cycles in and a run's first DRDY at least
about 2,400 cycles in: most real differences are found by the PDR leg (no
trace, reported as a counterexample deeper than the BMC depth) or end as
"not proven".

Tier A passes only if the BMC, the unbounded proof, the power-up window proof
and A3 all pass. A timeout
(`FREEZE_A_TIMEOUT`, default 300 s) is a FAIL. The failure message says which
case it is: a counterexample within the BMC depth (VCD under
`build/tier_a/freeze_a_bmc/`), a deeper counterexample found by PDR, or "not
proven". On a counterexample it prints the failing miter check (which pins),
the first failing cycle and the VCD path. Lemma A3 does not depend on the
candidate, so it runs in the background in parallel with the rest of Tier A.
An equivalent candidate whose registers all pair up takes about the same time
as the unmodified source. "Not proven" takes the full timeout.

## Candidate lint (gate)

`scripts/lint.py` rejects constructs whose simulation and synthesis semantics
differ, because Tier A checks synthesis semantics only and Tier B may not
exercise the divergence: an explicit non-edge sensitivity list
(`always @(a or b)`; use `always @*`), `initial` blocks and `reg`/`logic`
declaration initialisers (silicon has no initial values), `` `ifdef `` on
tool macros (`SYNTHESIS`, `YOSYS`, `__ICARUS__`, `FORMAL`, ...), a blocking
assignment (`=`) inside an edge-triggered `always`/`always_ff` block (another
block reading that register races in simulation; use `<=`), delays (`#1`),
and synthesis pragmas (`// synopsys translate_off`, `full_case`,
`parallel_case`, and the `(* full_case *)` attributes). The golden has none of
these. Tier A's front end adds two more: an implicitly declared net (a typo'd
name, or a missing declaration that leaves a 1-bit wire) and a port connection
whose width differs from the port (yosys "Resizing cell port"), because both
elaborate silently and the golden has neither. Declare the net or fix the
width, even when the result happens to be the same.

## Tier B: 4-state smoke simulation (short, not exhaustive)

The same deterministic testbench is compiled against golden and against
candidate with iverilog, and the two runs are compared.

- **Stimulus** comes from a custom xorshift generator (no `$random`) and reacts
  only to DUT outputs.
- **Flash model:** W25Q128JV Fast Read Quad Output (0x6B): command and 24-bit
  address on IO0, 8 dummy clocks, then tape nibbles on IO3..IO0 (high nibble
  first), changing after each SCK falling edge, until CS# rises; undriven IO
  lines read junk. Any other command is not answered (the candidate's `.out`
  file says so). The tape is built in the testbench from Q/K/V data
  (docs/info.md layout: pass 1, then one pass-2 chunk per run): full-range
  random, small, extreme, one dominant token, equal tokens, or graded scores
  whose spread is scaled to `shift`, so that the exp table is exercised.
- **Host:** an SPI mode-0 controller on `ui[2:0]` with 4-clk levels (the
  documented limit), 4..7 clk, 11 clk, or 2..4 clk (out of spec), and junk on
  `ui[7:3]`. A run is a 16-bit config frame, then 8 result frames, each after
  DRDY. Every scenario starts with `rst_n` low for 4 cycles and keeps to the
  contract's supported host behaviour.
- **Scenarios:**

  | scenario | what it runs |
  | --- | --- |
  | `docs` | the worked example of docs/info.md (exact tape, N = 2, config `0x0001`); the golden must return the 8 documented frames `0F40 0090 EFC0 FFE0 0000 ...` |
  | `head16` | the main use case: a full head at N = 16 (fresh + 7 continue runs) at the documented minimum timing, graded scores, shift 8; then 2 chunks at shift 6 |
  | `sweep_lo`, `sweep_hi` | every N from 1 to 14 (shift 0..8 with graded scores, shift 11..15 with full-range scores), a fresh and a continue run each |
  | `basic` | N = 1 to 4, shift 0/5/7/15; a full 8-chunk head (fresh + 7 continue runs); equal scores |
  | `n16` | N = 16: shift 12 with 3 chunks, all -128/127 extremes, a slow host with long stalls |
  | `mixed` | N = 8, 3, 5, 1, 15, 7, back to back, all host styles, busy config writes, SCK while CS# high, continue runs with another N and shift |
  | `abort` | reset and `ena` drops (1 to 5 clk) in RESTART, CMD, pass 1, pass 2 score and V, DIV_WAIT and OUTPUT; continue runs after an abort; 25-, 9-, 20- and 3..10-bit frames; a config frame while DRDY is high |
  | `stall` | N = 16, shift 15, a fresh and a continue run, with host stalls of 3,000 to 10,000 clk and CS# held low without SCK before reads; then stalls of 70,000 clk (DRDY unread with CS# high, then CS# low, then idle) |
  | `rsweep` | a reset (`rst_n` or `ena`, 1 to 3 clk) in each of the 12 cycles around the end of pass-1 score rows 0 and 1, each followed by a continue run (which uses the maximum) |
  | `random1..3` | one documented run, then 60,000 cycles of fully random pins |
  | `rflash1..2` | one documented run, then 150,000 cycles of random host traffic (frames, configs, resets, reads) against the flash model |

**Coverage and reference model.** The golden build also includes
`sim/cov_freeze.v`, a passive monitor (golden internal names, it drives
nothing and writes only `<trace>.cov`). It counts run starts, completed runs
and DRDY results, the distinct N, `shift` and continue-chunk index, and the
exp-table entries used, and checks every result of a documented run (fresh, or
a continue run of the same chain with the same N and shift, fed by the flash
model) against the docs/info.md arithmetic computed from the flash contents.
The golden disagreeing with that model, or not reproducing the worked example,
is a Tier B FAIL that names a testbench or simulator problem, not your RTL.
Tier B prints one coverage line per scenario and a total; with the full set
(golden ca67175f, Icarus 13.0): 123 completed runs, 988 DRDY results of which
766 are checked against the model (all match), all 16 N, all 16 `shift`, all
8 continue-chunk indices and all 26 exp-table outcomes (25 entries and 0).

The trace has one line per pin change, with outputs printed bit by bit, so
`x` and `z` must match too (`!==` semantics). The traces must be identical.
Cycle 0 is not traced, and `uio_out[1]` is written as `-` until that design's
own flash CS# (`uio_out[0]`) has been seen low (the windows of the contract).
The golden traces contain no `x` from cycle 1 on. The verdict compares golden and
candidate traces that are both generated in the same run, so it does not
depend on the iverilog version. As a secondary check, `sim/golden_traces.sha256`
records the sha256 of `tb_freeze.v`, the simulator version (`iverilog -V`) and
each golden trace hash. A changed testbench always fails. A golden trace hash
that differs fails with the recorded simulator version and is only a warning
with another version. A scenario without a committed hash is a FAIL. If a
change is reviewed and intended, refresh the file with
`FREEZE_UPDATE_TRACE_HASHES=1` (full scenario set only). CI uses another
Icarus build (OSS CAD Suite), so there the hash check only warns and the gate
is the live comparison. The scenarios run in parallel. A watchdog stops a
candidate run after 3,000,000 cycles (the longest golden scenario is about
350,000), and each simulation is killed after `FREEZE_B_TIMEOUT` s (default
900; a zero-delay loop never reaches the watchdog), so a candidate that hangs
cannot stall CI. The truncated trace then differs from the golden trace, and a
timeout is a FAIL. Every golden trace must end with its `end` line, so two
empty or truncated traces never match. On a MISMATCH,
`build/tier_b/mismatch_<scenario>.txt` holds the first differing trace lines
(CI uploads it with the logs).

## Tier C: per-module diagnostic (does not gate)

Each module the golden ships is paired with the candidate module of the same
base name and parameter values. Parameters are compared by value, so
`N=22` matches `N=s32'...10110`. Submodules are flattened into the module
under test. Each pair is checked with yosys `miter -equiv` from a shared
all-zero state, with no reset assumption, using
`abc scorr; dc2; scorr; pdr` with a 60 s timeout. The result is PASS, FAIL,
UNKNOWN, or SKIP (the module was renamed or removed, or its ports or
parameters changed). Use it to find which module a Tier A or Tier B failure
comes from.

## Known limitations

- **Proofs that do not converge.** Tier A converges when the candidate's
  unreset registers (`config_chain`, the synchronizers, `core.pos`, `nibble`,
  `q`, `token`, `second_pass`, the MAC ring/S/L, `max_reg.M`, the divider
  datapath) can be matched to golden ones bit for bit (renamed, regrouped,
  moved through the hierarchy are fine). Some equivalent candidates can still
  fail as "not proven", and the verdict is then FAIL, never a false PASS:
  unreset state stored in a different encoding (negated, packed differently,
  delayed), new unreset state whose value matters before it is written, or a
  reset added to an unreset register (the golden keeps the old value across a
  reset, so no register correspondence holds). Measured on this design:
  renumbering the controller's states (`IDLE = 0, RESTART = 1, ...`, a reset
  register, pins identical) is NOT PROVEN within 300 s, nor within 1200 s,
  while Tier B and Tier C pass. The FF match pairs neither the re-encoded state
  bits nor the unreset MAC score register `S`, which in cycle 0, before the
  reset acts, is updated or not depending on how the power-up state decodes. Tier A then lists the unpaired
  candidate bits (`core.state[...]`, `core.score[...]`) and suggests keeping
  the encoding. A `typedef enum` with the golden's values is proven in the
  normal time.
- **Deep differences time out.** Anything after the first DRDY is at least
  about 2,400 cycles deep (a fresh run reads 264 x N tape bytes at 8 clk each),
  far beyond a counterexample trace. Such a difference (one LUT entry, a
  divider rounding boundary, an N = 16 off-by-one) produces either a PDR
  counterexample without a trace or "not proven within the timeout"; both are
  FAIL. Tier B shows the cycle where the traces diverge, and Tier C usually
  names the module.
- **Contract windows.** Not compared: cycle 0 except the constant pins,
  `uio_out[1]` before the first run (only the window rule), and everything
  but the constant pins from an unsupported run start to the next core reset
  (see Contract). A candidate may differ from
  the golden there and still PASS, except where the window rule applies.
- **Unsupported designs.** Latches, a second clock, negedge flops and
  memories that cannot be mapped to flip-flops are reported as unsupported,
  which is a FAIL.
- **Tier B semantics.** Tier B uses iverilog's 4-state semantics, and a
  cleanup that changes how `x` propagates from the unreset registers can show
  up there. The golden trace hashes were recorded with Icarus 13.0 (stable);
  they were regenerated when the scenarios were extended (the golden RTL is
  unchanged).
- **Lemma A3** checks the golden only. It refers to golden internal names,
  which never change.
