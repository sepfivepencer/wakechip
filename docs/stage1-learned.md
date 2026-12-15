# Stage 1: what you learned

**Digital logic**
- Two's complement: one adder does ADD, SUB, SLT and SLTU. Carry-out is the unsigned flag and overflow is the signed one.
- Carry-lookahead: generate/propagate turns a 32-step carry chain into 8 block steps. That's area for speed.
- Sequential multiplication: shift-add (1 bit/cycle, 33 cycles) vs radix-4 Booth (2 bits/cycle, 18 cycles), at almost the same logic size (1,416 vs 1,409 Yosys cells).
- Register file semantics: 2R1W, x0 hard-wired, read-during-write returns the old value.
- FIFO full/empty with an extra pointer bit; first-word-fall-through read.
- Moore vs Mealy: same function, different state count and output timing (measured: Mealy fires one cycle earlier).
- Asynchronous active-low reset, `always_ff` vs `always_comb`, `unique case`, enum states.

**Verification**
- Golden models in Python, constrained-random stimulus biased toward corners.
- Functional coverage with cross bins, and *coverage closure* when random alone stalls (61% after the random phase, then 100% after closure, on the multiplier cross).
- Code coverage (line, branch, toggle) as a design-review tool: it found an over-wide counter.
- Mutation check: break the design on purpose to prove the test can fail.
- Reproducibility: every run logs its seed; `RANDOM_SEED=<n>` replays it.

**Tools**
- Verilator lint (`-Wall`), including a false combinational-loop warning and how `split_var` fixes it.
- Tool portability: Yosys's SystemVerilog frontend can't take package types in ports, so we used constants.
- Yosys generic synthesis to compare blocks (tool estimates, not silicon area).
