# WakeChip

[![ci](../../actions/workflows/ci.yml/badge.svg)](../../actions/workflows/ci.yml)
![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)

A small SoC, built in simulation: my own **RISC-V CPU** plus an **int8
matrix-multiply accelerator** (NPU), running a wake-word model. The goal is to
measure how many cycles (and how much estimated area and power) a tiny NPU
saves compared with doing the same inference on the CPU alone.

Everything runs in simulation (Verilator + cocotb). There is no FPGA. Area,
timing and power come from Yosys and OpenLane + sky130 and are **tool
estimates**, not silicon measurements.

> The model in `model/` is a stand-in keyword spotter (trained in NumPy on the
> Speech Commands word "marvin") until my TinyTorch int8 weights are dropped
> in. See [model/README.md](model/README.md) for the weight format.

## Headline numbers

| | |
|---|---|
| One wake-word inference, CPU only | **918,747 cycles** |
| Same inference with the NPU | **9,138 cycles (101x fewer)**, logits bit-exact |
| Pipelined core fmax after PnR, sky130 (tool estimate) | **90.9 MHz** typical, 47.1 MHz slowest corner |
| Critical-path fix | +19% fmax (typical), +2% cells |
| Pipelined core area (tool estimate) | 0.46 mm² core, 16,979 cells |
| 8x8 systolic array area (tool estimate) | 1.23 mm², 53,803 cells, 93.8 MHz typical |
| riscv-tests (rv32ui + rv32um) | 49 / 49 on the pipelined core |

## Block diagram: audio in, wake out

```mermaid
flowchart LR
    A[Audio 16 kHz] --> F[MFCC features<br/><i>host side, Python</i>]
    F -->|int8 frames, 1 s window<br/>every 250 ms| M[(RAM<br/>code, weights,<br/>features)]
    subgraph SoC[WakeChip SoC]
        CPU[RV32IM CPU<br/>5-stage pipeline<br/>forwarding, hazards] <-->|i/d ports| M
        CPU -->|MMIO 0x2000_0000| NPU
        subgraph NPU[NPU]
            DMA[DMA] --> SP[Scratchpad]
            SP --> ARR[8x8 int8<br/>systolic array]
            ARR --> ACC[int32<br/>accumulators]
            ACC --> RQ[Requant<br/>scale, ReLU, sat8]
            RQ --> DMA
        end
        DMA <-->|DMA port| M
        CPU -->|MMIO 0x3000_0000<br/>wake / not wake per window| DB[wake_debounce FSM<br/>2 hits, then hold-off]
    end
    DB --> W{{WAKE pin}}
```

## Layout

The pipelined RV32IM core after place and route (OpenLane, sky130_fd_sc_hd,
0.48 mm² die). Colours are metal layers: met1 blue, met2 red, met3 green,
met4 orange, met5 purple (power straps).

<img src="docs/img/layout_core_pipe.png" width="520" alt="core_pipe layout, sky130">

## Results

**Cycles per inference, CPU only vs NPU** (measured in Verilator):

![stage 4 cycles](docs/img/stage4_cycles.png)

**Cycles per program on the three cores** (measured in Verilator):

![stage 2 cycles](docs/img/stage2_cycles.png)

**fmax before and after the critical-path fix** (OpenLane tool estimate):

![stage 5 fmax](docs/img/stage5_fmax.png)

**Area after place and route** (OpenLane tool estimate):

![stage 5 area](docs/img/stage5_area.png)

**Stage 1 blocks**: cycles per multiply, and Yosys generic-gate size (tool estimate):

![multiplier cycles](docs/img/stage1_mul_cycles.png)
![area](docs/img/stage1_area_cells.png)

## Stages

| # | Stage | Docs |
|---|---|---|
| 1 | Basic blocks: CLA adder, ALU, register file, shift-add and Booth multipliers, FIFO, FSMs. Randomized cocotb tests, 100% functional coverage | [concepts](docs/stage1-concepts.md), [learned](docs/stage1-learned.md) |
| 2 | RV32I single-cycle core, then 5-stage RV32IM pipeline (forwarding, load-use stall, branch flush, mul/div). riscv-tests, random differential tests vs a Python ISS, C programs | [concepts](docs/stage2-concepts.md), [cycles](docs/stage2-cycles.md), [learned](docs/stage2-learned.md) |
| 3 | NPU: 8x8 weight-stationary int8 systolic array, scratchpad, DMA, requant, MMIO. Bit-exact vs NumPy | [concepts](docs/stage3-concepts.md), [learned](docs/stage3-learned.md) |
| 4 | Wake-word model in bare-metal C on the SoC, CPU-only vs NPU per-layer cycle table | [concepts](docs/stage4-concepts.md), [cycles](docs/stage4-cycles.md), [learned](docs/stage4-learned.md) |
| 5 | Yosys logic size; OpenLane + sky130 PnR for fmax, area and power (tool estimates); one critical path found and fixed | [concepts](docs/stage5-concepts.md), [results](docs/stage5-results.md), [learned](docs/stage5-learned.md) |

[What we borrow from PicoRV32, 一生一芯 (ysyx), Gemmini and the TPU paper](docs/references.md)

## Quick start (macOS, Apple Silicon)

```bash
brew install verilator yosys riscv64-elf-gcc   # Verilator >= 5.036 for cocotb 2
git submodule update --init                    # riscv-tests
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

make lint                         # verilator --lint-only -Wall
make test                         # Stage 1 cocotb tests with functional coverage
make test2 CROSS=riscv64-elf-     # riscv-tests, C programs, random differential tests
make test3                        # NPU vs NumPy
make test4 CROSS=riscv64-elf-     # wake-word inference on the SoC, CPU and NPU
make cycles2 cycles4              # cycle tables and charts
WAVES=1 pytest tests/test_stage1.py -k fifo_d8   # FST waveform for GTKWave
```

On Linux the cross compiler is apt's `gcc-riscv64-unknown-elf`, the default
`CROSS`. Programs use `-nostdlib` and link only `libgcc`, so the compiler
needs rv32 (ilp32) multilib. If `riscv64-elf-gcc` reports a missing rv32
libgcc, use the multilib toolchain from the `riscv-software-src/riscv`
Homebrew tap instead (not tested in CI).

**Stage 5 (place and route)** needs Docker and the sky130 PDK:

```bash
pip install volare -r requirements-asic.txt
volare enable --pdk sky130 cd1748bb197f9b7af62a54507de6624e30363943   # into ~/pdk
make asic      # OpenLane: baseline core, fixed core and NPU array (1-2 h)
make stage5    # metrics, docs/stage5-results.md, charts, layout screenshot
```

The OpenLane image `efabless/openlane:2024.04.22` is amd64. On Apple Silicon it
runs under Docker's emulation and is slower.

## Repo layout

```
rtl/common/   Stage 1 blocks            rtl/core/  RV32 cores, decoder, mul/div
rtl/npu/      systolic array, NPU        rtl/soc/   SoC top, wake unit, sim RAM
sim/          Verilator SoC testbench    sw/        bare-metal runtime, programs, KWS C code
tests/        cocotb + pytest runners    model/     features, training, int8 export
asic/         OpenLane configs           scripts/   build, area, cycles, ASIC metrics, charts
docs/         concepts, results and "what I learned" per stage
```

## Conventions

- Commits follow [Conventional Commits](https://www.conventionalcommits.org) (`feat(core): ...`, `test(npu): ...`, `ci: ...`).
- CI runs on every push: `verilator --lint-only`, riscv-tests, and the cocotb tests for every stage.
- Every power, area and timing number in this repo is a **tool estimate**.

## License

[MIT](LICENSE). The stand-in model's training data is Speech Commands (CC BY 4.0), see [model/README.md](model/README.md).
