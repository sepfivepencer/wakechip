"""Randomized test shared by mul_shiftadd.sv and mul_booth.sv.

Both multipliers have the same ports, so one testbench checks both. The
toplevel name tells us which one we are testing. We also record how many
cycles each multiply takes, for the cycle-count chart.
"""

import json
import random

import cocotb
from cocotb.triggers import FallingEdge, RisingEdge
from cocotb_coverage.coverage import CoverCross, CoverPoint, coverage_db

from common.tb import (
    MASK64, N_RANDOM, RESULTS_DIR, VALUE_CLASSES, check_coverage, rand32,
    rand_in_class, seed_note, start_clock_and_reset, to_signed, value_class,
)

# RISC-V M-extension flavours: (a_signed, b_signed)
MODES = {"MUL/MULH": (1, 1), "MULHSU": (1, 0), "MULHU": (0, 0), "us": (0, 1)}


def mul_model(a: int, b: int, a_signed: int, b_signed: int) -> int:
    av = to_signed(a, 32) if a_signed else a
    bv = to_signed(b, 32) if b_signed else b
    return (av * bv) & MASK64


def make_sampler(name):
    @CoverPoint(f"{name}.mode", xf=lambda m, a, b: m, bins=list(MODES))
    @CoverPoint(f"{name}.a", xf=lambda m, a, b: value_class(a), bins=VALUE_CLASSES)
    @CoverPoint(f"{name}.b", xf=lambda m, a, b: value_class(b), bins=VALUE_CLASSES)
    @CoverCross(f"{name}.mode_x_a_x_b", items=[f"{name}.mode", f"{name}.a", f"{name}.b"])
    def sample(m, a, b):
        pass

    return sample


async def multiply(dut, a, b, a_signed, b_signed) -> tuple[int, int]:
    """Run one multiply. Returns (product, cycles from start to done)."""
    await FallingEdge(dut.clk)
    assert not int(dut.busy.value), "multiplier busy while idle"
    dut.a.value, dut.b.value = a, b
    dut.a_signed.value, dut.b_signed.value = a_signed, b_signed
    dut.start.value = 1
    await RisingEdge(dut.clk)  # start is sampled here: cycle 0
    await FallingEdge(dut.clk)
    dut.start.value = 0
    # Scribble on the inputs: the DUT must have latched them already.
    dut.a.value, dut.b.value = random.getrandbits(32), random.getrandbits(32)
    cycles = 0
    while True:
        await RisingEdge(dut.clk)
        cycles += 1
        await FallingEdge(dut.clk)
        if int(dut.done.value):
            return int(dut.p.value), cycles
        assert cycles < 100, "multiplier never finished"


@cocotb.test()
async def mul_random(dut):
    name = dut._name  # "mul_shiftadd" or "mul_booth"
    sample = make_sampler(name)
    seed_note(dut)
    dut.start.value = 0
    await start_clock_and_reset(dut)

    cycle_counts = set()

    async def check(mode, a, b):
        a_s, b_s = MODES[mode]
        got, cycles = await multiply(dut, a, b, a_s, b_s)
        exp = mul_model(a, b, a_s, b_s)
        assert got == exp, (
            f"{mode} a=0x{a:08x} b=0x{b:08x}: got 0x{got:016x}, expected 0x{exp:016x}")
        cycle_counts.add(cycles)
        sample(mode, a, b)

    # Phase 1: pure random (biased toward corners).
    n = max(N_RANDOM // 4, 400)
    for i in range(n):
        await check(list(MODES)[i % len(MODES)], rand32(0.35), rand32(0.35))

    # Phase 2: coverage closure. Random tests rarely hit every combination of
    # mode x (a class) x (b class); 4*6*6 = 144 bins. Look at which bins are
    # still empty and aim straight at them.
    cross = coverage_db[f"{name}.mode_x_a_x_b"]
    missing = [bin_ for bin_, hits in cross.detailed_coverage.items() if hits == 0]
    dut._log.info("coverage after random phase: %.1f%%, closing %d empty bins",
                  cross.cover_percentage, len(missing))
    for mode, a_cls, b_cls in missing:
        await check(mode, rand_in_class(a_cls), rand_in_class(b_cls))
    n += len(missing)

    assert len(cycle_counts) == 1, f"latency should be fixed, saw {cycle_counts}"
    latency = cycle_counts.pop()
    dut._log.info("%s: %d multiplies OK, latency %d cycles", name, n, latency)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / f"latency_{name}.json").write_text(json.dumps({"module": name, "cycles": latency}))
    check_coverage(dut, name)
