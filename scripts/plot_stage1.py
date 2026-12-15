#!/usr/bin/env python3
"""Draw Stage 1 charts from build/results into docs/img/.
Run after the tests (latency) and scripts/yosys_area.py (area)."""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "build" / "results"
IMG = ROOT / "docs" / "img"
BLUE, TEXT, TEXT2 = "#257de0", "#191919", "#666666"


def style(ax, title, xlabel):
    ax.set_title(title, loc="left", color=TEXT, fontsize=12)
    ax.set_xlabel(xlabel, color=TEXT2)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#cccccc")
    ax.tick_params(colors=TEXT2, length=0)
    ax.grid(axis="x", color="#eeeeee")
    ax.set_axisbelow(True)


def hbar(names, values, title, xlabel, out, note=None):
    fig, ax = plt.subplots(figsize=(7, 0.45 * len(names) + 1.4), dpi=150)
    y = range(len(names))
    ax.barh(y, values, color=BLUE, height=0.55)
    ax.set_yticks(list(y), names, color=TEXT)
    ax.invert_yaxis()
    for i, v in enumerate(values):
        ax.text(v, i, f"  {v:,}", va="center", color=TEXT, fontsize=9)
    ax.set_xlim(0, max(values) * 1.15)
    style(ax, title, xlabel)
    if note:
        fig.text(0.01, 0.01, note, color=TEXT2, fontsize=8)
    fig.tight_layout(rect=(0, 0.04 if note else 0, 1, 1))
    fig.savefig(out)
    print("wrote", out)


def main():
    IMG.mkdir(parents=True, exist_ok=True)
    lat = {m: json.loads((RES / f"latency_{m}.json").read_text())["cycles"]
           for m in ("mul_shiftadd", "mul_booth")}
    hbar(["shift-add (1 bit/cycle)", "radix-4 Booth (2 bits/cycle)"],
         [lat["mul_shiftadd"], lat["mul_booth"]],
         "Cycles per 32x32 multiply (start to done)", "clock cycles",
         IMG / "stage1_mul_cycles.png", "Measured in Verilator simulation.")
    area = json.loads((RES / "yosys_area.json").read_text())
    hbar([r["top"] for r in area], [r["cells"] for r in area],
         "Logic size per block", "generic gate cells (incl. flip-flops)",
         IMG / "stage1_area_cells.png",
         "Yosys tool estimate, generic gates, not sky130. Stage 5 adds real area.")


if __name__ == "__main__":
    main()
