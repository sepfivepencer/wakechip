# Stage 4 cycle counts: one wake-word inference

Cycles per inference (average over the 21 windows of `model/inputs/stream.hex`), measured with `rdcycle` on the pipelined RV32IM core (2-cycle fast multiplier, see Stage 5) in Verilator.

| layer | MACs | CPU-only cycles | with NPU cycles | speedup | NPU build runs it on |
|---|---:|---:|---:|---:|---|
| conv1 | 23,040 | 312,191 | 1,992 | 156.7x | NPU |
| conv2 | 33,792 | 413,435 | 2,825 | 146.3x | NPU |
| conv3 | 15,360 | 188,048 | 2,200 | 85.5x | NPU |
| gap | 0 | 1,922 | 1,932 | 1.0x | CPU (both) |
| fc | 64 | 3,151 | 189 | 16.7x | NPU |
| **total** | 72,256 | **918,747** | **9,138** | **101x** | |

CPU-only: 12.7 cycles per MAC. With the NPU, the global average pool (still on the CPU) is 21% of the time: Amdahl's law.

Whole run of 21 windows: CPU-only 19,321,534 cycles, NPU 219,210 cycles (NPU busy 144,354 of them). At a 50 MHz clock that is 18.4 ms vs 0.21 ms per window; a window arrives every 250 ms, so both keep up, but the NPU version can sleep >99% of the time.
