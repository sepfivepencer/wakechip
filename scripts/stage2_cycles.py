#!/usr/bin/env python3
"""Run the C programs on every core and tabulate cycles, CPI and the
pipeline's stall breakdown. Writes build/results/stage2_cycles.json,
docs/stage2-cycles.md and docs/img/stage2_cycles.png."""

import json
import re
import subprocess
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CORES = {"single": "rv32i", "pipe": "rv32im", "pipe-booth": "rv32im"}
LABEL = {"single": "single-cycle RV32I", "pipe": "5-stage RV32IM (2-cycle fast mul)",
         "pipe-booth": "5-stage RV32IM (Booth mul)"}
PROGS = ["fib", "qsort", "matmul"]


def run(core, prog):
    out = subprocess.run([str(ROOT / f"build/sim_{core}/Vtb_soc"),
                          f"+hex={ROOT}/build/sw/{prog}-{CORES[core]}.hex", "+quiet"],
                         capture_output=True, text=True, check=True).stdout
    st = dict(kv.split("=") for kv in re.search(r"WAKECHIP_STATS (.*)", out).group(1).split())
    return {k: int(v) for k, v in st.items() if k not in ("core",)}


def main():
    rows = []
    for prog in PROGS:
        for core in CORES:
            st = run(core, prog)
            st.update(prog=prog, core=core, cpi=round(st["cycles"] / st["instret"], 3))
            rows.append(st)
    (ROOT / "build/results").mkdir(parents=True, exist_ok=True)
    (ROOT / "build/results/stage2_cycles.json").write_text(json.dumps(rows, indent=2))

    md = ["| program | core | cycles | instructions | CPI | load-use stalls | taken branches/jumps (x2 bubbles) | mul/div stall cycles |",
          "|---|---|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        md.append(f"| {r['prog']} | {LABEL[r['core']]} | {r['cycles']:,} | {r['instret']:,} | {r['cpi']:.2f} | "
                  f"{r['load_use']:,} | {r['flush']:,} | {r['md_stall']:,} |")
    note = ("\nWhole-program counts from the simulator (startup and printing included). "
            "The single-cycle core has CPI = 1 but needs a much longer clock period; "
            "Stage 5 converts cycles to time using each core's max frequency.\n")
    (ROOT / "docs/stage2-cycles.md").write_text("# Stage 2 cycle counts\n\n" + "\n".join(md) + "\n" + note)

    fig, axes = plt.subplots(1, len(PROGS), figsize=(10, 3.2), dpi=150)
    for ax, prog in zip(axes, PROGS):
        rs = [r for r in rows if r["prog"] == prog]
        names = [LABEL[r["core"]].replace(" (", "\n(") for r in rs]
        ax.barh(range(len(rs)), [r["cycles"] for r in rs], color="#257de0", height=0.55)
        ax.set_yticks(range(len(rs)), names if prog == PROGS[0] else [""] * len(rs), fontsize=8)
        ax.invert_yaxis()
        for i, r in enumerate(rs):
            ax.text(r["cycles"], i, f" {r['cycles']/1000:.0f}k", va="center", fontsize=8, color="#191919")
        ax.set_xlim(0, max(r["cycles"] for r in rs) * 1.3)
        ax.set_title(prog, loc="left", fontsize=10, color="#191919")
        for s in ("top", "right", "left"):
            ax.spines[s].set_visible(False)
        ax.tick_params(colors="#666666", length=0, labelsize=8)
        ax.grid(axis="x", color="#eeeeee")
        ax.set_axisbelow(True)
    fig.suptitle("Cycles per program (lower is better), measured in Verilator", x=0.01, ha="left", fontsize=11)
    fig.tight_layout()
    fig.savefig(ROOT / "docs/img/stage2_cycles.png")
    print("\n".join(md))


if __name__ == "__main__":
    main()
