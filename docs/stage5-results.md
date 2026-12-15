# Stage 5 results: synthesis and place-and-route

> **All area, timing and power numbers here are tool estimates** from Yosys and OpenLane (OpenROAD + OpenSTA) with the SkyWater sky130_fd_sc_hd standard cells, signoff STA with extracted parasitics (nominal RC). They are not silicon measurements.

## Logic size (Yosys, generic gates)

| block | cells | flip-flops |
|---|---:|---:|
| core_single | 6,259 | 1,152 |
| core_pipe (fast mul) | 16,044 | 1,979 |
| core_pipe (Booth mul) | 10,204 | 2,082 |
| npu_array 8x8 | 50,523 | 2,721 |
| npu (M<=16, 1 KiB spad) | 118,259 | 16,167 |

Generic gates have no real size. Use this table to compare blocks, not as area.

## Place and route: pipelined core (`asic/core_pipe`)

Clock constraint 20 ns (50 MHz). fmax = 1 / (20 ns - worst setup slack).

| | baseline (1-cycle mul) | fixed (2-cycle mul) |
|---|---:|---:|
| fmax, slowest corner | 40.5 MHz | **47.1 MHz** |
| fmax, typical corner | 76.7 MHz | **90.9 MHz** |
| fmax, fastest corner | 119.9 MHz | **142.7 MHz** |
| worst slack, slowest | -4.67 ns | -1.25 ns |
| worst slack, typical | 6.96 ns | 9.0 ns |
| worst slack, fastest | 11.66 ns | 12.99 ns |
| critical path (typical) | `rd_m[0]` -> `u_md.prod[63]` | `u_md.g_fast.sa_q[18]` -> `u_md.prod[63]` |
| std cells after synthesis | 16,657 | 16,979 |
| core area | 0.448 mm^2 | 0.460 mm^2 |
| die area | 0.471 mm^2 | 0.484 mm^2 |
| power @ 50 MHz, typical (default activity) | 43.0 mW | 14.2 mW |
| power @ 50 MHz, slowest (default activity) | 33.9 mW | 11.3 mW |
| DRC / LVS errors | 0 / 0 | 0 / 0 |

## Place and route: 8x8 systolic array (`asic/npu_array`)

| | npu_array 8x8 |
|---|---:|
| fmax, slowest corner | 58.3 MHz |
| fmax, typical corner | 93.8 MHz |
| fmax, fastest corner | 119.8 MHz |
| std cells | 53,803 |
| core area | 1.232 mm^2 |
| power @ 50 MHz, typical (default activity) | 92.6 mW |
| DRC / LVS errors | 0 / 0 |

The 64 int8 MAC cells take 2.7x the area of the whole CPU core. This is the price of the 101x cycle saving in Stage 4. The full NPU (scratchpad, DMA, accumulators, requant) is bigger still; its scratchpad would be an SRAM macro in a real chip, so only the array is placed and routed here.

## Did the fix pay off? Time = cycles / fmax

Cycles measured in Verilator; time uses the **slowest-corner** fmax (the one a real product must meet).

| program | cycles, 1-cycle mul | cycles, 2-cycle mul | time before | time after | speedup |
|---|---:|---:|---:|---:|---:|
| matmul | 108,407 | 117,709 | 2.68 ms | 2.50 ms | 1.07x |
| qsort | 168,101 | 169,125 | 4.15 ms | 3.59 ms | 1.16x |
| kws (CPU only, 21 windows) | 17,739,646 | 19,321,534 | 438.02 ms | 410.22 ms | 1.07x |
| kws (with NPU, 21 windows) | 217,866 | 219,210 | 5.38 ms | 4.65 ms | 1.16x |

### Reading the numbers

- The fix moved the worst path. Before: EX/MEM register -> forwarding compare and mux -> multiplier. After: operand register -> multiplier only. That is the whole gain: +19% fmax at the typical corner, +16% at the slowest, for 322 more cells (66 operand flip-flops plus buffers).
- The slowest corner still misses 50 MHz. The next fix would split the 33x33 multiply itself into two pipeline stages (or use Booth radix-4 partial products with a Wallace tree).
- Each MUL now takes one more cycle, so programs with many multiplies gain less (matmul) than programs with few (qsort, and the NPU build where the NPU does the multiplies).
- Power dropped mostly in combinational logic. Before the fix the big multiplier's inputs came straight from the forwarding muxes, so it recomputed on every instruction, multiply or not. Now its inputs are registers loaded only on a MUL (this is called *operand isolation*). Power at a fixed 50 MHz uses OpenSTA's default switching activity, so treat it as a comparison between the two versions, not as a battery-life prediction.
