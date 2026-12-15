# What we borrow, and from where

Updated each stage. Ideas only: no code is copied.

| Source | Idea | Where in WakeChip |
|---|---|---|
| **PicoRV32** (`picorv32_pcpi_mul`) | Multiply is a separate *multi-cycle* unit with a start / busy / done handshake, so the core can stay small. Signedness for MUL/MULH/MULHSU/MULHU is passed in as two flags, not as four different multipliers. | `mul_shiftadd.sv`, `mul_booth.sv` (`a_signed`, `b_signed`) |
| **PicoRV32** | Register file read ports return 0 for `x0` explicitly, instead of trusting what is stored there. | `regfile.sv` |
| **一生一芯 (ysyx)** | The ALU exercise: one adder does add, sub and compare, and the signed less-than flag is worked out from the sign and overflow bits. Also the ysyx habit of checking hardware against a reference model on every step (their DiffTest). Here, that's the Python golden models. | `alu.sv`, every `tests/stage1/test_*.py` |
| **一生一芯 (ysyx)** | Moving from a shift-add multiplier to a Booth multiplier, and measuring the cycle count, as a guided step. | `mul_booth.sv`, `docs/img/stage1_mul_cycles.png` |
| **Gemmini** | Decoupled blocks connected through FIFO queues with full/empty flow control (Gemmini uses Chisel `Queue`s between its DMA, scratchpad and mesh). | `fifo.sv`, which Stage 3 will reuse |
| **Google TPU paper** (Jouppi et al., ISCA 2017) | Not used yet. Stage 3 takes its weight-stationary systolic array and its int8 multiply-accumulate with wide accumulators. | Stage 3 |
