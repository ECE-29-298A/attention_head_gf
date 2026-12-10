# Post-layout spot checks

The signoff gate (`pd_flow/scripts/signoff_gate.py` on `physical-design`) covers equivalence (LEC), setup and
hold at 9 corners, slew/cap/fanout, LVS, DRC, antenna and the TT precheck. This folder adds quick spot checks
of the other verification methods: STA checks the gate leaves out, a rough crosstalk bound, CDC, RDC, glitch
analysis, gate-level simulation with SDF, IR drop, electromigration, SPICE across PVT, and Monte Carlo.

They are spot checks, not signoff: each one is small, uses default settings, and has the limits listed with
it. Each prints PASS or FAIL and, where one makes sense, runs a control that must fail.

## Run

```
test/post_layout_spot_checks/run_all.sh                 # cdc rdc sta ir sdf spice, about 4 min on 12 cores
test/post_layout_spot_checks/run_all.sh mc              # Monte Carlo only, about 15 min
test/post_layout_spot_checks/run_all.sh sdf rdc         # any subset
```

- The harden checked is `$CHIP_RUN`, or else `~/ttharden/orch_7026faf_arm64/runs/wokwi` (the accepted final
  harden, netlist sha256 `faee9843…`). The PDK is found from that run's `resolved.json`; `PDK` overrides it.
- Results go to `test/post_layout_spot_checks/build/` (ignored by git): `<check>.txt` per check and `SUMMARY`.
- Tools: Python 3, yosys, Icarus Verilog with cocotb, ngspice, and docker with the LibreLane image
  `ghcr.io/librelane/librelane:3.0.14` (OpenSTA and OpenROAD, for `sta` and `ir`).
- The RTL proof (`rdc`) reads `src/`; everything else reads the harden. Rerun after a new harden or RTL edit.

## The checks

| Check | Script | Method | Gated (must hold) | Control |
|---|---|---|---|---|
| `sta` | `sta/run_sta.sh` | OpenSTA on the final netlist and SPEF, 9 corners, coupling caps at 0x, 1x, 2x | at 1x: `check_setup` clean, no violators (min pulse width, min period, slew, cap, fanout), no recovery/removal paths, MPW, setup and hold slack >= 0; at 0x and 2x: setup and hold slack >= 0 | setup/hold at 1x match the flow's report |
| `ir` | `ir/run_ir_em.sh` | OpenROAD PSM, static IR and power-grid EM, ss/tt/ff libraries, default activity and activity 1.0, max RC | IR drop < 1% of VDD; worst EM current < the tech LEF's DC limit | |
| `sdf` | `sdf/run_sdf.sh` | the cocotb test of `test/top` on the powered netlist with SDF back-annotated (Icarus), 100 ns clock, max_ss / nom_tt / min_ff, with a pulse monitor on the decoded pins | 3 tests pass; no level shorter than 5 ns on DRDY, IO0 or the IO0 enable | max_ss at 10, 20 and 30 ns clocks must fail (zero-delay passes at 10 ns) |
| `cdc` | `cdc/cdc_glitch.py` | netlist structure | SCK and CS# each go through 2 single-fanout flops before any logic; every output pin is a constant, a buffered flop, or one of the 3 known decoded pins, whose cones start only at flops | |
| `rdc` | `rdc/rdc_check.py` | SAT (yosys) on the RTL's next-state function | the reset-determined state is the same whether reset releases at an edge or one edge later | the same proof over all state bits must fail |
| `spice` | `spice/hold_path.py pvt` | ngspice, the tightest hold path (two `dffq_1`), 7 PVT points x rising/falling data, bisection on clock skew | hold margin > 0 everywhere | |
| `mc` | `spice/hold_path.py mc` | the same, 150 Monte Carlo seeds x 2 directions: ff -40C 3.6V with local mismatch; typical 25C 3.3V with global variation and mismatch | no sample fails at the STA skew | the spread must be non-zero (the statistical models are active) |

## Results (2026-12-09, final harden `orch_7026faf_arm64`, netlist `faee9843…`, repo `3b95a3fb`)

All checks pass. The outputs are in `evidence/2026-12-09_7026faf/`.

**STA.** At the flow's setting (1x coupling), all 9 corners are clean: no `check_setup` findings, no
violators, no recovery/removal paths (every flop is a plain `dffq` and the reset is synchronous), and min pulse
width slack is at least 48.3 ns. Setup and hold match the flow (worst setup 41.23 ns at max_ss; worst hold
0.12 ns at max_ff). With coupling doubled, a pessimistic stand-in for crosstalk, setup slack stays at
>= 34.97 ns and hold at >= 0.09 ns. Up to 236 pins go over the 3 ns slew limit at ss (worst 3.82 ns); this is
reported, not gated.

**IR drop and EM.** The worst static drop is 59 µV (0.0016% of VDD), at ff with default activity. Every net
toggling every cycle (activity 1.0) gives 4.0 mW and a 51 µV drop. The worst power-grid current is 8.1% of the
Metal1 DC limit and 7.1% of the per-via limit. These use each layer's minimum width and a single cut per via;
the real rails and via arrays are larger, so the real use is lower.

**Gate-level simulation with SDF.** At the 100 ns clock all 3 tests pass at max_ss, nom_tt and min_ff. The
pulse monitor saw 482 DRDY, 49 IO0-enable and 16,019 IO0 edges and no level shorter than 5 ns. The controls
fail as required: max_ss at 10 ns (SCK high while CS# is high), and at 20 and 30 ns (wrong results). Max_ss at
40 ns passed in an earlier run: the 58 ns critical path is a ripple-carry chain that the test data rarely
fully exercises.

**CDC.** SCK (`ui_in[0]`) and CS# (`ui_in[2]`) each go through a 2-flop synchronizer (`_2067_`→`_2068_`,
`_2070_`→`_2071_`) whose first flop drives only the second. MOSI goes straight into the config shift mux; the
protocol holds it from 4 clk before to 4 clk after the SCK rise (`src/project.v`). The flash IO lines go
straight into logic; they are timed against the SCK the chip drives (SDC input delay). No CDC tool was run, only
this structure check.

**RDC.** There is one reset, `rst_n && ena`, synchronous to `clk`. Because TT's `rst_n` is not synchronized
inside the design, its release can land at different cycles for different flops. After 3 reset cycles from any
power-up state, 55 of the 600 RTL state bits are fixed by the reset (the FSM state, the flash and SCK controls,
the divider's step and result, the CS# synchronizer). The other 545 keep power-up values. **Proved:** those 55
bits are the same whether reset releases at an edge or one edge later. So a flop that sees the release a cycle
late leaves the chip in a state it could have reached anyway. The control (the same proof over all 600 bits)
fails on `pos[0]`, as it must: `pos` runs only out of reset. The free bits are covered by the power-up proof
(`pd_flow/postsignoff/gl_test/formal` on `physical-design`), which allows any values there.

**Glitches.** Three output pins are decoded through gates rather than driven by a flop:

| Pin | Function | Decoded from |
|---|---|---|
| `uo_out[1]` DRDY | `state == OUTPUT` (100) | `state[2:0]` |
| `uio_oe[1]` IO0 enable | `state == CMD (110) && !pos[7]` | `state[2:0]`, `pos[7]` |
| `uio_out[1]` IO0 data | from `pos[6:2]` | `pos`, `mac.sel[2]` |

The state encoding is IDLE 000, DIV_START 001, RESTART 010, VALUE 011, OUTPUT 100, DIV_WAIT 101, CMD 110,
SCORE 111. Most transitions change bits in a way that cannot pass through 100 or 110 on the way. **One
can: IDLE→SCORE (000→111), the start of a continue run.** All three bits switch, and if `state[2]` arrives
first the pins briefly decode OUTPUT (DRDY high) or CMD (IO0 driven). A reset from SCORE, CMD or DIV_WAIT can do
the same, but nobody reads the pins during reset. STA bounds the widest possible pulse by the spread of path
arrivals at the pin: 1.3 ns at ff, 2.2 ns at tt, 4.5 ns at ss for DRDY, a little less for the enable. The
SDF simulation saw no such pulse at any corner, but Icarus filters pulses shorter than a gate delay, so that
does not rule it out.

The protocol covers it. The change happens about 3 clk after the host's CS# rise (2 synchronizer flops and
the edge detect), and `docs/info.md` requires the host to keep CS# high for 4 clk before reading DRDY. So a host
that keeps the rule cannot see the pulse. An IO0-enable pulse means at most a few ns of contention with the
flash on IO0, at a time when nothing samples IO0. Registering DRDY, or a one-hot state, would remove both if
it ever mattered. IO0 data changes 2 clk away from the SCK rise the flash samples on, so its decode is harmless.

**SPICE and PVT.** The tightest hold path is `_2128_`→`_2108_` (`core.mac.ring`), a flop driving a flop
directly; STA slack 0.116 ns at max_ff after 0.25 ns of clock uncertainty (0.366 ns without it). SPICE margin,
the critical skew less the STA skew:

| Corner | Falling data (ps) | Rising data (ps) |
|---|---|---|
| ff -40C 3.6V (max_ff) | 276 | 272 |
| tt 25C 3.3V | 388 | 466 |
| ss 125C 3.0V | 725 | 886 |
| fs -40C 3.6V | 395 | 356 |
| sf -40C 3.6V | 296 | 394 |
| ff 125C 3.6V | 356 | 417 |
| ff -40C 3.0V | 337 | 333 |

The smallest margin, 272 ps, is above STA's 116 ps slack: STA with its uncertainty is the more conservative of
the two here.

**Monte Carlo.** 0 of 600 samples fail.

| Run | Samples | Critical skew mean / sd (ps) | Worst sample's margin (ps) | Mean − 4.5 sd, as margin (ps) |
|---|---|---|---|---|
| ff -40C 3.6V, local mismatch | 150 seeds x 2 directions | 333.9 / 14.4 | 221.6 | 204.7 |
| typical 25C 3.3V, global variation + mismatch | 150 seeds x 2 directions | 526.0 / 39.7 | 375.9 | 247.5 |

Local mismatch between the two flops moves the hold requirement by about 14 ps (1 sd), small against the
~270 ps margin.

## Limits

- **STA:** the coupling sweep grounds the coupling caps with a scale factor. It is a bound, not crosstalk
  analysis, which this toolchain does not have.
- **IR/EM:** static analysis only (no dynamic IR or vectors), and EM covers only the power grid, not signal
  nets.
- **SDF:** Icarus does not apply the SDF's TIMINGCHECK (setup/hold) entries. About 600 conditional IOPATHs on
  mux and xor-type cells do not match the models' specify paths and keep the models' 1 ns default. The
  benches change the clock period, sampling point and power-up wait of a copy of the test; the repo's test is
  not touched.
- **CDC:** structure only; there is no metastability or reconvergence analysis.
- **RDC:** a one-cycle release skew, on the RTL; the netlist is tied to the RTL by the chip equivalence
  (`test/chip_equiv`).
- **Glitch:** the hazard list was done by hand from the state encoding (above); the scripts give the cones and
  the STA width bound.
- **SPICE and MC:** one path, with the library's schematic cell netlists (no layout parasitics; they switch
  faster than the Liberty model, the pessimistic direction for hold) and lumped loads from STA. Clock slews
  are STA's at each corner; the skew for the extra PVT points is max_ff's.
