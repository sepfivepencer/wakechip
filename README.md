# WakeChip

[![ci](../../actions/workflows/ci.yml/badge.svg)](../../actions/workflows/ci.yml)
![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)

A small SoC, built in simulation: my own **RISC-V CPU** plus an **int8
matrix-multiply accelerator**, running a wake-word model I trained with my
TinyTorch framework. The goal is to measure how many cycles (and how much
estimated area and power) a tiny NPU saves compared with doing the same
inference on the CPU alone.

Everything runs in simulation (Verilator + cocotb). There is no FPGA.

## Block diagram

```mermaid
flowchart LR
    A[Audio samples] --> F[Feature extraction<br/>MFCC / log-mel<br/><i>host side, Python</i>]
    F -->|int8 frames| M[(SRAM<br/>features + weights)]
    subgraph SoC[WakeChip SoC]
        CPU[RV32IM CPU<br/>5-stage pipeline] <-->|bus| M
        CPU -->|MMIO control regs| ACC
        DMA[DMA] <--> M
        DMA -->|FIFO| ACC[8x8 int8<br/>systolic array]
        ACC -->|int32 accum| DMA
        CPU --> DB[wake_debounce FSM]
    end
    DB --> W{{wake / no wake}}
```

Stage status: **Stage 1 done** (the basic blocks below). The CPU, accelerator and
full model arrive in Stages 2 to 4.

Layout screenshot: *added in Stage 5 (OpenLane + sky130 place and route).*

## Stages

| # | Stage | Status |
|---|---|---|
| 1 | Basic blocks: ALU, register file, multipliers, FIFO, FSMs | ✅ done |
| 2 | RV32IM core: single-cycle, then 5-stage pipeline; riscv-tests; C programs | ✅ done ([concepts](docs/stage2-concepts.md), [cycles](docs/stage2-cycles.md), [learned](docs/stage2-learned.md)) |
| 3 | Accelerator: 8x8 int8 systolic array, MMIO, DMA; bit-exact vs NumPy | ✅ done ([concepts](docs/stage3-concepts.md), [learned](docs/stage3-learned.md)) |
| 4 | Full model in bare-metal C, CPU-only vs accelerator cycle table | ✅ done ([concepts](docs/stage4-concepts.md), [cycles](docs/stage4-cycles.md), [learned](docs/stage4-learned.md)) |
| 5 | Yosys + OpenLane/sky130: frequency, area, power (tool estimates) | ⏳ |

## Stage 1 blocks (`rtl/common/`)

| Block | What it is | Test |
|---|---|---|
| `cla_adder.sv` | 32-bit carry-lookahead adder (4-bit lookahead blocks) | via ALU |
| `alu.sv` | RV32I ALU: ADD SUB SLL SLT SLTU XOR SRL SRA OR AND | `test_alu.py` |
| `regfile.sv` | 32x32, 2 read / 1 write, x0 = 0 | `test_regfile.py` |
| `mul_shiftadd.sv` | Sequential shift-add multiplier, signed/unsigned, 32x32 -> 64 | `test_mul.py` |
| `mul_booth.sv` | Sequential radix-4 Booth multiplier, same ports | `test_mul.py` |
| `fifo.sv` | Parameterized sync FIFO, first-word-fall-through | `test_fifo.py` (depth 2 and 8) |
| `seq_detect_moore.sv` / `_mealy.sv` | "1011" detector in both FSM styles | `test_fsm.py` |
| `wake_debounce.sv` | Wake-output FSM: N hits in a row, then hold-off | `test_fsm.py` |

Every test is randomized against a Python golden model and must reach **100%
functional coverage** (cocotb-coverage). Verilator code coverage (line, branch and
toggle) is at **100%** of reachable code. Unreachable `default:` arms are
excluded with `coverage_off`.

### Results

Cycles per multiply (measured in simulation):

![multiplier cycles](docs/img/stage1_mul_cycles.png)

Logic size per block (**Yosys tool estimate**, generic gates, not a real cell
library; FIFO shown at 8 x 8 bits):

![area](docs/img/stage1_area_cells.png)

Booth does a multiply in about half the cycles at almost the same gate count.

## Quick start (macOS, Apple Silicon)

```bash
brew install verilator yosys          # needs Verilator >= 5.036 for cocotb 2
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

make lint            # verilator --lint-only -Wall
make test            # all cocotb tests, in parallel
make cov             # + code coverage; annotated sources in build/cov_annot
make area charts     # Yosys size estimate + charts in docs/img
WAVES=1 pytest tests/test_stage1.py -k fifo_d8   # FST waveform -> open in GTKWave
```

Long or reproducible runs: `N_RANDOM=50000 RANDOM_SEED=1234 make test`.
GTKWave on Apple Silicon: `brew install --cask gtkwave`. If that doesn't work,
[Surfer](https://surfer-project.org) opens the same `.fst` files.

## Repo layout

```
rtl/common/        SystemVerilog blocks;  rtl/files.f lists them in order
tests/stage1/      cocotb testbenches;     tests/test_stage1.py is the pytest runner
tests/common/      shared clock/reset, corner values, coverage helpers
scripts/           Yosys area script, chart script
docs/              concept notes per stage, references, what I learned
```

## Docs

- [Stage 1 concepts](docs/stage1-concepts.md): two's complement, carry-lookahead, Booth, FIFOs, FSMs, coverage
- [What we borrow from PicoRV32, ysyx, Gemmini and the TPU paper](docs/references.md)
- [Stage 1: what I learned](docs/stage1-learned.md)

## Conventions

- Commits follow [Conventional Commits](https://www.conventionalcommits.org) (`feat(alu): ...`, `test(fifo): ...`, `ci: ...`).
- CI runs on every push: `verilator --lint-only`, all cocotb tests with coverage. riscv-tests are added in Stage 2.
- Every power/area number in this repo is a **tool estimate**.

## License

[MIT](LICENSE)
