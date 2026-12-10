![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg)

# Single-tile INT8 attention

`tt_um_attention_head_gf` is a [Tiny Tapeout](https://tinytapeout.com) design for GF180 that
computes one row of a transformer attention head in a single 1x1 tile at 10 MHz.

By Samuel Zhang, Eugene Zhao and Felix Deng.

## What it does

The chip takes one query vector Q, N key vectors K[t] and N value vectors V[t]
(N = 1 to 16, 64 components each, all signed INT8). It returns the softmax-weighted
average of the V vectors:

```
S[t] = Q · K[t]                      64-term INT8 dot product
W[t] = 255 * e^((S[t] - max S) / (4 * 2^shift))   from a 25-entry table
R[i] = 16 * sum(W[t] * V[t][i]) / sum(W[t])       signed 12-bit, 4 fractional bits
```

All arithmetic is integer. The host picks `shift` (0 to 15) to set the score scale.
Each run returns 8 of the 64 output components, so a full output row takes one fresh
run and 7 continue runs.

The chip stores no Q, K or V. The host writes them to a quad SPI flash on a
Tiny Tapeout QSPI Pmod as one byte stream (the *tape*), and the
chip streams it with a single Fast Read Quad Output (`0x6B`) command. The host sends a
16-bit config frame over SPI, waits for DRDY, then reads the 8 results back over SPI.

| | |
|---|---|
| Host interface | SPI target, mode 0: `ui[0]` SCK, `ui[1]` MOSI, `ui[2]` CS#, `uo[0]` MISO, `uo[1]` DRDY |
| Flash interface | QSPI Pmod on `uio[7:0]` |
| Clock | 10 MHz |
| Run time | about 3.4 ms for a fresh run at N = 16 |

The full datasheet, with the exact rounding, SPI timing, tape layout and a worked
example, is in [docs/info.md](docs/info.md).

## Documentation

- [docs/info.md](docs/info.md): datasheet. Covers what the chip computes, the pins, the SPI protocol, the flash tape format and a worked example.
- [docs/design.md](docs/design.md): datapath notes. Covers the MAC ring, the V bit-plane layout, how the host picks `shift`, and the design trade-offs.
- [test/README.md](test/README.md): every testbench and formal proof, and how to run them.

## Repository layout

| Path | Contents |
|---|---|
| `src/` | RTL: `project.v` (top and SPI target), `attention_controller.sv`, `mac_unit.v`, `ripple_add.v`, `max_reg.v`, `exp_lut.v`, `divider.v`. Also the hardening config, SDC files and the TT KLayout DRC deck |
| `test/` | Simulations (cocotb, Verilator), formal proofs, the behavioural freeze, coverage, chip-level equivalence and post-layout spot checks |
| `python/` | Bit-exact reference model (`src/attention_model.py`) that the tests compare against, its own tests, and a script that extracts real Q/K/V from SmolLM-135M |
| `gds/`, `lef/` | Hardened layout and abstract |
| `info.yaml` | Tiny Tapeout project description and pinout |

## Running the tests

```
cd test && make                           # whole chip, RTL (cocotb + Icarus)
cd test && make GATES=yes                 # whole chip, gate level (needs a harden)
cd test/blocks && make max_reg            # also exp_lut, mac_unit
python test/divider/run.py                # Verilator
python test/controller/run.py             # Verilator, controller and datapath
pytest python/                            # reference model
test/formal/run_formal.sh                 # SymbiYosys proofs for every block, about 2 min
test/freeze/run_freeze.sh                 # fails on any pin-level change from the submitted RTL
```

Install the Python packages with `pip install -r test/requirements.txt`. The formal,
coverage and post-layout scripts need further tools; each folder's README lists them.

## License

[Apache 2.0](LICENSE).
