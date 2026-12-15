# Stage 2: what you learned

**Computer architecture**
- The RV32I instruction formats and how one decoder makes control signals for every instruction.
- Single-cycle datapath: CPI = 1, but the clock period is set by the slowest path (loads).
- 5-stage pipeline: pipeline registers, valid bits, bubbles, stalls, flushes.
- Data hazards: EX/MEM and MEM/WB forwarding, the WB->ID bypass, and the 1-cycle load-use stall.
- Control hazards: predict not-taken, resolve in EX, 2-cycle flush penalty (measured: 15,006 taken branches/jumps in `fib(20)`).
- Structural hazards: a shared multi-cycle mul/div unit stalls the pipeline. A Booth multiplier costs 2.3x on int8 matmul compared with a 2-cycle array multiplier.
- RV32M semantics, including the no-trap divide corner cases.
- A real pipeline bug found by riscv-tests `mul` test 33: the multiplier restarted in the same cycle it finished (fixed by also checking `done`).

**Verification**
- Running the official riscv-tests with a custom bare-metal environment (the PicoRV32 approach).
- Differential testing against an instruction-set simulator, with random programs designed to stress hazards.
- Mutation check: disable one forwarding path and see the random tests fail.

**Toolchain**
- Cross-compiling bare-metal C: `crt0.S` (stack, `gp`, zeroing `.bss`), a linker script, `-march=rv32i` vs `rv32im` and libgcc's software multiply.
- Memory-mapped I/O for printing and exit codes; `rdcycle`/`rdinstret` for measuring code.
- Verilator `--binary --timing` testbenches with plusargs.
