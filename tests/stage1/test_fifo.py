"""Randomized test for rtl/common/fifo.sv against a Python deque."""

import random
from collections import deque

import cocotb
from cocotb.triggers import FallingEdge, RisingEdge, Timer
from cocotb_coverage.coverage import CoverCross, CoverPoint

from common.tb import N_RANDOM, check_coverage, seed_note, start_clock_and_reset


@cocotb.test()
async def fifo_random(dut):
    depth = int(dut.DEPTH.value)
    width = int(dut.WIDTH.value)
    name = f"fifo_d{depth}"
    seed_note(dut)

    @CoverPoint(f"{name}.count", xf=lambda t: t["count"], bins=list(range(depth + 1)))
    @CoverPoint(f"{name}.push", xf=lambda t: t["push"], bins=[0, 1])
    @CoverPoint(f"{name}.pop", xf=lambda t: t["pop"], bins=[0, 1])
    @CoverPoint(f"{name}.state", xf=lambda t: t["state"], bins=["empty", "mid", "full"])
    # push+pop in every state, including push-when-full and pop-when-empty
    @CoverCross(f"{name}.ops_x_state", items=[f"{name}.push", f"{name}.pop", f"{name}.state"])
    def sample(t):
        pass

    dut.push.value = 0
    dut.pop.value = 0
    dut.wdata.value = 0
    await start_clock_and_reset(dut)
    model: deque[int] = deque()
    expect_over = expect_under = 0

    # Phases with different push/pop odds so we reach both full and empty.
    phases = [(0.8, 0.2), (0.2, 0.8), (0.5, 0.5), (1.0, 0.0), (0.0, 1.0), (0.9, 0.9)]
    for i in range(N_RANDOM):
        p_push, p_pop = phases[(i // 64) % len(phases)]
        await FallingEdge(dut.clk)
        # Outputs before this edge's update
        await Timer(1, unit="ns")
        count = len(model)
        assert int(dut.count.value) == count, f"count {int(dut.count.value)} != {count}"
        assert int(dut.empty.value) == (count == 0)
        assert int(dut.full.value) == (count == depth)
        if model:
            assert int(dut.rdata.value) == model[0], "rdata is not the oldest entry"
        assert int(dut.overflow.value) == expect_over, "overflow pulse wrong"
        assert int(dut.underflow.value) == expect_under, "underflow pulse wrong"

        push = int(random.random() < p_push)
        pop = int(random.random() < p_pop)
        data = random.getrandbits(width)
        dut.push.value, dut.pop.value, dut.wdata.value = push, pop, data
        state = "empty" if count == 0 else "full" if count == depth else "mid"
        sample(dict(count=count, push=push, pop=pop, state=state))

        await RisingEdge(dut.clk)
        expect_over = int(push and count == depth)
        expect_under = int(pop and count == 0)
        do_pop = pop and count > 0
        do_push = push and count < depth
        if do_pop:
            model.popleft()
        if do_push:
            model.append(data)

    check_coverage(dut, name)
