"""Randomized test for rtl/common/alu.sv against a Python golden model."""

import random

import cocotb
from cocotb.triggers import Timer
from cocotb_coverage.coverage import CoverCross, CoverPoint

from common.tb import (
    MASK32, N_RANDOM, VALUE_CLASSES, check_coverage, rand32, seed_note,
    to_signed, value_class,
)

# Same encoding as wakechip_pkg::alu_op_e: {funct7[5], funct3}
OPS = {
    "ADD": 0b0000, "SLL": 0b0001, "SLT": 0b0010, "SLTU": 0b0011,
    "XOR": 0b0100, "SRL": 0b0101, "OR": 0b0110, "AND": 0b0111,
    "SUB": 0b1000, "SRA": 0b1101,
}


def alu_model(op: str, a: int, b: int) -> int:
    sh = b & 31
    if op == "ADD":
        return (a + b) & MASK32
    if op == "SUB":
        return (a - b) & MASK32
    if op == "SLL":
        return (a << sh) & MASK32
    if op == "SLT":
        return int(to_signed(a, 32) < to_signed(b, 32))
    if op == "SLTU":
        return int(a < b)
    if op == "XOR":
        return a ^ b
    if op == "SRL":
        return a >> sh
    if op == "SRA":
        return (to_signed(a, 32) >> sh) & MASK32
    if op == "OR":
        return a | b
    if op == "AND":
        return a & b
    raise ValueError(op)


def shamt_class(b: int) -> str:
    sh = b & 31
    return {0: "0", 1: "1", 31: "31"}.get(sh, "2..30")


# Functional coverage: which situations did the random test actually hit?
@CoverPoint("alu.op", xf=lambda op, a, b, y: op, bins=list(OPS))
@CoverPoint("alu.a", xf=lambda op, a, b, y: value_class(a), bins=VALUE_CLASSES)
@CoverPoint("alu.b", xf=lambda op, a, b, y: value_class(b), bins=VALUE_CLASSES)
@CoverCross("alu.op_x_a", items=["alu.op", "alu.a"])
@CoverCross("alu.op_x_b", items=["alu.op", "alu.b"])
@CoverPoint("alu.shamt", xf=lambda op, a, b, y: shamt_class(b) if op in ("SLL", "SRL", "SRA") else None,
            bins=["0", "1", "2..30", "31"])
@CoverPoint("alu.slt_result", xf=lambda op, a, b, y: (op, y) if op in ("SLT", "SLTU") else None,
            bins=[("SLT", 0), ("SLT", 1), ("SLTU", 0), ("SLTU", 1)])
@CoverPoint("alu.zero_flag", xf=lambda op, a, b, y: y == 0, bins=[True, False])
def sample(op, a, b, y):
    pass


async def apply(dut, op: str, a: int, b: int) -> None:
    dut.op.value = OPS[op]
    dut.a.value = a
    dut.b.value = b
    await Timer(1, unit="ns")
    y = int(dut.y.value)
    exp = alu_model(op, a, b)
    assert y == exp, f"{op} a=0x{a:08x} b=0x{b:08x}: got 0x{y:08x}, expected 0x{exp:08x}"
    assert int(dut.zero.value) == int(exp == 0), f"zero flag wrong for {op} result 0x{exp:08x}"
    sample(op, a, b, y)


@cocotb.test()
async def alu_directed(dut):
    """Every op on every pair of corner values."""
    from common.tb import CORNERS32
    for op in OPS:
        for a in CORNERS32:
            for b in CORNERS32:
                await apply(dut, op, a, b)


@cocotb.test()
async def alu_random(dut):
    """Random ops and operands, biased toward corners. Must reach 100% coverage."""
    seed_note(dut)
    for _ in range(N_RANDOM):
        op = random.choice(list(OPS))
        a, b = rand32(), rand32()
        # Make a == b sometimes so SUB/XOR produce zero.
        if random.random() < 0.05:
            b = a
        await apply(dut, op, a, b)
    check_coverage(dut, "alu")
