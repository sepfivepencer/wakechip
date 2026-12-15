# Stage 2 concepts, in plain English

## 1. What a CPU does every instruction

Fetch the instruction at PC, decode it (which registers? which operation?),
execute it (ALU, or work out an address), access memory (loads/stores),
write the result back to a register, and pick the next PC. RISC-V makes the
decode step easy: fixed 32-bit instructions, register numbers always in the
same bit positions, and only 6 immediate formats (`decoder.sv`).

## 2. Single-cycle core (`core_single.sv`)

All five steps happen in one clock cycle. CPI (cycles per instruction) is
exactly 1, but the clock must be slow enough for the *slowest* instruction:
a load goes through fetch, decode, register read, ALU, data memory and write-back
one after another. Time per program = instructions x CPI x clock period, so
a long clock period hurts even when CPI = 1.

## 3. Pipelining (`core_pipe.sv`)

Like a laundry line: washer, dryer, folding. Each load moves one step per cycle,
so 5 loads are in progress at once. We cut the datapath into 5 stages
(IF, ID, EX, MEM, WB) with registers between them. Each cycle now only covers
one stage, so the clock can be ~3-5x faster. CPI goes up a bit, because of hazards.

## 4. Data hazards and forwarding

`add x1, x2, x3` then `sub x4, x1, x5`: sub needs x1 one cycle after add
computed it, but add won't write x1 to the register file until WB, 3 cycles later.
- **Forwarding**: the value already exists in the EX/MEM or MEM/WB pipeline
  register, so we route it straight into the ALU input. No waiting.
- **Load-use hazard**: `lw x1, 0(x2)` then `add x3, x1, x1`. The loaded data
  only exists at the end of MEM, but add needs it at the start of EX in the same
  cycle. Impossible, so we **stall** one cycle (hold IF/ID, put a bubble into EX)
  and forward after that. Compilers try to put an unrelated instruction there.
- **Register file read during write**: our register file returns the old value,
  so ID also bypasses the value being written back in WB.

## 5. Control hazards

When a branch is in EX, the next two instructions have already been fetched,
on the guess "not taken". If the branch *is* taken, those two are wrong:
we **flush** them (turn them into bubbles) and fetch from the target. That costs
2 cycles per taken branch or jump. It's the biggest cost for `fib` (15k taken
branches/jumps, so 30k lost cycles). Branch prediction (a later improvement)
guesses better.

## 6. Structural hazards: multi-cycle units

MUL/DIV take many cycles and there is only one unit, so EX stalls everything
behind it. The table in `stage2-cycles.md` shows how much this matters: on
int8 matmul the Booth (18-cycle) multiplier makes the pipelined core 2.3x slower
than the fast multiplier (2 cycles since Stage 5). And even with a fast multiplier, the CPU needs
~4 instructions (two loads, a multiply, an add) per multiply-accumulate.
That's what the Stage 3 accelerator fixes.

## 7. Division

Restoring division is long division in binary, one quotient bit per cycle
(`div_unit.sv`). RISC-V never traps on divide: x/0 gives -1, INT_MIN/-1 gives
INT_MIN.

## 8. Verifying a CPU

- **riscv-tests**: the official per-instruction tests, run unchanged with our
  own tiny environment header. All 41 RV32UI tests pass on both cores (fence_i
  and ma_data don't apply: no caches, no traps), and all 8 RV32UM tests pass on
  the pipeline.
- **Random differential testing**: random programs packed with register
  dependencies, compared against a 150-line Python instruction-set simulator.
  This catches hazard bugs that hand-written tests miss. Turning off one
  forwarding path makes 73 tests fail.
- **Real C programs** cross-compiled with GCC (`hello`, `fib`, `qsort`, `matmul`).
