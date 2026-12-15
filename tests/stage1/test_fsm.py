"""Randomized tests for the FSMs: 1011 detectors and wake debouncer."""

import random

import cocotb
from cocotb.triggers import FallingEdge, RisingEdge, Timer
from cocotb_coverage.coverage import CoverCross, CoverPoint

from common.tb import N_RANDOM, check_coverage, seed_note, start_clock_and_reset

PATTERN = [1, 0, 1, 1]


def biased_bits(n):
    """Random bits, with the pattern (and near-misses) planted often."""
    out = []
    while len(out) < n:
        r = random.random()
        if r < 0.25:
            out += PATTERN
        elif r < 0.35:
            out += [1, 0, 1, 1, 0, 1, 1]  # overlapping hits
        elif r < 0.45:
            out += [1, 0, 1, 0]  # near miss
        else:
            out.append(random.getrandbits(1))
    return out[:n]


async def run_detector(dut, moore: bool):
    name = dut._name
    states = ["S0", "S1", "S10", "S101"] + (["S1011"] if moore else [])

    @CoverPoint(f"{name}.state", xf=lambda s, d: s, bins=list(range(len(states))),
                bins_labels=states)
    @CoverPoint(f"{name}.din", xf=lambda s, d: d, bins=[0, 1])
    @CoverCross(f"{name}.transitions", items=[f"{name}.state", f"{name}.din"])
    def sample(s, d):
        pass

    seed_note(dut)
    dut.din.value = 0
    await start_clock_and_reset(dut)
    history = [0, 0, 0, 0]  # bits already clocked in, newest last
    hits = 0
    for bit in biased_bits(N_RANDOM):
        await FallingEdge(dut.clk)
        dut.din.value = bit
        await Timer(1, unit="ns")
        if moore:
            # Output from state only: were the LAST FOUR clocked bits 1011?
            exp = int(history[-4:] == PATTERN)
        else:
            # Output also uses the current input bit.
            exp = int(history[-3:] + [bit] == PATTERN)
        assert int(dut.hit.value) == exp, f"hit={int(dut.hit.value)} expected {exp}, history {history[-4:]} din {bit}"
        hits += exp
        sample(int(dut.state.value), bit)
        await RisingEdge(dut.clk)
        history.append(bit)
    dut._log.info("%s: %d hits", name, hits)
    check_coverage(dut, name)


@cocotb.test()
async def detector_random(dut):
    await run_detector(dut, moore=dut._name.endswith("moore"))


class DebounceModel:
    """Cycle-accurate Python model of wake_debounce.sv."""

    def __init__(self, hits, holdoff):
        self.hits, self.holdoff = hits, holdoff
        self.state, self.cnt = "IDLE", 0

    def wake(self):
        return int(self.state == "FIRE")

    def clock(self, valid, hit):
        if self.state == "IDLE":
            if valid:
                if not hit:
                    self.cnt = 0
                elif self.cnt == self.hits - 1:
                    self.cnt, self.state = 0, "FIRE"
                else:
                    self.cnt += 1
        elif self.state == "FIRE":
            self.state = "HOLD"
        elif self.state == "HOLD" and valid:
            if self.cnt == self.holdoff - 1:
                self.cnt, self.state = 0, "IDLE"
            else:
                self.cnt += 1


@cocotb.test()
async def debounce_random(dut):
    hits_needed, holdoff = int(dut.HITS.value), int(dut.HOLDOFF.value)
    name = "wake_debounce"

    @CoverPoint(f"{name}.state", xf=lambda m, v, h: m.state, bins=["IDLE", "FIRE", "HOLD"])
    @CoverPoint(f"{name}.run", xf=lambda m, v, h: m.cnt if m.state == "IDLE" else None,
                bins=list(range(hits_needed)))
    @CoverPoint(f"{name}.frame", xf=lambda m, v, h: (v, h), bins=[(0, 0), (0, 1), (1, 0), (1, 1)])
    # A negative frame that breaks a run part-way must be seen.
    @CoverPoint(f"{name}.run_broken", xf=lambda m, v, h: m.state == "IDLE" and m.cnt > 0 and v and not h,
                bins=[True])
    @CoverCross(f"{name}.state_x_frame", items=[f"{name}.state", f"{name}.frame"])
    def sample(m, v, h):
        pass

    seed_note(dut)
    dut.frame_valid.value = 0
    dut.frame_hit.value = 0
    await start_clock_and_reset(dut)
    m = DebounceModel(hits_needed, holdoff)
    wakes = 0
    for i in range(N_RANDOM):
        # Alternate "speech" bursts (mostly hits) and "silence" (mostly misses).
        p_hit = 0.85 if (i // 40) % 2 else 0.2
        v = int(random.random() < 0.7)
        h = int(random.random() < p_hit)
        await FallingEdge(dut.clk)
        assert int(dut.wake.value) == m.wake(), f"cycle {i}: wake mismatch in model state {m.state}"
        wakes += m.wake()
        dut.frame_valid.value, dut.frame_hit.value = v, h
        sample(m, v, h)
        await RisingEdge(dut.clk)
        m.clock(v, h)
    dut._log.info("%d wake pulses", wakes)
    assert wakes > 0
    check_coverage(dut, name)
