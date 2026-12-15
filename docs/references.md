# What we borrow, and from where

Updated each stage. Ideas only: no code is copied.

| Source | Idea | Where in WakeChip |
|---|---|---|
| **PicoRV32** (`picorv32_pcpi_mul`) | Multiply is a separate *multi-cycle* unit with a start / busy / done handshake, so the core can stay small. Signedness for MUL/MULH/MULHSU/MULHU is passed in as two flags, not as four different multipliers. | `mul_shiftadd.sv`, `mul_booth.sv` (`a_signed`, `b_signed`) |
| **PicoRV32** | Register file read ports return 0 for `x0` explicitly, instead of trusting what is stored there. | `regfile.sv` |
| **一生一芯 (ysyx)** | The ALU exercise: one adder does add, sub and compare, and the signed less-than flag is worked out from the sign and overflow bits. Also the ysyx habit of checking hardware against a reference model on every step (their DiffTest). Here, that's the Python golden models. | `alu.sv`, every `tests/stage1/test_*.py` |
| **一生一芯 (ysyx)** | Moving from a shift-add multiplier to a Booth multiplier, and measuring the cycle count, as a guided step. | `mul_booth.sv`, `docs/img/stage1_mul_cycles.png` |
| **Gemmini** | Decoupled blocks connected through FIFO queues with full/empty flow control (Gemmini uses Chisel `Queue`s between its DMA, scratchpad and mesh). | `fifo.sv`, which Stage 3 will reuse |
| **PicoRV32** (`tests/riscv_test.h`) | Run the official riscv-tests with a tiny custom `riscv_test.h` instead of the full machine-mode environment: pass/fail is a store to a magic address. | `sw/riscv-tests/env/riscv_test.h` (Stage 2) |
| **PicoRV32** | Make fast multiply a parameter (PicoRV32 has `ENABLE_MUL` vs `ENABLE_FAST_MUL`), so area and speed can be traded and compared. | `muldiv.sv` `FAST_MUL` (Stage 2) |
| **一生一芯 (ysyx)** | The single-cycle core first, then the pipeline; and DiffTest, where every instruction is checked against a reference simulator. Our version compares final state against a Python ISS on random programs. | `core_single.sv`, `core_pipe.sv`, `tests/stage2/random_prog.py` (Stage 2) |
| **一生一芯 (ysyx)** | A tiny bare-metal runtime (like ysyx's abstract-machine): `crt0`, linker script, MMIO `putch`, `halt`. | `sw/common/` (Stage 2) |
| **Gemmini** | Software view: a small C library (like Gemmini's `gemmini.h`) that tiles a layer into accelerator commands, with im2col-style convolution on top of a matmul engine. | `sw/kws/kws.c` `dense_npu` (Stage 4) |
| **Google TPU paper** | The paper's point that inference is mostly matrix multiplies of quantized int8 data, and its use of measured cycles rather than peak numbers when comparing with a CPU. | `docs/stage4-cycles.md` (Stage 4) |
| **Google TPU paper** (Jouppi et al., ISCA 2017) | Weight-stationary systolic matrix unit; int8 multiplies with 32-bit accumulators; separate accumulator storage that sums across K slices; a CPU (host) that sends coarse commands instead of instructions. Ours is 8x8 instead of 256x256. | `npu_array.sv`, `npu_pe.sv`, `acc` in `npu.sv` (Stage 3) |
| **Gemmini** | A systolic mesh behind a scratchpad that a DMA engine fills from main memory, configured by the CPU; keeping one operand resident in the scratchpad to reuse it; requantization (scale, ReLU, saturate) on the way out. | `npu.sv` (spad, `LOAD_A`, `npu_requant.sv`) (Stage 3) |
| **PicoRV32** (`scripts/` synthesis/timing flow, `ENABLE_FAST_MUL` vs `ENABLE_MUL`) | Measure fmax and area of each configuration with real tools and publish the table, rather than claiming speed from cycle counts. PicoRV32's fast multiplier is also a separate pipelined unit, not one combinational block. | `asic/`, `docs/stage5-results.md`, the 2-cycle multiply in `muldiv.sv` (Stage 5) |
| **一生一芯 (ysyx)** | The ysyx flow puts every core through open-source synthesis and STA (yosys-sta) early, and teaches reading the timing report to find and pipeline the worst path. | `scripts/asic_metrics.py`, `docs/stage5-concepts.md` (Stage 5) |
| **Gemmini** | Gemmini's papers report area and fmax from a real place-and-route flow for each generator configuration, and compare accelerator area with the CPU it sits next to. | `docs/stage5-results.md` core vs `npu_array` area (Stage 5) |
| **Google TPU paper** | Judge an accelerator by delivered performance per unit of time and area, using the clock the chip actually closes timing at. | time = cycles / fmax table in `docs/stage5-results.md` (Stage 5) |
