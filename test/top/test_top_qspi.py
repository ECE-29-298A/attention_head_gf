"""End-to-end Tiny Tapeout top test.

An asynchronous SPI host and a bit-accurate 0x6B quad-output flash model
drive the pins of the top.
"""
import os
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.handle import HierarchyObject
from cocotb.triggers import FallingEdge, RisingEdge, Timer

# Make the Python reference model (python/src/attention_model.py)
# importable.
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY_ROOT / "python/src"))
from attention_model import (  # noqa: E402 (needs the path above)
    chip_attention, config_frame, decode_result_frame, quantize, tape)

# The top's OUTPUTS parameter (8 on the chip); test/top/run.py --outputs
# sets both.
OUTPUTS = int(os.environ.get("OUTPUTS", "8"))
DIMENSION = 64                     # components per query, key and value row
CHUNK_COUNT = DIMENSION // OUTPUTS  # runs needed for a whole head
# Written by python/smollm_extract.py.
SMOLLM_ACTIVATIONS = REPOSITORY_ROOT / "build/smollm_attention.npz"


def pad(row):
    """Zero-extend a short Q/K/V row to 64 components."""
    return list(row) + [0] * (DIMENSION - len(row))


def output_slice(row, chunk):
    """Return the OUTPUTS components of `row` that `chunk` computes."""
    return row[OUTPUTS * chunk:OUTPUTS * (chunk + 1)]


# TT QSPI Pmod on uio: CS0# (flash), IO0, IO1, SCK, IO2, IO3, CS1#, CS2#
# (RAMs).
IO_PINS = (1, 2, 4, 5)  # IO0..IO3
COMMAND_BITS = 32       # 8-bit command, then 24-bit address
DATA_START_RISE = 40    # after the 8 dummy clocks
READ_COMMAND = 0x6B000000  # command 0x6B, then address 0


class Flash:
    """W25Q128JV Fast Read Quad Output (0x6B) model.

    Command and 24-bit address on IO0, 8 dummy clocks, then nibbles in
    order on IO3..IO0 (high nibble first) until CS# rises. The outputs
    change after each SCK falling edge; undriven lines read as junk.
    """

    def __init__(self, random_generator):
        """Start deselected, with a one-byte memory.

        `random_generator` supplies the junk on undriven lines. The
        test replaces `memory` with the tape before each head.
        """
        self.random_generator = random_generator
        self.memory = [0]           # flash contents, one int per byte
        # Pin levels at the previous clk, for edge detection.
        self.previous_chip_select = 1
        self.previous_serial_clock = 0
        self.previous_io0 = 0
        self.serial_clock_rises = 0  # SCK rises since CS# fell
        self.command_address = 0
        self.driven_nibble = None    # driven on IO3..IO0, None when high-Z

    def uio_in_value(self):
        """uio_in: the driven nibble on the IO pins, junk elsewhere."""
        value = self.random_generator.getrandbits(8)
        if self.driven_nibble is not None:
            # Replace the junk on each IO pin with its nibble bit.
            for lane, pin in enumerate(IO_PINS):
                lane_bit = self.driven_nibble >> lane & 1
                value = value & ~(1 << pin) | lane_bit << pin
        return value

    def observe(self, chip_select, serial_clock, io0, io0_output_enable):
        """Pins in the clk cycle just started.

        The flash acts on its SCK and CS# edges.
        """
        assert not (serial_clock
                    and (chip_select or self.previous_chip_select)), (
            "SCK high while CS# high or falling (mode 0)")
        # CS# falling starts a new transaction.
        if self.previous_chip_select and not chip_select:
            self.serial_clock_rises = 0
            self.command_address = 0
        if chip_select:
            # Deselected: the IO lines are released.
            self.driven_nibble = None
        elif not self.previous_serial_clock and serial_clock:
            # SCK rising: the first 32 rises shift in the command and
            # address from IO0, which must be driven and stable.
            rises = self.serial_clock_rises
            if rises < COMMAND_BITS:
                assert io0_output_enable, (
                    f"IO0 not driven for command bit {rises}")
                assert io0 == self.previous_io0, (
                    f"IO0 changes at SCK rise {rises}")
                self.command_address = (self.command_address << 1) | io0
            self.serial_clock_rises += 1
            if self.serial_clock_rises == COMMAND_BITS:
                assert self.command_address == READ_COMMAND, (
                    f"flash command {self.command_address:#010x}")
        elif (self.previous_serial_clock and not serial_clock
              and self.serial_clock_rises >= DATA_START_RISE):
            # SCK falling after the dummy clocks: drive the next
            # nibble, high nibble of each byte first. Past the end of
            # memory the data is junk.
            nibble_index = self.serial_clock_rises - DATA_START_RISE
            address = (self.command_address & 0xFFFFFF) + nibble_index // 2
            if address < len(self.memory):
                nibble_shift = 0 if nibble_index % 2 else 4
                self.driven_nibble = self.memory[address] >> nibble_shift & 0xF
            else:
                self.driven_nibble = self.random_generator.getrandbits(4)
        # No contention: IO0 is released by the first dummy clock and
        # never driven deselected.
        if chip_select or self.serial_clock_rises > COMMAND_BITS:
            assert not io0_output_enable, (
                f"IO0 driven at SCK rise {self.serial_clock_rises}, "
                f"CS# {chip_select}")
        assert not (io0_output_enable and self.driven_nibble is not None), (
            "IO0 contention")
        # Remember this clk's levels for the next edge detection.
        self.previous_chip_select = chip_select
        self.previous_serial_clock = serial_clock
        self.previous_io0 = io0


CLOCK_PERIOD_PS = 10_000  # 10 ns clk; the SPI host is timed independently
TIMING_PROFILES = ("limit", "aligned", "jitter", "slow")
# ui_in bits driven by the SPI host.
SERIAL_CLOCK_BIT, MOSI_BIT, CHIP_SELECT_BIT = 0, 1, 2
UI_IN_IDLE = 0b100  # SCK low, MOSI low, CS# high
FRAME_BITS = 16           # bits per SPI frame


class Harness:
    """Pins of the TT top.

    The flash model is clocked by clk; the SPI host runs on its own
    timers.
    """

    def __init__(self, dut):
        """Attach to `dut` and start the per-clock pin checks."""
        self.dut = dut
        # Host timing, junk bits, busy writes.
        self.random_generator = random.Random(8)
        self.flash = Flash(random.Random(9))
        self.cycles = 0                 # clk cycles checked so far
        self.ui_in_value = UI_IN_IDLE   # the host's current ui_in
        self.run_count = 0              # runs so far; picks the profile
        self.timing_profile = TIMING_PROFILES[0]
        cocotb.start_soon(self.check_pins_every_clock())

    async def check_pins_every_clock(self):
        """Check the output pins after every rising clk edge, forever.

        At each falling edge the flash model's data goes on uio_in.
        Just after each rising edge the pin directions and fixed
        outputs are checked, and the flash pins are passed to the
        flash model.
        """
        dut = self.dut
        while True:
            await FallingEdge(dut.clk)
            dut.uio_in.value = self.flash.uio_in_value()
            await RisingEdge(dut.clk)
            await Timer(1, unit="ns")
            output_enables = int(dut.uio_oe.value)
            uio_out = dut.uio_out.value
            # Outputs: CS0#, SCK, and CS1#/CS2# held high (the Pmod has
            # no pull-ups on them). IO1..IO3 are always inputs; IO0 is
            # checked by the flash, and its output value only while
            # driven.
            assert output_enables & 0xFD == 0xC9, (
                f"pin directions {output_enables:#04x}")
            assert int(uio_out[7]) == int(uio_out[6]) == 1, (
                "RAM chip selects not high")
            assert int(dut.uo_out.value) >> 2 == 0, "unused outputs not 0"
            io0_output_enable = output_enables >> 1 & 1
            io0 = int(uio_out[1]) if io0_output_enable else 0
            self.flash.observe(int(uio_out[0]), int(uio_out[3]), io0,
                               io0_output_enable)
            self.cycles += 1

    def data_ready(self):
        """Return the level of the DRDY output pin."""
        return int(self.dut.uo_out.value[1])

    def set_pins(self, serial_clock=None, mosi=None, chip_select=None):
        """Drive the given SPI host pins; None leaves a pin as is."""
        for bit, level in ((SERIAL_CLOCK_BIT, serial_clock),
                           (MOSI_BIT, mosi),
                           (CHIP_SELECT_BIT, chip_select)):
            if level is not None:
                self.ui_in_value = (self.ui_in_value & ~(1 << bit)
                                    | level << bit)
        self.dut.ui_in.value = self.ui_in_value

    def half_period_ps(self):
        """One SCK or CS# level in ps.

        The limit is 4 clk; the host is not related to clk.
        """
        if self.timing_profile in ("limit", "aligned"):
            return 4 * CLOCK_PERIOD_PS               # SCK = clk / 8 exactly
        if self.timing_profile == "slow":
            return 103_700                     # 10.37 clk: SCK = clk / 20.74
        # Jittered, non-integer.
        return self.random_generator.randint(4 * CLOCK_PERIOD_PS,
                                             7 * CLOCK_PERIOD_PS)

    async def transfer_frame(self, word):
        """One 16-bit mode-0 frame, MSB first.

        Sends `word` on MOSI and returns the MISO bits. Ends with CS#
        high for one half period (>= 4 clk), after which DRDY is valid.
        """
        if self.timing_profile == "aligned":
            # Every pin change lands on a clk edge.
            await RisingEdge(self.dut.clk)
        # Unused ui_in bits are junk.
        junk = self.random_generator.randrange(32)
        self.ui_in_value = junk << 3 | self.ui_in_value & 7
        self.set_pins(chip_select=0, mosi=word >> 15 & 1)
        # MISO is sampled at each SCK rise, MSB first.
        received = 0
        for bit_index in range(FRAME_BITS):
            # SCK low (the first: CS# fall to SCK rise).
            await Timer(self.half_period_ps(), unit="ps")
            self.set_pins(serial_clock=1)
            received = received << 1 | int(self.dut.uo_out.value[0])
            await Timer(self.half_period_ps(), unit="ps")  # SCK high
            # MOSI changes right at the falling edge; after the last bit
            # it is junk.
            if bit_index < FRAME_BITS - 1:
                next_mosi = word >> (14 - bit_index) & 1
            else:
                next_mosi = self.random_generator.randrange(2)
            self.set_pins(serial_clock=0, mosi=next_mosi)
        if self.timing_profile == "jitter":
            await Timer(self.random_generator.randrange(3 * CLOCK_PERIOD_PS),
                        unit="ps")
        # At the limit, together with the last SCK fall.
        self.set_pins(chip_select=1)
        await Timer(self.half_period_ps(), unit="ps")
        return received

    async def wait_for_data_ready(self, name):
        """Poll DRDY at random intervals until it is high.

        Fails after 200,000 clk cycles. `name` labels the failure.
        """
        start = self.cycles
        while not self.data_ready():
            assert self.cycles - start < 200000, (
                f"{name}: timeout waiting for DRDY")
            await Timer(self.random_generator.randint(CLOCK_PERIOD_PS,
                                                      20 * CLOCK_PERIOD_PS),
                        unit="ps")

    async def run(self, token_count, shift, continue_run, expected, name):
        """One run: a config frame, then one result frame per component.

        There are OUTPUTS result frames, each read while DRDY is high.
        """
        self.timing_profile = TIMING_PROFILES[self.run_count
                                              % len(TIMING_PROFILES)]
        self.run_count += 1
        await self.transfer_frame(
            config_frame(token_count, shift, continue_run))
        if self.random_generator.randrange(2):
            # A config write while busy (DRDY low throughout) is
            # ignored.
            assert not self.data_ready(), f"{name}: DRDY right after start"
            await self.transfer_frame(config_frame(
                self.random_generator.randint(1, 16),
                self.random_generator.randrange(16),
                1 - continue_run))
            assert not self.data_ready(), (
                f"{name}: busy config write overlapped DRDY")
        actual = []
        for component in range(OUTPUTS):
            await self.wait_for_data_ready(f"{name} component {component}")
            # SCK edges while deselected (CS# high) must be ignored.
            for _ in range(self.random_generator.randrange(3)):
                self.set_pins(serial_clock=1)
                await Timer(self.half_period_ps(), unit="ps")
                self.set_pins(serial_clock=0)
                await Timer(self.half_period_ps(), unit="ps")
            result_frame = await self.transfer_frame(
                self.random_generator.getrandbits(16))
            actual.append(decode_result_frame(result_frame))
            assert not self.data_ready(), (
                f"{name}: DRDY still high 4 clk after the read")
        # After the last read the chip is idle: no further division
        # raises DRDY (one takes about 25 clk).
        for _ in range(40):
            await RisingEdge(self.dut.clk)
            assert not self.data_ready(), (
                f"{name}: DRDY after {OUTPUTS} reads")
        assert actual == expected, (
            f"{name} (N={token_count}, {self.timing_profile}): "
            f"hardware={actual}, Python={expected}")

    async def run_head(self, query, keys, values, shift=0, chunks=(0,), *,
                       name="query"):
        """Run the chunks of one head in order.

        query: 64 ints; keys, values: N rows of 64. The first chunk is a
        fresh run, the rest are continue runs. Chunk numbers are taken
        modulo 64 / OUTPUTS, so the same tests run at every OUTPUTS.
        """
        query = pad(query)
        padded_keys = []
        for row in keys:
            padded_keys.append(pad(row))
        keys = padded_keys
        padded_values = []
        for row in values:
            padded_values.append(pad(row))
        values = padded_values
        wrapped_chunks = []
        for chunk in chunks:
            wrapped_chunks.append(chunk % CHUNK_COUNT)
        chunks = wrapped_chunks
        self.flash.memory = tape(query, keys, values, chunks, OUTPUTS)
        start = self.cycles
        for run_index, chunk in enumerate(chunks):
            chunk_values = []
            for row in values:
                chunk_values.append(output_slice(row, chunk))
            expected = chip_attention(query, keys, chunk_values,
                                      score_shift=shift)
            await self.run(len(keys), shift, int(run_index > 0), expected,
                           f"{name} chunk {chunk}")
            # The chip clocks exactly the bits of the tape so far, and
            # never restarts mid-head. Pass 1 and each run's pass 2
            # read 128 bytes per token (Q and K interleaved); each
            # pass 2 also reads OUTPUTS bytes of V bit planes per
            # token. Each byte is two nibbles.
            consumed = (128 * len(keys) * (2 + run_index)
                        + OUTPUTS * len(keys) * (1 + run_index))
            nibbles_read = self.flash.serial_clock_rises - DATA_START_RISE
            assert nibbles_read == 2 * consumed, (
                f"{name}: {nibbles_read} tape nibbles read")
        assert consumed == len(self.flash.memory)
        self.dut._log.info(
            "%s (N=%d, shift=%d, chunks=%s): matches Python, %d cycles",
            name, len(keys), shift, list(chunks), self.cycles - start)

    async def run_query(self, query, keys, values, shift=0, chunk=0, *,
                        name="query"):
        """Run a single chunk of one head."""
        await self.run_head(query, keys, values, shift, (chunk,), name=name)

    async def abort(self, signal_name):
        """Hold rst_n or ena low for 3 clk with CS# high.

        The flash must be released.
        """
        dut = self.dut
        await FallingEdge(dut.clk)
        getattr(dut, signal_name).value = 0
        for _ in range(3):
            await FallingEdge(dut.clk)
        getattr(dut, signal_name).value = 1
        assert self.flash.previous_chip_select == 1, (
            f"{signal_name} low did not release flash CS")

    async def wait_for_flash(self, condition, failure_message):
        """Wait up to 1000 clk cycles for `condition()` to be true.

        Fails with `failure_message` if it never is.
        """
        for _ in range(1000):
            await RisingEdge(self.dut.clk)
            await Timer(2, unit="ns")
            if condition():
                return
        assert False, failure_message


FLOP_CELL = "gf180mcu_fd_sc_mcu7t5v0__dffq_"  # every flop of the netlist
# Name parts of other sequential cells, which power_up() cannot handle.
OTHER_SEQUENTIAL_CELLS = ("__dff", "__sdff", "__lat", "__icg")


def gate_level_flops(dut):
    """Return the PDK flop cells of a gate-level top; none for the RTL.

    Fails on any other sequential cell.
    """
    flops = []
    # tb.v wraps the top; test/top/run.py does not.
    for child in getattr(dut, "user_project", dut):
        # Cell instances are hierarchy objects; nets and ports are not.
        if isinstance(child, HierarchyObject):
            cell_name = child._def_name
            if cell_name.startswith(FLOP_CELL):
                flops.append(child)
            else:
                for sequential in OTHER_SEQUENTIAL_CELLS:
                    assert sequential not in cell_name, (
                        f"no power-up model for {cell_name}")
    return flops


# power_up() sets random values once per simulation (the first test).
POWERED_UP = False


async def power_up(dut):
    """Gate level only: give every X flop a random power-up value.

    Silicon powers up with 0/1 values. The PDK flop model powers up X,
    and 4-state logic keeps the unreset registers' X through
    reconvergent gates (pos[0] stays X across the start that clears it),
    so with X flops SCK, IO0 and DRDY go X whatever the stimulus. With
    0/1 values they do not: under the documented protocol, which this
    test follows, every power-up state gives the same pins (two-copy
    formal proof of src/, carried to the shipped netlist by an
    equivalence check).

    The value goes on the UDP output IQ1 (Q = !IQ1). The UDP itself
    still holds X, so its first capture differs and overwrites the
    deposit: that is why only X flops are set, and why no D may be X at
    that capture. Only the first test powers up; later tests keep the
    state the previous one left, as before, and any X flop then fails
    the test instead of being replaced. COCOTB_RANDOM_SEED reproduces
    the state.
    """
    global POWERED_UP
    flops = gate_level_flops(dut)
    power_up_bits = []
    # Deposit a random bit on every X flop, in the first test only.
    for flop in flops:
        udp_state = flop.gf180mcu_fd_sc_mcu7t5v0__dffq_inst.IQ1
        if not POWERED_UP and str(udp_state.value) not in ("0", "1"):
            power_up_bits.append(random.getrandbits(1))
            udp_state.value = power_up_bits[-1]
    POWERED_UP = True
    # Let the deposits propagate, then require 0/1 on every D and Q.
    await Timer(1, unit="ns")
    unknown_flops = []
    for flop in flops:
        if not {str(flop.D.value), str(flop.Q.value)} <= {"0", "1"}:
            unknown_flops.append(flop._name)
    assert not unknown_flops, (
        f"X left in {len(unknown_flops)} flops after power-up, "
        f"e.g. {unknown_flops[:4]}")
    if power_up_bits:
        dut._log.info(
            "power-up: %d of %d gate-level flops set at random (%d ones)",
            len(power_up_bits), len(flops), sum(power_up_bits))


async def start_harness(dut):
    """Power-up: rst_n low with CS# high for 3 real rising clk edges.

    Three edges is the documented minimum. Only 0-to-1 edges count. The
    clock starts high, so its first level is not an edge: the gate-level
    flop models ignore that X-to-1 step at t = 0 (only behavioural RTL
    clocks on it), and a later test may restart the clock while it is
    already high. Three edges with CS# high fill the two CS#
    synchronizer flops and the edge-detect flop; with two, the power-up
    value of the oldest one can start a run the host never asked for.
    """
    # Inputs at their idle levels, with reset asserted.
    dut.rst_n.value = 0
    dut.ena.value = 1
    dut.ui_in.value = UI_IN_IDLE
    dut.uio_in.value = 0
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    harness = Harness(dut)
    # The clock is running; every rising edge from here is real.
    await FallingEdge(dut.clk)
    await power_up(dut)
    for _ in range(3):
        await RisingEdge(dut.clk)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1
    return harness


def flash_reached(harness, serial_clock_rises):
    """Return a condition: flash selected and that many SCK rises.

    The condition is true once the flash is selected and has seen at
    least `serial_clock_rises` SCK rises.
    """
    def condition():
        """Check the flash state now."""
        return (not harness.flash.previous_chip_select
                and harness.flash.serial_clock_rises >= serial_clock_rises)
    return condition


@cocotb.test()
async def end_to_end_flash_and_host(dut):
    """Run short queries through the pins, with resets mid-read.

    Covers the tape reads, SPI frames at and above the SCK limit, busy
    config writes, and aborts by rst_n and by ena while the flash is
    being read.
    """
    harness = await start_harness(dut)
    # Directed queries: one token, another chunk, two tokens.
    await harness.run_query([1, 0, 0, 0], [[-128, 0, 0, 0]],
                            [[-128, -1, 0, 127]])
    await harness.run_query([1, 0, 0, 0], [[-128, 0, 0, 0]],
                            [[-128, -1, 0, 127]], chunk=1)
    await harness.run_query([1, 0, 0, 0], [[0, 0, 0, 0], [1, 0, 0, 0]],
                            [[-128, 0, 127, 1], [127, 1, -128, -1]])
    # 16 tokens with random values.
    random_generator = random.Random(298)
    query = [1, 0, 0, 0]
    # The maximum is at the last token.
    keys = []
    for token in range(16):
        keys.append([token - 8, 0, 0, 0])
    values = []
    for _ in range(16):
        row = []
        for _ in range(DIMENSION):
            row.append(random_generator.randint(-128, 127))
        values.append(row)
    await harness.run_query(query, keys, values, shift=1, chunk=31)

    # Abort after a flash transaction begins, then start a fresh query.
    await harness.transfer_frame(config_frame(1, 0, 0))
    await harness.wait_for_flash(flash_reached(harness, 12),
                                 "flash read never started")
    await harness.abort("rst_n")
    await harness.run_query([0, 0, 0, 0], [[0, 0, 0, 0]],
                            [[127, -128, 1, -1]])
    await harness.transfer_frame(config_frame(1, 0, 0))
    await harness.wait_for_flash(flash_reached(harness, 12),
                                 "flash read never started before ena abort")
    await harness.abort("ena")
    await harness.run_query([0, 0, 0, 0], [[0, 0, 0, 0]], [[-1, 0, 1, 127]])
    # Abort in the dummy clocks and in the data, just after the flash
    # starts driving.
    for serial_clock_rises in (36, 41):
        await harness.transfer_frame(config_frame(1, 0, 0))
        await harness.wait_for_flash(
            flash_reached(harness, serial_clock_rises),
            f"flash never reached rise {serial_clock_rises}")
        await harness.abort("rst_n")
        await harness.run_query([3, 0, 0, 0], [[5, 0, 0, 0]],
                                [[-7, 9, 11, -13]])
    dut._log.info("PASS top: tape reads, SPI target frames at and above the "
                  "SCK limit, busy config writes, reset/ena abort; "
                  "%d cycles", harness.cycles)


@cocotb.test()
async def hardware_matches_python_model(dut):
    """Compare directed edge cases and seeded random heads with Python.

    Each run_query() asserts that the chip's results equal the Python
    model's.
    """
    harness = await start_harness(dut)
    await harness.run_query(
        [127, -128, 37, -9],
        [[-128, 127, 11, 3]],
        [[-128, 127, -1, 0]],
        name="single token with signed extremes",
    )
    await harness.run_query(
        [0, 0, 0, 0],
        [[1, -2, 3, -4], [-5, 6, -7, 8]],
        [[0, 0, 127, -128], [1, -1, 126, -127]],
        name="equal scores with positive and negative rounding ties",
    )
    # Score deltas are 24, 1, 25, 0. The first two outputs distinguish
    # dropping the weight at delta 24 from retaining one at delta 25.
    await harness.run_query(
        [1, 0, 0, 0],
        [[-25, 0, 0, 0], [-2, 0, 0, 0], [-26, 0, 0, 0], [-1, 0, 0, 0]],
        [[-128, 0, -128, 127], [0, 0, 127, -128], [0, -128, 127, -128],
         [1, 1, -128, 127]],
        name="negative scores at the LUT cutoff",
    )
    # Largest 64-dim score gap (2088960): only shift 15 brings it near
    # the table.
    await harness.run_query(
        [-128] * DIMENSION,
        [[127] * DIMENSION, [-128] * DIMENSION],
        [[127, -128, 7, -11], [-1, 3, -9, 42]],
        shift=15,
        name="largest representable INT8 dot product gap",
    )
    # Shift 3: D = 19, 20, 21 round to 2, 3 (tie, half up), 3;
    # truncating gives 2, 2, 2.
    await harness.run_query(
        [1],
        [[0], [-19], [-20], [-21]],
        [[1, 2, 3, 4], [-128, 127, 0, 0], [0, 0, -128, 127],
         [64, -64, 32, -32]],
        shift=3,
        name="rounded score shift ties",
    )
    # Seeded random query with SmolLM-like small activations.
    random_generator = random.Random(2026)
    query = []
    for _ in range(DIMENSION):
        query.append(random_generator.randint(-40, 40))
    keys = []
    for _ in range(8):
        row = []
        for _ in range(DIMENSION):
            row.append(random_generator.randint(-40, 40))
        keys.append(row)
    values = []
    for _ in range(8):
        row = []
        for _ in range(DIMENSION):
            row.append(random_generator.randint(-128, 127))
        values.append(row)
    await harness.run_query(
        query, keys, values,
        shift=8, chunk=27,
        name="seeded 64-dim mixed weights",
    )
    await harness.run_query(
        [-128] * DIMENSION,
        [[-128] * DIMENSION] * 16,
        [[-128, 127, -1, 1] * 16] * 16,
        shift=15, chunk=30,
        name="sixteen maximum weights with extreme values",
    )


@cocotb.test()
async def continue_runs_share_pass_one(dut):
    """Several chunks of one head.

    A fresh run, then continue runs that reuse the maximum and the open
    read.
    """
    harness = await start_harness(dut)
    random_generator = random.Random(64)

    def random_row(low=-128, high=127):
        """Return a row of 64 random integers in [low, high]."""
        row = []
        for _ in range(DIMENSION):
            row.append(random_generator.randint(low, high))
        return row

    def random_rows(count):
        """Return `count` rows of 64 random INT8 integers."""
        rows = []
        for _ in range(count):
            rows.append(random_row())
        return rows

    # Four chunks, in an irregular order, at three token counts.
    for token_count, shift in ((16, 13), (5, 9), (1, 0)):
        query = random_row(-40, 40) if token_count == 5 else random_row()
        await harness.run_head(
            query, random_rows(token_count), random_rows(token_count),
            shift, (0, 31, 17, 5), name="four chunks")
    # A fresh run after continue runs restarts the read; a reset
    # mid-head releases the flash.
    await harness.run_head(random_row(), random_rows(3), random_rows(3), 12,
                           (9, 10), name="restart")
    # Start a continue run: the flash read must stay open (CS# low)
    # and keep clocking; then reset in the middle of it.
    rises_before = harness.flash.serial_clock_rises
    await harness.transfer_frame(config_frame(3, 12, 1))
    await harness.wait_for_flash(
        lambda: harness.flash.serial_clock_rises > rises_before + 64,
        "continue run did not clock the flash")
    assert harness.flash.previous_chip_select == 0, (
        "continue run dropped the flash read")
    await harness.abort("rst_n")
    await harness.run_query(random_row(), random_rows(2), random_rows(2), 14,
                            3, name="after abort")


@cocotb.test(skip=not SMOLLM_ACTIVATIONS.exists())
async def real_smollm_head(dut):
    """One real SmolLM-135M head through the pins.

    Layer 14, head 4, the last of 16 tokens.
    """
    import numpy as np
    activations = np.load(SMOLLM_ACTIVATIONS)
    prompt_index, layer_index, head_index = 0, 14, 4
    key_value_head_index = head_index // 3  # grouped-query attention
    chunk = 5 % CHUNK_COUNT
    query = activations["q"][prompt_index, layer_index, head_index, -1]
    keys = activations["k"][prompt_index, layer_index, key_value_head_index]
    values = activations["v"][prompt_index, layer_index, key_value_head_index]
    float_reference = activations["out"][prompt_index, layer_index,
                                         head_index, -1]
    # Host side: power-of-two INT8, per-channel V; shift makes one LUT
    # unit 0.25 nat.
    query_int8, query_exponents = quantize(query.astype(np.float64), axis=-1)
    keys_int8, key_exponents = quantize(keys.astype(np.float64),
                                        axis=(-2, -1))
    values_int8, value_exponents = quantize(values.astype(np.float64),
                                            axis=-2)
    # q.k * 2^-(eq+ek) / 8 nats, 4 units per nat.
    shift = int(query_exponents[0] + key_exponents[0, 0] + 1)
    harness = await start_harness(dut)
    await harness.run_query(query_int8.tolist(), keys_int8.tolist(),
                            values_int8.tolist(), shift, chunk,
                            name="real SmolLM head")
    # Equal to the RTL output, which run_query() asserts.
    chunk_values = []
    for row in values_int8.tolist():
        chunk_values.append(output_slice(row, chunk))
    chip_output = chip_attention(query_int8.tolist(), keys_int8.tolist(),
                                 chunk_values, score_shift=shift)
    # Back to real units: remove the 4 fractional output bits and the
    # per-channel V scale. Logged for comparison only; not asserted.
    chip_estimate = (np.array(chip_output) / 16
                     * 2.0 ** -output_slice(value_exponents[0], chunk))
    dut._log.info("SmolLM float output %s, chip %s",
                  np.round(output_slice(float_reference, chunk), 4),
                  np.round(chip_estimate, 4))
