# Sources for docs/info.md

Each row maps a factual claim in `docs/info.md` (line numbers of the version with
sha256 `7cb96a3f...`, see `info_md.sha256`) to the file and line that supports it.
All paths are relative to the repository root at HEAD 4f61220 (src/ unchanged
since then; `pd_flow/final_assembly/regression/src.sha256` matches the shipped
src files). "Derived" means arithmetic on the cited facts, shown in the row.

## How it works

| info.md | Claim | Source |
|---|---|---|
| 10-11 | One query against N keys/values, N = 1..16 | `src/attention_controller.sv:32` (`last` = N-1, 4 bits); `python/src/attention_model.py:105` (`1 <= n <= 16`) |
| 12 | 64 components; pad shorter vectors with zeros | `src/attention_controller.sv:8` (Q[0..63], K[t][0..63]); `test/top/test_top_qspi.py:18-20` (`pad()`) |
| 13 | Components are signed INT8 | `src/attention_controller.sv:7`; `python/src/attention_model.py:92,165,284` |
| 13-14 | 8 of 64 outputs per run; full output = 8 runs | `src/project.v:7,13` (OUTPUTS = 8); `python/src/attention_model.py:93` (`64 // outputs` chunks) |
| 14 | Integer-only arithmetic | `python/src/attention_model.py:240-291` (`chip_attention`, integers only) |
| 17 | S = 64-term dot product | `python/src/attention_model.py:154-172` (`dot`); `src/mac_unit.v:4-5` |
| 18 | M = max of S | `src/max_reg.v:20-24`; `python/src/attention_model.py:268-272` |
| 19 | D = round((M-S)/2^shift), half up | `src/exp_lut.v:9,13-14`; `python/src/attention_model.py:201-202` |
| 20 | W = table[D], 0 if D >= 25 | `src/exp_lut.v:17-21,76-108`; `python/src/attention_model.py:205` |
| 21-22 | L = sum W; O[i] = sum W*V | `src/mac_unit.v:6-9,46-49`; `python/src/attention_model.py:278-286` |
| 23 | R = round(16*O/L), ties away from zero | `src/divider.v:3-5`; `python/src/attention_model.py:209-236` |
| 26-27 | EXP_TABLE = round(255 e^(-d/4)), 25 listed values | `src/exp_lut.v:20-21,81-105`; `python/src/attention_model.py:34-45` |
| 27-28 | W unsigned 8-bit, approximates 255 e^((S-M)/(4*2^shift)) | `src/exp_lut.v:9` (W ~ 255 e^(-D'/4), D' = round(D/2^shift)), `src/exp_lut.v:52` (W 0..255 unsigned) |
| 29 | Host picks shift 0..15 | `src/exp_lut.v:12`; `src/project.v:4,29` (shift[3:0]) |
| 29-31 | shift = eq + ek + 1 for power-of-two scales and 1/sqrt(64) | `test/top/test_top_qspi.py:357-361`; `docs/pin-protocol.md:90-94` |
| 31-33 | R signed 12-bit, 4 fractional bits; R/16 in V units; range -128.0..127.0 | `src/attention_controller.sv:41-42`; `src/divider.v:3-4,16,26`; `python/src/attention_model.py:110,218`; range: average of INT8 with non-negative weights (`src/divider.v:16`), `docs/pin-protocol.md:96-97` |
| 35 | No Q/K/V arrays stored | `src/attention_controller.sv:22` (K and V never stored; Q one byte at a time) |
| 36-37 | Tape laid out by the host in consumption order | `src/attention_controller.sv:3-5` |
| 37-38 | One 0x6B at address 0, then only clocks | `src/attention_controller.sv:4-5,91-92` |
| 38 | One tape byte per 8 clk | `src/attention_controller.sv:19-22` (SCK = clk/4, one nibble per rise, one bit per clock); `test/top/test_top_qspi.py:199` (40 + 2 rises per byte) |
| 39-41 | Pass 1 finds M; pass 2 recomputes scores, weights, 8 V values per token | `src/attention_controller.sv:7-13,25-26`; `python/src/attention_model.py:266-286` |
| 41-42 | Divide each sum by L, raise DRDY, host reads over SPI | `src/attention_controller.sv:112-116,158-163`; `src/project.v:5-7,48` |
| 42-45 | Fresh vs continue run; full head = 1 fresh + 7 continue | `src/attention_controller.sv:14-17,136-142`; `src/project.v:8-9`; `python/src/attention_model.py:78` |
| 47-48 | SPI target: synchronizers on SCK/CS#, 9-bit config shift register | `src/project.v:24-31,58-62` |
| 48-49 | Controller drives flash, feeds one bit per clock | `src/attention_controller.sv:19-24,54-56` |
| 49-53 | One shared 22-bit adder; score shift-add one K bit per clock; 8 x 20-bit ring turning every clock | `src/mac_unit.v:1-10,29-45,52`; `src/attention_controller.sv:57-65,97-104` |
| 53-54 | Pass-2 score starts at M and subtracts | `src/mac_unit.v:4-5,54`; `src/attention_controller.sv:25-26` |
| 54-55 | max_reg keeps M; exp_lut combinational round/shift/table | `src/max_reg.v`; `src/exp_lut.v:37-39,57-73`; `src/attention_controller.sv:108` (REGISTERED(0)) |
| 55-56 | Restoring divider, 23 steps + 1 round; result register is SPI shift register | `src/divider.v:6,8-10,94`; `src/attention_controller.sv:95,114` |

## How to test

| info.md | Claim | Source |
|---|---|---|
| 60-61 | Pin functions ui[0..2], uo[0..1] | `info.yaml` pinout; `src/project.v:33-36,55,59-61` |
| 62 | uio goes to the QSPI Pmod | `src/project.v:51-54`; `info.yaml` uio pinout |
| 62-63 | ui[7:3] ignored, uo[7:2] = 0, MISO always driven | `src/project.v:55-56`; `test/top/test_top_qspi.py:110` |
| 65 | Clock 10 MHz | `info.yaml` `clock_hz: 10000000` |
| 65-67 | Reset >= 3 clk with CS# high; synchronizers unreset | `src/project.v:24-28`; `test/top/test_top_qspi.py:226-237`. "Rising edges": the CS# chain is 3 flops updated on posedge clk (`src/project.v:28,58-60`) |
| 67-68 | Any CS# rise while idle starts a run | `src/project.v:40-43`; `src/attention_controller.sv:136` |
| 68-70 | rst_n or ena low aborts and deselects the flash; next run must be fresh | `src/project.v:43` (`rst_n && ena`); `src/attention_controller.sv:17,30,120-122,139-141`; `test/top/test_top_qspi.py:207-215,253-268` |
| 72-73 | Mode 0, 16-bit frames MSB first, SCK unrelated to clk | `src/project.v:1,4-6`; `test/top/test_top_qspi.py:80,132-153` |
| 77 | SCK high/low >= 4 clk; 1.25 MHz | `test/top/test_top_qspi.py:124-127` (limit profile 4 clk); `docs/pin-protocol.md:71`; derived 10 MHz / 8 |
| 78 | CS# fall to first SCK rise >= 4 clk | `test/top/test_top_qspi.py:143`; `docs/pin-protocol.md:72` |
| 79 | MOSI 4 clk before and after each SCK rise | `src/project.v:26-27` |
| 80 | Last SCK fall to CS# rise: 0 | `test/top/test_top_qspi.py:151`; `docs/pin-protocol.md:73` |
| 81 | CS# high 4 clk before next frame or reading DRDY | `test/top/test_top_qspi.py:135,152,179`; `docs/pin-protocol.md:74,79-80` |
| 83-84 | MISO valid before first rise; changes within 3 clk of SCK fall | `src/project.v:34,48` (shift on synchronized fall); `src/divider.v:94`; `src/attention_controller.sv:95`; `docs/pin-protocol.md:77-78` |
| 88-89 | Config frame format; run starts on CS# rise; all values valid | `src/project.v:4-5,29-31,61`; `python/src/attention_model.py:103-106` |
| 90-91 | Fresh run reads 264N bytes, continue 136N | `test/top/test_top_qspi.py:198` (consumed = 128N(2+i) + 8N(1+i)) |
| 91-92 | About 34,000 clk at N = 16 | Derived: 264 x 16 x 8 = 33,792 clk + 162 command clocks (`src/attention_controller.sv:144`); `docs/pin-protocol.md:51` says "about 33k" |
| 92 | 25 to 32 clk between components | `src/divider.v:6` (24 edges) plus alignment wait of up to OUTPUTS clk (`src/attention_controller.sv:113,158`); `docs/pin-protocol.md:52-53` |
| 93-94 | Result frame: bits 15..4 signed 12-bit, 3..0 zero; MOSI ignored; CS# rise ends read | `src/project.v:5-7,40-41,61`; `src/attention_controller.sv:41-44`; `python/src/attention_model.py:109-112` |
| 95-96 | 8 components in order; idle after the 8th | `src/attention_controller.sv:160-163` |
| 98-99 | Config while busy ignored; frame while DRDY high is a result read | `src/project.v:40-41,61`; `test/top/test_top_qspi.py:166-170` |
| 100-101 | cont = 1 only after a fresh run with same N and shift | `src/attention_controller.sv:17,27`; `docs/pin-protocol.md:86-89` |
| 101 | No status or error register | `src/project.v` (no such register); `src/attention_controller.sv:112` (CHECK_INVALID(0)) |
| 103-107 | Worked example inputs | `test/top/test_top_qspi.py:245-246` (third query of `end_to_end_flash_and_host`, shift 0, chunk 0) |
| 107-123 | S, W, L, tape bytes, config frame, result frames and values | `worked_example.py` / `worked_example.out` in this directory: computed with `python/src/attention_model.py` (`dot`, `exp_weight`, `tape`, `v_planes`, `config_frame`, `chip_attention`, `decode_result_frame`) on a copy of the tree. The RTL matches the model on this query: `pd_flow/final_assembly/regression/top8.log:10` ("query (N=2, shift=0, chunks=[0]): matches Python"), run on the same src hashes |
| 121-123 | Helper functions for other inputs | `python/src/attention_model.py:71,103,109,240`; `test/top/run.py` |

## External hardware

| info.md | Claim | Source |
|---|---|---|
| 127 | TT QSPI Pmod on uio | `src/project.v:2,51-54`; `info.yaml` description |
| 127-128 | Tests model a Winbond W25Q128JV | `test/top/test_top_qspi.py:28` |
| 128 | Chip only reads the flash | `src/attention_controller.sv:4-5,91-93` (only 0x6B is sent; IO0 output only for command/address) |
| 131-136 | Tape layout table | `src/attention_controller.sv:7-13`; `python/src/attention_model.py:71-100` |
| 138-140 | V bit-plane order, c0 in MSB | `python/src/attention_model.py:60-68`; `src/attention_controller.sv:11-12` |
| 140-141 | Host chooses the 8 components; 19,456 bytes at N = 16 | `python/src/attention_model.py:84-89` (128N(1+8) + 8N x 8 = 19,456); `docs/pin-protocol.md:135-137` |
| 143-144 | 0x6B + 24-bit address on IO0, 8 dummy clocks, IO3..IO0 high nibble first, SCK = clk/4 | `src/attention_controller.sv:19-21,91-93,144`; `test/top/test_top_qspi.py:27-30,58-70` |
| 144-147 | Flash must take single-line commands and have quad output enabled; no other command sent | Derived from the above (commands only on IO0; data on IO2/IO3). The Quad Enable bit name is from `docs/pin-protocol.md:160-165` (flash datasheet fact, not in RTL) |
| 147-148 | CS0# low from a fresh run through continue runs | `src/attention_controller.sv:14-17,53,90` |
| 148-151 | CS0#, SCK, CS1#, CS2# always driven, including reset; RAMs unused | `src/project.v:51-54` (uio_oe constant except bit 1); `src/attention_controller.sv:120-123` (reset: CS0# high, SCK low); `test/top/test_top_qspi.py:108-109` |
