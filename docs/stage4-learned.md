# Stage 4: what you learned

**AI / linear algebra**
- MFCC features: framing, window, FFT power spectrum, mel filterbank, log, DCT.
- Training a small conv net from scratch in NumPy (forward, backprop through im2col/col2im, Adam, time-shift augmentation).
- Post-training int8 quantization: per-tensor scales, calibration, bias pre-scaling, fixed-point requantization. No accuracy lost (97.7% float vs int8).
- Conv1d as im2col + matmul, and how memory layout can make im2col free.

**Systems**
- Building an SoC: address decoding, MMIO peripherals, a DMA master sharing RAM with the CPU.
- Writing a bare-metal driver for your own accelerator.
- End-to-end bit-exactness across Python, CPU C code and hardware as the main correctness check.
- Measuring per-layer cycles with `rdcycle`: 919k cycles CPU-only vs 9.1k with the NPU (101x). Amdahl's law shows up in the average pool.
- Streaming decisions + a debounce FSM turn per-window scores into clean wake events (2 "marvin"s -> exactly 2 wakes).
