# Stage 1 concepts, in plain English

Read this before the code. Each section names the file that uses the idea.

## 1. Two's complement (`alu.sv`, both multipliers)

A 32-bit pattern can mean an unsigned number (0 to 2^32-1) or a signed one
(-2^31 to 2^31-1). In two's complement, the top bit is worth **-2^31** instead
of +2^31. That's the only difference.

- To negate x: flip every bit, then add 1 (`~x + 1`).
- So subtraction is just addition: `a - b = a + ~b + 1`. One adder does both.
- The same adder works for signed and unsigned numbers. Only the *meaning* of
  the flags changes:
  - **Carry out** matters for unsigned. For `a - b`, carry out = 1 means no borrow, so `a >= b`. That's `SLTU`.
  - **Overflow** matters for signed. It happens when two operands with different signs give a result whose sign is "wrong". For `a < b` signed, look at the sign of `a - b`, and flip it if there was an overflow. That's `SLT`.
- Edge case: -2^31 (`0x8000_0000`) has no positive partner in 32 bits.
  `~x + 1` gives `0x8000_0000` back. Our tests always include it.

## 2. Carry-lookahead adder (`cla_adder.sv`)

In a ripple-carry adder, bit 31 waits for the carry from bit 30, which waits for
bit 29, and so on. That's 32 gate delays in a row, the **critical path**.

Lookahead asks two questions at each bit, before any carry is known:
- **generate** `g = a & b`: this bit makes a carry no matter what.
- **propagate** `p = a ^ b`: this bit passes an incoming carry through.

Then `c[i+1] = g[i] | p[i] & c[i]`, and you can *expand* it, so every carry in
a 4-bit block is a flat AND-OR of g, p and the block's carry-in. Each block also
gives a group G and P, so blocks chain 4 bits at a time: 8 steps instead of 32.
More gates, shorter delay. That trade (area for speed) comes back in Stage 5.

## 3. Shift-and-add multiplication (`mul_shiftadd.sv`)

Same as long multiplication on paper, but in binary the "digit times number"
is either 0 or the number itself. Each clock: if the low multiplier bit is 1,
add the multiplicand; shift the multiplicand left and the multiplier right.
32 bits means 32 clocks. Signed numbers: multiply the absolute values, then
negate the answer if the signs differed.

## 4. Booth recoding (`mul_booth.sv`)

Radix-4 Booth reads the multiplier 2 bits at a time (plus one overlap bit)
and turns each pair into a digit in {-2, -1, 0, +1, +2}. Each digit is cheap:
nothing, add M, add 2M (a shift), or subtract. Half as many steps: 17 instead of 32.
Because digits can be negative, signed numbers just work, with no absolute-value step.
Real chips use this idea to halve the number of partial products in a fast
multiplier, and the int8 MAC units in Stage 3 are the same kind of hardware.

## 5. Register file (`regfile.sv`)

An array of flip-flops with *ports*: two read ports (an instruction reads rs1
and rs2) and one write port (it writes rd). Reads are combinational (the
address goes in and data comes out in the same cycle); writes happen on the clock edge.
RISC-V rule: `x0` is always zero. If you read and write the same register in
one cycle you get the **old** value. Stage 2's pipeline has to deal with that
(forwarding).

## 6. FIFO (`fifo.sv`)

A circular buffer: a write pointer and a read pointer chasing each other.
The puzzle: when the pointers are equal, is the FIFO empty or full? Fix: give
each pointer **one extra bit**. Same address and same extra bit means empty.
Same address but a different extra bit means the writer has gone round one more time, so it's full.
FIFOs sit between blocks that run at different rates. In Stage 3 they sit between
DMA and the systolic array.

## 7. Finite state machines (`seq_detect_*.sv`, `wake_debounce.sv`, both multipliers)

An FSM is a state register, plus next-state logic, plus output logic.
- **Moore**: outputs depend only on the state. Clean (glitch-free, registered
  timing) but one cycle later, and often needs an extra state.
- **Mealy**: outputs depend on the state *and* the current input. Reacts in the
  same cycle and needs fewer states, but the input can glitch straight through
  to the output.

Our 1011 detector exists in both styles so you can compare them: 5 states vs 4,
and the hit is one cycle apart (the test checks exactly this).
`wake_debounce` is a real Moore FSM for the end of the chip: it needs 3
"yes" frames in a row before it raises **wake**, then ignores 8 frames.

## 8. Randomized testing and coverage (`tests/`)

- A **golden model** (a few lines of Python) says what the right answer is.
- **Constrained-random** stimulus: random inputs, but pushed toward corners
  (0, -1, INT_MIN, INT_MAX), because that's where bugs live.
- **Functional coverage** (cocotb-coverage) answers "did we actually *try* every
  interesting situation?". Bins like "MULHSU with a = INT_MIN and b = -1".
  When random tests leave bins empty, we aim at them directly
  (**coverage closure**, see `test_mul.py`).
- **Code coverage** (Verilator `--coverage`) answers "did every line run, did
  every bit toggle?". It caught a real waste: a counter in `wake_debounce`
  had one bit that could never change.
- A test is only useful if it can fail. We broke one Booth table entry on purpose
  and the test caught it on the first bad multiply.
