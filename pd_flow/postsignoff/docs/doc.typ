#import "/tt/docs/typst/src/tt.typ" as tt
#let horizontalrule = tt.lib.horizontalrule()
#let blockquote = tt.lib.blockquote

#show: tt.datasheet.project.with(
    title: str("Single-tile INT8 attention"),
    author: ("Samuel Zhang","Eugene Zhao","Felix Deng",),
    repo_link: "N/A",
    description: str("64-dim INT8 attention head (8 outputs per run), SPI target host interface, Q/K/V streamed from a quad SPI flash tape (TT QSPI Pmod)"),
    address: "----",
    clock: "10 MHz",
    type: "HDL",
)

= How it works
The chip computes one row of an attention head: one query vector Q against N
key vectors K\[t\] and value vectors V\[t\], t = 0 to N-1, with N from 1 to 16.
Vectors have 64 components (pad shorter ones with zeros), and every component
is a signed 8-bit integer (INT8, -128 to 127). One run returns 8 of the 64
output components, so a full output takes 8 runs. All arithmetic is integer:

```
S[t] = Q[0]*K[t][0] + ... + Q[63]*K[t][63]     score
M    = max of S[t]                             maximum
D[t] = round((M - S[t]) / 2^shift)             half up
W[t] = EXP_TABLE[D[t]], or 0 if D[t] >= 25     weight
L    = sum of W[t]
O[i] = sum of W[t] * V[t][i]
R[i] = round(16 * O[i] / L)                    ties away from 0
```

`EXP_TABLE[d] = round(255 * e^(-d/4))` = 255, 199, 155, 120, 94, 73, 57, 44,
35, 27, 21, 16, 13, 10, 8, 6, 5, 4, 3, 2, 2, 1, 1, 1, 1. So W\[t\] is an unsigned
8-bit approximation of the softmax numerator `255 * e^((S[t] - M) / (4 * 2^shift))`,
and the host picks `shift` (0 to 15) to set the score scale. With Q and K
stored as `q * 2^eq` and `k * 2^ek` and the usual 1/sqrt(64) score scaling,
use `shift = eq + ek + 1`. The result R\[i\] is a signed 12-bit number with 4
fractional bits: R\[i\] / 16 is the average of V's component i weighted by W,
in V's units, between -128.0 and 127.0.

#strong[Data flow.] The chip holds no Q, K or V arrays. It reads them from a quad SPI
flash as one byte stream, the #emph[tape], laid out by the host in the order the chip
uses them. The chip sends one Fast Read Quad Output command (`0x6B`) at address
0 and then only clocks the flash, taking one tape byte every 8 clock cycles.
Pass 1 reads one score row (Q and K\[t\] interleaved) per token and keeps the
maximum M. Pass 2 reads every score row again, turns each score into W\[t\], and
reads 8 V values per token into 8 running sums. The chip then divides each sum
by L and raises DRDY; the host reads each result over SPI. A #emph[fresh] run
(`cont = 0`) restarts the flash read and does pass 1 plus one pass-2 block. A
#emph[continue] run (`cont = 1`) keeps M and the open flash read and does only the
next pass-2 block, so a full head is one fresh run and 7 continue runs.

#strong[Hardware.] `project.v` is the SPI target: synchronizers on SCK and CS\# and a
9-bit configuration shift register. `attention_controller.sv` drives the flash
and feeds the tape to the datapath one bit per clock. `mac_unit.v` has one
22-bit adder that is shared, in different cycles, by the score (shift-and-add,
one K bit per clock) and by the 8 V sums (one V bit per clock); the 8 sums are
20-bit registers in a ring that turns every clock, so each V bit meets its own
sum. In pass 2 the score register starts at M and subtracts, so it holds M - S
directly. `max_reg.v` keeps M, `exp_lut.v` is the combinational round, shift and
table, and `divider.v` is a restoring divider (23 steps plus a rounding step)
whose result register doubles as the SPI output shift register.

= How to test
#strong[Pins] (see the pinout table): the host is an SPI controller on `ui[0]` SCK,
`ui[1]` MOSI, `ui[2]` CS\# and `uo[0]` MISO, and reads DRDY on `uo[1]`. The
`uio` pins go to the QSPI Pmod (see External hardware). `ui[7:3]` are ignored,
`uo[7:2]` are 0, and MISO is always driven.

#strong[Clock and reset.] Clock 10 MHz (one `clk` = 100 ns). Hold `rst_n` low for at
least 3 rising `clk` edges with CS\# high: the SCK and CS\# synchronizers have no reset
and are cleared by clocking in CS\# = 1. Keep CS\# high whenever no frame is being
sent, because any CS\# rising edge while the chip is idle starts a run. `rst_n`
or `ena` low aborts a run and deselects the flash; the next run must then be a
fresh run.

#strong[SPI.] Mode 0 (CPOL = 0, CPHA = 0), 16-bit frames, MSB first, each framed by
CS\# low. SCK need not be related to `clk`, but these minimums apply:

#figure(
  align(center)[#table(
    columns: (50%, 50%),
    align: (auto,auto,),
    table.header([Rule], [Minimum],),
    table.hline(),
    [SCK high, and SCK low (so SCK is at most 1.25 MHz)], [4 `clk` each],
    [CS\# falling edge to the first SCK rising edge], [4 `clk`],
    [MOSI stable before and after each SCK rising edge], [4 `clk` each],
    [Last SCK falling edge to CS\# rising edge], [0],
    [CS\# high after a frame, before the next frame or reading DRDY], [4 `clk`],
  )]
  , kind: table
  )

MISO is valid before the first SCK rise and changes within 3 `clk` (plus pad
delay) after each SCK falling edge.

#strong[One run.]

+ Send the config frame `0000000`, `cont`, `shift[3:0]`, `N-1[3:0]`. The run
  starts on the CS\# rising edge. Any 4-bit `N-1` and `shift` is valid.
+ Wait for DRDY high. A fresh run reads 264 x N tape bytes and a continue run
  136 x N, at 8 `clk` per byte: about 34,000 `clk` (3.4 ms) for a fresh run at
  N = 16. Later components follow about 25 to 32 `clk` after each read.
+ Read a 16-bit result frame (MOSI is ignored): bits 15 to 4 are R\[i\] as a
  signed 12-bit number, bits 3 to 0 are 0. The CS\# rising edge ends the read.
+ Repeat steps 2 and 3 for components 0 to 7. After the 8th read the chip is
  idle and accepts the next config frame.

A config frame sent while the chip is busy is ignored, and a frame sent while
DRDY is high counts as a result read, so read all 8 results (or reset) before
the next config frame. `cont = 1` is valid only after a fresh run of the same
query, with the same N and `shift`. There is no status or error register.

#strong[Worked example.] This query is from `end_to_end_flash_and_host` in
`test/top/test_top_qspi.py`\; the expected values are from `chip_attention()` in
`python/src/attention_model.py`. Unlisted components are 0. N = 2, `shift` = 0,
Q = (1, …), K\[0\] = 0, K\[1\] = (1, …), V\[0\] = (-128, 0, 127, 1, …),
V\[1\] = (127, 1, -128, -1, …). Then S = (0, 1), W = (199, 255) and L = 454.
The 528-byte tape is all `0x00` except (address: bytes):

```
0x000: 01                        pass 1 row 0
0x080: 01 01                     pass 1 row 1
0x100: 01                        pass 2 row 0
0x180: 80 20 20 20 20 20 20 30   V of token 0
0x188: 01 01                     pass 2 row 1
0x208: 30 90 90 90 90 90 90 D0   V of token 1
```

Send config frame `0x0001`. The 8 result frames must be `0x0F40`, `0x0090`,
`0xEFC0`, `0xFFE0`, then `0x0000` four times: R = 244, 9, -260, -2, 0, 0, 0, 0,
that is 15.25, 0.5625, -16.25, -0.125 and 0. For other inputs, `tape()`,
`config_frame()`, `decode_result_frame()` and `chip_attention()` in the same
Python file build the tape and the expected results.

= External hardware
A #strong[Tiny Tapeout QSPI Pmod] on the `uio` pins, with the tape in its flash (the
tests model a Winbond W25Q128JV). The chip only reads the flash; program it
before the first run. The tape starts at address 0:

#figure(
  align(center)[#table(
    columns: (33.33%, 33.33%, 33.33%),
    align: (auto,auto,auto,),
    table.header([Block], [Bytes], [Contents],),
    table.hline(),
    [Score row t], [128], [Q\[0\], K\[t\]\[0\], Q\[1\], K\[t\]\[1\], …, Q\[63\], K\[t\]\[63\]],
    [Pass 1], [128 x N], [score rows 0 to N-1],
    [Pass-2 block], [136 x N], [for each t: score row t, then 8 V bytes],
    [Tape], [], [pass 1, then one pass-2 block per run, in run order],
  )]
  , kind: table
  )

The 8 V bytes of token t carry the 8 components c0 to c7 this run returns, by
bit plane: byte j holds bit 7-j of c0, c1, …, c7, with c0 in the MSB
(`v_planes()`). The host chooses which 8 of the 64 components each block
carries. A full head at N = 16 is 19,456 bytes.

The flash receives `0x6B` and a 24-bit address on IO0 only, 8 dummy clocks,
then returns data on IO3 to IO0, high nibble first, at SCK = `clk`/4. It must
therefore accept single-line SPI commands at reset release (not QPI or a
continuous-read mode) and have quad output enabled (the Quad Enable bit on W25Q
parts); the chip sends no other command. The chip keeps CS0\# low from a fresh
run through its continue runs, so the tape must not change in between. It
drives CS0\#, SCK and the RAM selects CS1\#/CS2\# (held high, so the Pmod's RAMs
are unused) at all times, including during reset, so a flash programmer must
not drive those lines at the same time.


= Project Pinout
== Digital Pins
#align(center)[#table(
    columns: 4,
    align: left,
    table.header(
        [\#], [Input], [Output], [Bidirectional]
    ),
    raw("0"), str("SPI SCK"), str("SPI MISO"), str("Flash CS0#"),
raw("1"), str("SPI MOSI"), str("DRDY (result ready)"), str("Flash IO0"),
raw("2"), str("SPI CS#"), [], str("Flash IO1"),
raw("3"), [], [], str("Flash SCK"),
raw("4"), [], [], str("Flash IO2"),
raw("5"), [], [], str("Flash IO3"),
raw("6"), [], [], str("CS1# (Pmod RAM A, held high)"),
raw("7"), [], [], str("CS2# (Pmod RAM B, held high)"),

)]

