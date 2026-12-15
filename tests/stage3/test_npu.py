"""Randomized bit-exact test of the NPU against NumPy.

A Python memory model answers the DMA port; the CPU side is replaced by
MMIO writes from the test. Every result must match NumPy exactly.
"""

import json
import random

import cocotb
import numpy as np
from cocotb.triggers import FallingEdge, RisingEdge
from cocotb_coverage.coverage import CoverCross, CoverPoint

from common.tb import N_RANDOM, RESULTS_DIR, check_coverage, seed_note, start_clock_and_reset

CTRL, STATUS, A_ADDR, A_STRIDE, W_ADDR, W_STRIDE, C_ADDR, C_STRIDE = range(0, 0x20, 4)
M_REG, K_REG, BIAS_ADDR, QMULT, QSHIFT, CYCLES = 0x20, 0x24, 0x28, 0x2C, 0x30, 0x34


def wrap32(x):
    return ((np.asarray(x, dtype=np.int64) + (1 << 31)) % (1 << 32)) - (1 << 31)


def npu_model(A, W, bias, use_bias, relu, int8, mult, shift):
    """Golden model: exactly the arithmetic of npu.sv / npu_requant.sv."""
    acc = wrap32(A.astype(np.int64) @ W.astype(np.int64))
    v = wrap32(acc + (bias.astype(np.int64) if use_bias else 0))
    if not int8:
        return np.where(relu & (v < 0), 0, v).astype(np.int64)
    p = v.astype(object) * int(mult)  # python ints: no overflow
    if shift:
        p = (p + (1 << (shift - 1))) >> shift
    p = np.array(p, dtype=object)
    if relu:
        p = np.where(p < 0, 0, p)
    return np.clip(p.astype(np.int64), -128, 127)


class Memory:
    """Byte-addressed sparse memory serving the NPU's DMA port."""

    def __init__(self, dut):
        self.dut = dut
        self.mem = {}
        self.reads = self.writes = 0

    def write_bytes(self, addr, data: bytes):
        for i, b in enumerate(data):
            self.mem[addr + i] = b

    def read_bytes(self, addr, n):
        return bytes(self.mem.get(addr + i, 0) for i in range(n))

    def word(self, addr):
        return int.from_bytes(self.read_bytes(addr, 4), "little")

    async def run(self):
        pending = None
        dut = self.dut
        while True:
            await FallingEdge(dut.clk)
            if pending is not None:
                dut.dma_rdata.value = self.word(pending)
                pending = None
            if int(dut.dma_req.value):
                addr = int(dut.dma_addr.value)
                assert addr % 4 == 0, f"unaligned DMA address {addr:#x}"
                if int(dut.dma_we.value):
                    self.write_bytes(addr, int(dut.dma_wdata.value).to_bytes(4, "little"))
                    self.writes += 1
                else:
                    pending = addr
                    self.reads += 1


async def mmio_write(dut, addr, value):
    await FallingEdge(dut.clk)
    dut.mmio_addr.value = addr
    dut.mmio_wdata.value = value & 0xFFFF_FFFF
    dut.mmio_we.value = 1
    await FallingEdge(dut.clk)
    dut.mmio_we.value = 0


async def mmio_read(dut, addr):
    await FallingEdge(dut.clk)
    dut.mmio_addr.value = addr
    await RisingEdge(dut.clk)
    return int(dut.mmio_rdata.value)


@CoverPoint("npu.m", xf=lambda t: t["M"], bins=["1", "2-8", "9-32", "33-64"],
            rel=lambda v, b: {"1": v == 1, "2-8": 2 <= v <= 8, "9-32": 9 <= v <= 32, "33-64": v >= 33}[b])
@CoverPoint("npu.k", xf=lambda t: t["K"], bins=["8", "16-64", "72-256", ">256"],
            rel=lambda v, b: {"8": v == 8, "16-64": 16 <= v <= 64, "72-256": 72 <= v <= 256, ">256": v > 256}[b])
@CoverPoint("npu.mode", xf=lambda t: ("int8" if t["int8"] else "int32", t["relu"], t["bias"]),
            bins=[(m, r, b) for m in ("int8", "int32") for r in (0, 1) for b in (0, 1)])
@CoverPoint("npu.reuse_a", xf=lambda t: t["load_a"], bins=[0, 1])
@CoverPoint("npu.saturate_hi", xf=lambda t: t["sat_hi"], bins=[True])
@CoverPoint("npu.saturate_lo", xf=lambda t: t["sat_lo"], bins=[True])
@CoverCross("npu.m_x_k", items=["npu.m", "npu.k"])
def sample(t):
    pass


async def run_op(dut, mem, rng, A, W, load_a, a_base, a_stride):
    M, K = A.shape
    int8 = rng.random() < float(__import__("os").environ.get("NPU_INT8_P", "0.6"))
    relu = int(rng.random() < 0.5)
    use_bias = int(rng.random() < 0.6)
    bias = np.array([rng.randint(-50000, 50000) for _ in range(8)], dtype=np.int64)
    mult = rng.choice([1, rng.randint(1, 1 << 15), rng.randint(1, 1 << 30)])
    shift = rng.choice([0, rng.randint(1, 20), rng.randint(20, 40)])

    w_base, w_stride = 0x40000, 8 * rng.randint(1, 4)
    c_base, c_stride = 0x80000, (8 if int8 else 32) * rng.randint(1, 2)
    b_base = 0x90000
    for k in range(K):
        mem.write_bytes(w_base + k * w_stride, W[k].astype(np.int8).tobytes())
    mem.write_bytes(b_base, bias.astype("<i4").tobytes())

    for reg, val in [(A_ADDR, a_base), (A_STRIDE, a_stride), (W_ADDR, w_base), (W_STRIDE, w_stride),
                     (C_ADDR, c_base), (C_STRIDE, c_stride), (M_REG, M), (K_REG, K),
                     (BIAS_ADDR, b_base), (QMULT, mult), (QSHIFT, shift)]:
        await mmio_write(dut, reg, val)
    ctrl = 1 | (load_a << 1) | (int8 << 2) | (relu << 3) | (use_bias << 4)
    await mmio_write(dut, CTRL, ctrl)
    while (await mmio_read(dut, STATUS)) & 1:
        pass
    status = await mmio_read(dut, STATUS)
    assert status == 2, f"STATUS={status:#x}, expected DONE"
    cycles = await mmio_read(dut, CYCLES)

    exp = npu_model(A, W, bias, use_bias, relu, int8, mult, shift)
    if int8:
        got = np.array([list(np.frombuffer(mem.read_bytes(c_base + m * c_stride, 8), dtype=np.int8))
                        for m in range(M)], dtype=np.int64)
    else:
        got = np.array([list(np.frombuffer(mem.read_bytes(c_base + m * c_stride, 32), dtype="<i4"))
                        for m in range(M)], dtype=np.int64)
    if not np.array_equal(got, exp):
        bad = np.argwhere(got != exp)[:5]
        raise AssertionError(
            f"mismatch M={M} K={K} int8={int8} relu={relu} bias={use_bias} mult={mult} shift={shift}: "
            + ", ".join(f"C[{m}][{n}] got {got[m, n]} exp {exp[m, n]}" for m, n in bad))
    sample(dict(M=M, K=K, int8=int8, relu=relu, bias=use_bias, load_a=load_a,
                sat_hi=bool(int8 and (exp == 127).any()), sat_lo=bool(int8 and (exp == -128).any())))
    return cycles


@cocotb.test()
async def npu_random(dut):
    seed_note(dut)
    rng = random.Random(cocotb.RANDOM_SEED if hasattr(cocotb, "RANDOM_SEED") else 1)
    dut.mmio_we.value = 0
    dut.mmio_addr.value = 0
    dut.mmio_wdata.value = 0
    dut.dma_rdata.value = 0
    await start_clock_and_reset(dut)
    mem = Memory(dut)
    cocotb.start_soon(mem.run())

    perf = []
    n_ops = max(N_RANDOM // 40, 40)
    # Directed shapes first: one per M x K coverage bin, plus the extremes.
    shapes = [(m, k) for m in (1, 5, 20, 50) for k in (8, 40, 128, 264)]
    shapes += [(64, 8), (1, 512), (64, 512)]
    for i in range(n_ops):
        if i < len(shapes):
            M, K = shapes[i]
        else:
            M = rng.choice([1, rng.randint(2, 8), rng.randint(9, 32), rng.randint(33, 64)])
            K = 8 * rng.choice([1, rng.randint(2, 8), rng.randint(9, 32), rng.randint(33, 64)])
            K = min(K, 8 * (4096 // M))
        lo = rng.choice([-128, -8, -1])
        A = np.array([[rng.randint(lo, 127) for _ in range(K)] for _ in range(M)], dtype=np.int64)
        a_base, a_stride = 0x1000, K + 4 * rng.randint(0, 3)
        for m in range(M):
            mem.write_bytes(a_base + m * a_stride, A[m].astype(np.int8).tobytes())
        # first column tile loads A, second reuses the scratchpad copy
        for tile in range(2):
            W = np.array([[rng.randint(-128, 127) for _ in range(8)] for _ in range(K)], dtype=np.int64)
            cyc = await run_op(dut, mem, rng, A, W, load_a=int(tile == 0), a_base=a_base, a_stride=a_stride)
            perf.append(dict(M=M, K=K, load_a=int(tile == 0), cycles=cyc))
    dut._log.info("%d NPU operations bit-exact vs NumPy (%d DMA reads, %d writes)",
                  len(perf), mem.reads, mem.writes)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / "npu_perf.json").write_text(json.dumps(perf))
    check_coverage(dut, "npu")
