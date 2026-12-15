"""Randomized test for rtl/common/regfile.sv."""

import random

import cocotb
from cocotb.triggers import FallingEdge, RisingEdge, Timer
from cocotb_coverage.coverage import CoverCross, CoverPoint, coverage_db

from common.tb import N_RANDOM, check_coverage, rand32, seed_note, start_clock_and_reset

REGS = list(range(32))


@CoverPoint("regfile.waddr", xf=lambda t: t["waddr"] if t["we"] else None, bins=REGS)
@CoverPoint("regfile.raddr1", xf=lambda t: t["raddr1"], bins=REGS)
@CoverPoint("regfile.raddr2", xf=lambda t: t["raddr2"], bins=REGS)
@CoverPoint("regfile.we", xf=lambda t: t["we"], bins=[0, 1])
@CoverPoint("regfile.write_x0", xf=lambda t: t["we"] and t["waddr"] == 0, bins=[True])
# Reading the register that is being written in the same cycle must
# return the OLD value: an important corner for the pipeline later.
@CoverPoint("regfile.read_during_write", xf=lambda t: t["we"] and t["waddr"] != 0
            and t["waddr"] in (t["raddr1"], t["raddr2"]), bins=[True])
@CoverCross("regfile.we_x_waddr", items=["regfile.we", "regfile.waddr"],
            ign_bins=[(0, None)])
def sample(t):
    pass


@cocotb.test()
async def regfile_random(dut):
    seed_note(dut)
    await start_clock_and_reset(dut)
    model = [0] * 32

    async def cycle(we, waddr, wdata, r1, r2):
        await FallingEdge(dut.clk)  # change inputs away from the active edge
        dut.we.value, dut.waddr.value, dut.wdata.value = we, waddr, wdata
        dut.raddr1.value, dut.raddr2.value = r1, r2
        await Timer(1, unit="ns")
        got1, got2 = int(dut.rdata1.value), int(dut.rdata2.value)
        assert got1 == model[r1], f"x{r1}: got 0x{got1:08x}, expected 0x{model[r1]:08x}"
        assert got2 == model[r2], f"x{r2}: got 0x{got2:08x}, expected 0x{model[r2]:08x}"
        sample(dict(we=we, waddr=waddr, raddr1=r1, raddr2=r2))
        await RisingEdge(dut.clk)
        if we and waddr != 0:
            model[waddr] = wdata

    # Fill every register first so nothing is left uninitialised.
    for r in range(1, 32):
        await cycle(1, r, rand32(), 0, 0)

    for _ in range(N_RANDOM):
        we = int(random.random() < 0.6)
        waddr = random.choice(REGS)
        r1, r2 = random.choice(REGS), random.choice(REGS)
        if random.random() < 0.1:
            r1 = waddr  # provoke read-during-write
        await cycle(we, waddr, rand32(), r1, r2)

    await cycle(0, 0, 0, 0, 0)
    check_coverage(dut, "regfile")
