# Stage 4 cycle counts: one wake-word inference

Cycles per inference (average over the 21 windows of `model/inputs/stream.hex`), measured with `rdcycle` on the pipelined RV32IM core (1-cycle multiplier) in Verilator.

| layer | MACs | CPU-only cycles | with NPU cycles | speedup | NPU build runs it on |
|---|---:|---:|---:|---:|---|
| conv1 | 23,040 | 286,847 | 1,992 | 144.0x | NPU |
| conv2 | 33,792 | 379,291 | 2,825 | 134.3x | NPU |
| conv3 | 15,360 | 172,528 | 2,200 | 78.4x | NPU |
| gap | 0 | 1,858 | 1,868 | 1.0x | CPU (both) |
| fc | 64 | 2,895 | 189 | 15.3x | NPU |
| **total** | 72,256 | **843,419** | **9,074** | **93x** | |

CPU-only: 11.7 cycles per MAC. With the NPU, the global average pool (still on the CPU) is 21% of the time: Amdahl's law.

Whole run of 21 windows: CPU-only 17,739,646 cycles, NPU 217,866 cycles (NPU busy 144,354 of them). At a 50 MHz clock that is 16.9 ms vs 0.21 ms per window; a window arrives every 250 ms, so both keep up, but the NPU version can sleep >99% of the time.
