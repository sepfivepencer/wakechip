"""Small helpers shared by all WakeChip cocotb testbenches."""

from __future__ import annotations

import os
import random
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, RisingEdge
from cocotb_coverage.coverage import coverage_db

MASK32 = (1 << 32) - 1
MASK64 = (1 << 64) - 1

# Interesting 32-bit values. Bugs love edges: zero, one, all-ones (-1),
# the most negative number (0x8000_0000) and the most positive (0x7FFF_FFFF).
CORNERS32 = [0, 1, 2, MASK32, MASK32 - 1, 0x8000_0000, 0x7FFF_FFFF, 0x8000_0001]

# How many random transactions per test. Raise it with N_RANDOM=100000.
N_RANDOM = int(os.environ.get("N_RANDOM", "2000"))

RESULTS_DIR = Path(__file__).resolve().parents[2] / "build" / "results"


def rand32(corner_prob: float = 0.2) -> int:
    """Random 32-bit value, biased toward corner cases."""
    if random.random() < corner_prob:
        return random.choice(CORNERS32)
    return random.getrandbits(32)


def to_signed(x: int, bits: int) -> int:
    """Interpret the low `bits` bits of x as two's complement."""
    x &= (1 << bits) - 1
    return x - (1 << bits) if x >> (bits - 1) else x


def value_class(x: int) -> str:
    """Bucket a 32-bit value for coverage."""
    if x == 0:
        return "zero"
    if x == MASK32:
        return "minus_one"
    if x == 0x8000_0000:
        return "int_min"
    if x == 0x7FFF_FFFF:
        return "int_max"
    return "neg" if x >> 31 else "pos"


VALUE_CLASSES = ["zero", "minus_one", "int_min", "int_max", "neg", "pos"]


async def start_clock_and_reset(dut, period_ns: int = 10, cycles: int = 2) -> None:
    """Start dut.clk and pulse active-low dut.rst_n (if the DUT has one)."""
    Clock(dut.clk, period_ns, unit="ns").start()
    if hasattr(dut, "rst_n"):
        # Start deasserted, then assert: real resets arrive as a falling edge
        # on rst_n, and this exercises the asynchronous reset path.
        dut.rst_n.value = 1
        await ClockCycles(dut.clk, 1)
        dut.rst_n.value = 0
        await ClockCycles(dut.clk, cycles)
        dut.rst_n.value = 1
    await RisingEdge(dut.clk)


def check_coverage(dut, name: str, goal: float = 100.0) -> None:
    """Log a coverage report, save it as YAML, and fail below `goal` percent."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    coverage_db.report_coverage(dut._log.info, bins=False)
    coverage_db.export_to_yaml(filename=str(RESULTS_DIR / f"coverage_{name}.yml"))
    for key in coverage_db:
        if key.count(".") == 1 and key.startswith(f"{name}."):
            cov = coverage_db[key].cover_percentage
            dut._log.info("functional coverage %-28s %6.2f %%", key, cov)
            assert cov >= goal, f"coverage {key} = {cov:.2f}% < goal {goal}%"


def seed_note(dut) -> None:
    dut._log.info("random seed = %s (re-run with RANDOM_SEED=<seed>)", getattr(cocotb, "RANDOM_SEED", "?"))


def rand_in_class(cls: str) -> int:
    """Random 32-bit value from one coverage class (for coverage closure)."""
    fixed = {"zero": 0, "minus_one": MASK32, "int_min": 0x8000_0000, "int_max": 0x7FFF_FFFF}
    if cls in fixed:
        return fixed[cls]
    while True:
        x = random.getrandbits(31) | (0x8000_0000 if cls == "neg" else 0)
        if value_class(x) == cls:
            return x
