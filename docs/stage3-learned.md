# Stage 3: what you learned

**Linear algebra in hardware**
- Matrix multiply as dot products; tiling along K (accumulate) and N (column tiles).
- Weight-stationary systolic dataflow: weights fixed, activations go right, sums go down.
- Input skewing and output de-skewing, and why they're needed.
- Array utilization: with M = 1 (one input vector) most of the cycle time is weight loading and pipeline fill. Batching rows (large M) is what makes systolic arrays efficient.

**Digital logic**
- int8 signed multipliers, accumulator width (int8*int8 = 16 bits, sums of 8 need 19 bits, 32 is safe).
- Fixed-point requantization with rounding and saturation.
- A DMA engine with a 1-cycle-latency memory port and a pipelined request/return path.
- MMIO register design: config registers, START, a sticky DONE, a busy-cycle counter.

**Verification**
- Bit-exact comparison against NumPy, including a reactive memory model in cocotb.
- A bug the test caught: the int8 packer used the wrong 24 bits, which shifted every output by one byte. int32 mode passed, so separate modes pointed straight at the packer.
- Directed shapes, one per coverage bin, guarantee the cross coverage.
