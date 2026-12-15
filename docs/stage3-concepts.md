# Stage 3 concepts, in plain English

## 1. Matrix multiply is the whole job

A neural-net layer is `y = W x + b`. A convolution can be rewritten as a
matrix multiply too (im2col: unroll every input window into a row). So a
chip that does int8 matrix multiplies fast runs almost the whole model fast.
That's Linear Algebra turned into hardware: each output is a dot product of a
row of A and a column of W.

## 2. Why the CPU is slow at it

For every multiply-accumulate (MAC) the CPU runs about 4-6 instructions: two loads,
a multiply, an add, plus loop overhead. Most of the energy goes into fetching
instructions and moving data through registers, not into the multiply.
The accelerator does 64 MACs per cycle with no instructions at all.

## 3. Systolic array (`npu_array.sv`, `npu_pe.sv`)

"Systolic" means it pumps, like a heart: data moves one step per clock between
neighbors, and nobody needs a long wire or a shared bus.
- **Weight-stationary** (as in the TPU): each of the 8x8 PEs holds one
  weight W[k][n] for a whole tile.
- Activations flow **right**: row k of the array gets element k of the input.
- Partial sums flow **down**: each PE adds `a * w` to the sum from above.
- The bottom of column n gives the dot product `sum_k A[m][k] * W[k][n]`.

**Skew**: the partial sum for row m reaches array row r one cycle later than it
reached row r-1, so element k of each input vector must arrive k cycles later.
A small triangle of delay registers does that (`skew` in `npu.sv`). The outputs
come out skewed too: column n is n cycles late, so the controller uses a
different row index for each column when it accumulates.

## 4. Tiling

The array is 8x8, but layers are bigger. We cut K into slices of 8: load
an 8x8 weight tile, stream all M input rows through, add into 32-bit
accumulators, then go to the next slice. We cut N into 8-column tiles: the CPU
starts one operation per tile, and the A matrix stays in the scratchpad
(`LOAD_A = 0`), so it's only copied once.

## 5. Fixed-point quantization and saturation (`npu_requant.sv`)

int8 x int8 products are summed in int32 (no overflow for K up to ~130k).
To feed the next layer we need int8 again:
`y = clamp(round(acc * mult / 2^shift), -128, 127)`.
- `mult / 2^shift` is the float scale written as an integer fraction (fixed point).
- **round**: add half before shifting, or every result is biased down.
- **saturate**: values past 127 become 127, not -129 wrapping to +127.
  Wrapping would turn a big positive value into a big negative one, which wrecks accuracy.
- **ReLU** is just "if negative, 0", which is free in hardware.

## 6. DMA and memory-mapped control

The CPU writes addresses and sizes into registers at `0x2000_0000` (MMIO),
writes START, and polls STATUS. The DMA engine then moves data on its own,
one 32-bit word per cycle. In many layers moving data takes longer than
the math, which is the "memory wall". Reusing A across column tiles is the first fix.

## 7. Bit-exact verification

The NumPy model uses the same integer math. Any difference, even one LSB of
rounding, fails the test. The test covers every M x K size bin, both output
modes, ReLU, bias, saturation at +127 and at -128, and reuse of A.
