#!/usr/bin/env python3
"""Run the wake-word program CPU-only and with the NPU on the SoC; write the
per-layer cycle table (docs/stage4-cycles.md) and chart (docs/img/stage4_cycles.png)."""

import json
import re
import subprocess
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
LAYERS = ["conv1", "conv2", "conv3", "gap", "fc"]
MACS = {"conv1": 24 * 30 * 32, "conv2": 11 * 96 * 32, "conv3": 5 * 96 * 32, "gap": 0, "fc": 32 * 2}
WHERE = {"conv1": "NPU", "conv2": "NPU", "conv3": "NPU", "gap": "CPU (both)", "fc": "NPU"}


def run(backend):
    out = subprocess.run([str(ROOT / "build/sim_soc/Vtb_soc"),
                          f"+hex={ROOT}/build/sw/kws_{backend}-rv32im.hex",
                          f"+feat={ROOT}/model/inputs/stream.hex", "+quiet"],
                         capture_output=True, text=True, check=True).stdout
    layers = {m[0]: int(m[1]) for m in re.findall(r"LAYER (\w+) (\d+)", out)}
    st = dict(kv.split("=") for kv in re.search(r"WAKECHIP_STATS (.*)", out).group(1).split())
    return layers, st


def main():
    cpu, cpu_st = run("cpu")
    npu, npu_st = run("npu")
    rows = []
    for l in LAYERS:
        rows.append(dict(layer=l, macs=MACS[l], cpu=cpu[l], npu=npu[l],
                         speedup=round(cpu[l] / npu[l], 1)))
    tc, tn = sum(cpu.values()), sum(npu.values())
    (ROOT / "build/results").mkdir(parents=True, exist_ok=True)
    (ROOT / "build/results/stage4_cycles.json").write_text(json.dumps(
        {"layers": rows, "total_cpu": tc, "total_npu": tn}, indent=2))

    md = ["# Stage 4 cycle counts: one wake-word inference",
          "",
          "Cycles per inference (average over the 21 windows of `model/inputs/stream.hex`), "
          "measured with `rdcycle` on the pipelined RV32IM core (2-cycle fast multiplier, see Stage 5) in Verilator.",
          "",
          "| layer | MACs | CPU-only cycles | with NPU cycles | speedup | NPU build runs it on |",
          "|---|---:|---:|---:|---:|---|"]
    for r in rows:
        md.append(f"| {r['layer']} | {r['macs']:,} | {r['cpu']:,} | {r['npu']:,} | {r['speedup']}x | {WHERE[r['layer']]} |")
    md.append(f"| **total** | {sum(MACS.values()):,} | **{tc:,}** | **{tn:,}** | **{tc / tn:.0f}x** | |")
    md += ["",
           f"CPU-only: {tc / sum(MACS.values()):.1f} cycles per MAC. "
           f"With the NPU, the global average pool (still on the CPU) is "
           f"{100 * npu['gap'] / tn:.0f}% of the time: Amdahl's law.",
           "",
           f"Whole run of 21 windows: CPU-only {int(cpu_st['cycles']):,} cycles, "
           f"NPU {int(npu_st['cycles']):,} cycles (NPU busy {int(npu_st['npu_busy']):,} of them). "
           "At a 50 MHz clock that is "
           f"{int(cpu_st['cycles']) / 21 / 50e3:.1f} ms vs {int(npu_st['cycles']) / 21 / 50e3:.2f} ms per window; "
           "a window arrives every 250 ms, so both keep up, but the NPU version can sleep >99% of the time.",
           ""]
    (ROOT / "docs/stage4-cycles.md").write_text("\n".join(md))

    fig, ax = plt.subplots(figsize=(7.5, 3.6), dpi=150)
    y = range(len(LAYERS))
    h = 0.36
    ax.barh([i - h / 2 - 0.01 for i in y], [cpu[l] for l in LAYERS], height=h, color="#257de0", label="CPU only")
    ax.barh([i + h / 2 + 0.01 for i in y], [npu[l] for l in LAYERS], height=h, color="#f47230", label="with NPU")
    ax.set_xscale("log")
    ax.set_yticks(list(y), LAYERS, color="#191919")
    ax.invert_yaxis()
    for i, l in enumerate(LAYERS):
        ax.text(cpu[l], i - h / 2, f" {cpu[l]:,}", va="center", fontsize=8, color="#191919")
        ax.text(npu[l], i + h / 2, f" {npu[l]:,}", va="center", fontsize=8, color="#191919")
    ax.set_xlim(50, max(cpu.values()) * 8)
    ax.set_xlabel("cycles per inference (log scale)", color="#666666")
    ax.set_title(f"Wake-word inference: {tc:,} vs {tn:,} cycles ({tc / tn:.0f}x)", loc="left",
                 fontsize=11, color="#191919")
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors="#666666", length=0)
    ax.grid(axis="x", color="#eeeeee")
    ax.set_axisbelow(True)
    ax.legend(frameon=False, loc="lower right", fontsize=9)
    fig.text(0.01, 0.01, "Measured in Verilator with rdcycle. gap runs on the CPU in both builds.",
             fontsize=8, color="#666666")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(ROOT / "docs/img/stage4_cycles.png")
    print("\n".join(md))


if __name__ == "__main__":
    main()
