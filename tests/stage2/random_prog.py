#!/usr/bin/env python3
"""Random-program differential test for the cores.

Generates a random RV32IM program that is dense in register dependencies
(only x1..x12 are used, so almost every instruction reads something written
1-3 instructions earlier). That stresses forwarding, the load-use stall, the
WB->ID bypass, branch flushes and mul/div stalls. A small Python instruction
set simulator (ISS) runs the same program; the core must print exactly the
same final registers and memory.

    python3 tests/stage2/random_prog.py --seed 1 --n 400 --out build/rand/r1
"""

import argparse
import json
import random
from pathlib import Path

M32 = (1 << 32) - 1
REGS = list(range(1, 13))       # random ops use x1..x12
BASE = 13                        # x13 = data buffer base (never written)
BUF_WORDS = 64

R_OPS = ["add", "sub", "sll", "slt", "sltu", "xor", "srl", "sra", "or", "and"]
M_OPS = ["mul", "mulh", "mulhsu", "mulhu", "div", "divu", "rem", "remu"]
I_OPS = ["addi", "slti", "sltiu", "xori", "ori", "andi", "slli", "srli", "srai"]
LOADS = {"lb": 1, "lbu": 1, "lh": 2, "lhu": 2, "lw": 4}
STORES = {"sb": 1, "sh": 2, "sw": 4}
BRANCHES = ["beq", "bne", "blt", "bge", "bltu", "bgeu"]


def s32(x):
    x &= M32
    return x - (1 << 32) if x >> 31 else x


def alu(op, a, b):
    sh = b & 31
    if op in ("add", "addi"): return (a + b) & M32
    if op == "sub": return (a - b) & M32
    if op in ("sll", "slli"): return (a << sh) & M32
    if op in ("slt", "slti"): return int(s32(a) < s32(b))
    if op in ("sltu", "sltiu"): return int(a < b)
    if op in ("xor", "xori"): return a ^ b
    if op in ("srl", "srli"): return a >> sh
    if op in ("sra", "srai"): return (s32(a) >> sh) & M32
    if op in ("or", "ori"): return a | b
    if op in ("and", "andi"): return a & b
    if op == "mul": return (a * b) & M32
    if op == "mulh": return ((s32(a) * s32(b)) >> 32) & M32
    if op == "mulhsu": return ((s32(a) * b) >> 32) & M32
    if op == "mulhu": return ((a * b) >> 32) & M32
    if op in ("div", "divu", "rem", "remu"):
        if b == 0:
            return M32 if op.startswith("div") else a
        if op in ("div", "rem"):
            x, y = s32(a), s32(b)
            if x == -(1 << 31) and y == -1:
                return x & M32 if op == "div" else 0
            q = abs(x) // abs(y)
            q = -q if (x < 0) != (y < 0) else q
            return (q if op == "div" else x - q * y) & M32
        return (a // b) if op == "divu" else (a % b)
    raise ValueError(op)


def taken(op, a, b):
    return {"beq": a == b, "bne": a != b, "blt": s32(a) < s32(b), "bge": s32(a) >= s32(b),
            "bltu": a < b, "bgeu": a >= b}[op]


def generate(rng, n, use_m=True):
    prog = []
    for i in range(n):
        r = rng.random()
        rd, rs1, rs2 = rng.choice(REGS), rng.choice(REGS), rng.choice(REGS)
        if r < 0.30:
            prog.append(("r", rng.choice(R_OPS), rd, rs1, rs2))
        elif r < 0.40 and use_m:
            prog.append(("r", rng.choice(M_OPS), rd, rs1, rs2))
        elif r < 0.58:
            op = rng.choice(I_OPS)
            imm = rng.randrange(32) if op in ("slli", "srli", "srai") else rng.randrange(-2048, 2048)
            prog.append(("i", op, rd, rs1, imm))
        elif r < 0.63:
            prog.append(("lui", rd, rng.randrange(1 << 20)))
        elif r < 0.75:
            op = rng.choice(list(LOADS))
            off = rng.randrange(0, BUF_WORDS * 4, LOADS[op])
            prog.append(("ld", op, rd, off))
        elif r < 0.85:
            op = rng.choice(list(STORES))
            off = rng.randrange(0, BUF_WORDS * 4, STORES[op])
            prog.append(("st", op, rs2, off))
        elif r < 0.95 and i < n - 4:
            prog.append(("br", rng.choice(BRANCHES), rs1, rs2, rng.randint(1, 3)))
        elif i < n - 4:
            prog.append(("jal", rd, rng.randint(1, 3)))
        else:
            prog.append(("i", "addi", rd, rs1, 1))
    return prog


def init_state(rng):
    regs = [0] * 32
    for r in REGS:
        regs[r] = rng.choice([0, 1, M32, 0x8000_0000, 0x7FFF_FFFF, rng.getrandbits(32)])
    mem = [rng.getrandbits(32) for _ in range(BUF_WORDS)]
    return regs, mem


def iss(prog, regs, mem, code_base):
    """Run the random block. code_base = address of prog[0] (for JAL links)."""
    regs = regs[:]
    mem = mem[:]
    pc = 0

    def wr(rd, v):
        if rd:
            regs[rd] = v & M32

    def load(op, off):
        w = mem[off // 4]
        sh = (off % 4) * 8
        if op == "lw": return w
        if op in ("lh", "lhu"):
            v = (w >> sh) & 0xFFFF
            return v if op == "lhu" else (v - 0x10000 if v >> 15 else v) & M32
        v = (w >> sh) & 0xFF
        return v if op == "lbu" else (v - 0x100 if v >> 7 else v) & M32

    def store(op, off, v):
        size = STORES[op]
        mask = (1 << (8 * size)) - 1
        sh = (off % 4) * 8
        w = mem[off // 4]
        mem[off // 4] = (w & ~(mask << sh) & M32) | ((v & mask) << sh)

    while pc < len(prog):
        ins = prog[pc]
        k = ins[0]
        nxt = pc + 1
        if k == "r":
            wr(ins[2], alu(ins[1], regs[ins[3]], regs[ins[4]]))
        elif k == "i":
            wr(ins[2], alu(ins[1], regs[ins[3]], ins[4] & M32))
        elif k == "lui":
            wr(ins[1], ins[2] << 12)
        elif k == "ld":
            wr(ins[2], load(ins[1], ins[3]))
        elif k == "st":
            store(ins[1], ins[3], regs[ins[2]])
        elif k == "br":
            if taken(ins[1], regs[ins[2]], regs[ins[3]]):
                nxt = pc + 1 + ins[4]
        elif k == "jal":
            wr(ins[1], code_base + 4 * (pc + 1))
            nxt = pc + 1 + ins[2]
        pc = nxt
    return regs, mem


def to_asm(prog, regs, mem):
    out = [
        ".section .text.init", ".globl _start", "_start:",
        f"  la x{BASE}, buf",
    ]
    for r in REGS:
        out.append(f"  li x{r}, {regs[r]}")
    out.append("block:")
    for i, ins in enumerate(prog):
        k = ins[0]
        lbl = f"L{i}:"
        if k == "r":
            s = f"{ins[1]} x{ins[2]}, x{ins[3]}, x{ins[4]}"
        elif k == "i":
            s = f"{ins[1]} x{ins[2]}, x{ins[3]}, {ins[4]}"
        elif k == "lui":
            s = f"lui x{ins[1]}, {ins[2]}"
        elif k == "ld":
            s = f"{ins[1]} x{ins[2]}, {ins[3]}(x{BASE})"
        elif k == "st":
            s = f"{ins[1]} x{ins[2]}, {ins[3]}(x{BASE})"
        elif k == "br":
            s = f"{ins[1]} x{ins[2]}, x{ins[3]}, L{i + 1 + ins[4]}"
        else:
            s = f"jal x{ins[1]}, L{i + 1 + ins[2]}"
        out.append(f"{lbl} {s}")
    out.append(f"L{len(prog)}:")
    out.append("  j rand_dump_and_exit")
    out.append(".data\n.align 4\nbuf:")
    out += [f"  .word {w}" for w in mem]
    return "\n".join(out) + "\n"


def expected_output(regs, mem):
    lines = [f"{regs[r]:08x}" for r in REGS] + [f"{w:08x}" for w in mem]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--n", type=int, default=400)
    ap.add_argument("--no-m", action="store_true", help="RV32I only (single-cycle core)")
    ap.add_argument("--out", required=True, help="output path prefix")
    a = ap.parse_args()
    rng = random.Random(a.seed)
    prog = generate(rng, a.n, use_m=not a.no_m)
    regs, mem = init_state(rng)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".S").write_text(to_asm(prog, regs, mem))
    out.with_suffix(".json").write_text(json.dumps({"prog": prog, "regs": regs, "mem": mem}))


if __name__ == "__main__":
    main()
