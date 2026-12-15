#!/usr/bin/env python3
"""Stage 5 report: OpenLane metrics before/after the critical-path fix, turned
into a results page (docs/stage5-results.md) and charts (docs/img/stage5_*.png).

Needs: build/results/asic_metrics.json (scripts/asic_metrics.py), the sims
from `make sims` plus `scripts/build_sim.sh pipe-mul1|soc-mul1`, and
build/results/yosys_area.json (`python3 scripts/yosys_area.py --big`).

All area, timing and power numbers are TOOL ESTIMATES (Yosys / OpenLane /
OpenSTA, sky130_fd_sc_hd), not silicon measurements.
"""

import json
import re
import subprocess
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "build/results"
BLUE, ORANGE, INK, MUTED, GRID = "#257de0", "#f47230", "#191919", "#666666", "#eeeeee"
CORNERS = ["slowest", "typical", "fastest"]


def sim(build, hexfile, feat=None):
    cmd = [str(ROOT / f"build/sim_{build}/Vtb_soc"), f"+hex={ROOT}/build/sw/{hexfile}.hex", "+quiet"]
    if feat:
        cmd.append(f"+feat={ROOT}/{feat}")
    out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout
    return int(re.search(r"WAKECHIP_STATS .*?cycles=(\d+)", out).group(1))


def style(ax):
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#cccccc")
    ax.tick_params(colors=MUTED, length=0, labelsize=8)
    ax.set_axisbelow(True)


def main():
    m = json.loads((RES / "asic_metrics.json").read_text())
    base, opt = m["core_pipe/base"], m["core_pipe/opt"]
    npu = m.get("npu_array/run")
    area = {r["top"]: r for r in json.loads((RES / "yosys_area.json").read_text())}

    # Same programs on both multiplier versions: does the faster clock win
    # back the extra cycle per multiply?
    progs = [("matmul", "matmul-rv32im", None), ("qsort", "qsort-rv32im", None),
             ("kws (CPU only, 21 windows)", "kws_cpu-rv32im", "model/inputs/stream.hex"),
             ("kws (with NPU, 21 windows)", "kws_npu-rv32im", "model/inputs/stream.hex")]
    rows = []
    for name, hexf, feat in progs:
        b = "soc" if feat else "pipe"
        c1, c2 = sim(f"{b}-mul1", hexf, feat), sim(b, hexf, feat)
        rows.append(dict(prog=name, cyc_base=c1, cyc_opt=c2))

    def fmax(r, c):
        return r["corners"][c]["fmax_MHz"]

    # ---- results page -------------------------------------------------
    L = ["# Stage 5 results: synthesis and place-and-route",
         "",
         "> **All area, timing and power numbers here are tool estimates** from Yosys and "
         "OpenLane (OpenROAD + OpenSTA) with the SkyWater sky130_fd_sc_hd standard cells, "
         "signoff STA with extracted parasitics (nominal RC). They are not silicon measurements.",
         "",
         "## Logic size (Yosys, generic gates)",
         "",
         "| block | cells | flip-flops |", "|---|---:|---:|"]
    for k in ["core_single", "core_pipe (fast mul)", "core_pipe (Booth mul)",
              "npu_array 8x8", "npu (M<=16, 1 KiB spad)"]:
        if k in area:
            L.append(f"| {k} | {area[k]['cells']:,} | {area[k]['flops']:,} |")
    L += ["", "Generic gates have no real size. Use this table to compare blocks, not as area.", "",
          "## Place and route: pipelined core (`asic/core_pipe`)", "",
          "Clock constraint 20 ns (50 MHz). fmax = 1 / (20 ns - worst setup slack).", "",
          "| | baseline (1-cycle mul) | fixed (2-cycle mul) |", "|---|---:|---:|"]
    for c in CORNERS:
        L.append(f"| fmax, {c} corner | {fmax(base, c)} MHz | **{fmax(opt, c)} MHz** |")
    for c in CORNERS:
        L.append(f"| worst slack, {c} | {base['corners'][c]['worst_slack_ns']} ns | "
                 f"{opt['corners'][c]['worst_slack_ns']} ns |")
    L += [f"| critical path (typical) | `{base['corners']['typical']['from']}` -> "
          f"`{base['corners']['typical']['to']}` | `{opt['corners']['typical']['from']}` -> "
          f"`{opt['corners']['typical']['to']}` |",
          f"| std cells after synthesis | {base['std_cells']:,} | {opt['std_cells']:,} |",
          f"| core area | {base['core_area_um2'] / 1e6:.3f} mm^2 | {opt['core_area_um2'] / 1e6:.3f} mm^2 |",
          f"| die area | {base['die_area_mm2']:.3f} mm^2 | {opt['die_area_mm2']:.3f} mm^2 |"]
    for c in ["typical", "slowest"]:
        pb, po = base["power_at_clock_period"][c], opt["power_at_clock_period"][c]
        L.append(f"| power @ 50 MHz, {c} (default activity) | {pb['total_W'] * 1e3:.1f} mW | "
                 f"{po['total_W'] * 1e3:.1f} mW |")
    L.append(f"| DRC / LVS errors | {base['drc_violations']} / {base['lvs_errors']} | "
             f"{opt['drc_violations']} / {opt['lvs_errors']} |")
    if npu:
        L += ["", "## Place and route: 8x8 systolic array (`asic/npu_array`)", "",
              "| | npu_array 8x8 |", "|---|---:|"]
        for c in CORNERS:
            L.append(f"| fmax, {c} corner | {fmax(npu, c)} MHz |")
        L += [f"| std cells | {npu['std_cells']:,} |",
              f"| core area | {npu['core_area_um2'] / 1e6:.3f} mm^2 |",
              f"| power @ 50 MHz, typical (default activity) | "
              f"{npu['power_at_clock_period']['typical']['total_W'] * 1e3:.1f} mW |",
              f"| DRC / LVS errors | {npu['drc_violations']} / {npu['lvs_errors']} |",
              "", f"The 64 int8 MAC cells take {npu['core_area_um2'] / opt['core_area_um2']:.1f}x the "
              "area of the whole CPU core. This is the price of the 101x cycle saving in Stage 4. "
              "The full NPU (scratchpad, DMA, accumulators, requant) is bigger still; its scratchpad "
              "would be an SRAM macro in a real chip, so only the array is placed and routed here."]
    L += ["", "## Did the fix pay off? Time = cycles / fmax", "",
          "Cycles measured in Verilator; time uses the **slowest-corner** fmax "
          "(the one a real product must meet).", "",
          "| program | cycles, 1-cycle mul | cycles, 2-cycle mul | time before | time after | speedup |",
          "|---|---:|---:|---:|---:|---:|"]
    fb, fo = fmax(base, "slowest"), fmax(opt, "slowest")
    for r in rows:
        tb, to = r["cyc_base"] / fb / 1e3, r["cyc_opt"] / fo / 1e3  # ms
        r.update(t_base=tb, t_opt=to)
        L.append(f"| {r['prog']} | {r['cyc_base']:,} | {r['cyc_opt']:,} | {tb:.2f} ms | {to:.2f} ms | "
                 f"{tb / to:.2f}x |")
    L += ["", "### Reading the numbers", "",
          "- The fix moved the worst path. Before: EX/MEM register -> forwarding compare and mux -> "
          "multiplier. After: operand register -> multiplier only. That is the whole gain: "
          f"+{(fmax(opt, 'typical') / fmax(base, 'typical') - 1) * 100:.0f}% fmax at the typical corner, "
          f"+{(fmax(opt, 'slowest') / fmax(base, 'slowest') - 1) * 100:.0f}% at the slowest, "
          f"for {opt['std_cells'] - base['std_cells']} more cells (66 operand flip-flops plus buffers).",
          "- The slowest corner still misses 50 MHz. The next fix would split the 33x33 multiply itself "
          "into two pipeline stages (or use Booth radix-4 partial products with a Wallace tree).",
          "- Each MUL now takes one more cycle, so programs with many multiplies gain less "
          "(matmul) than programs with few (qsort, and the NPU build where the NPU does the multiplies).",
          "- Power dropped mostly in combinational logic. Before the fix the big multiplier's inputs came "
          "straight from the forwarding muxes, so it recomputed on every instruction, multiply or not. "
          "Now its inputs are registers loaded only on a MUL (this is called *operand isolation*). "
          "Power at a fixed 50 MHz uses OpenSTA's default switching activity, so treat it as a "
          "comparison between the two versions, not as a battery-life prediction.", ""]
    (ROOT / "docs/stage5-results.md").write_text("\n".join(L))
    (RES / "stage5_time.json").write_text(json.dumps(rows, indent=2))

    # ---- chart 1: fmax per corner, before vs after --------------------
    fig, ax = plt.subplots(figsize=(7, 3.3), dpi=150)
    y = range(len(CORNERS))
    h = 0.36
    for i, c in enumerate(CORNERS):
        for dy, r, col in ((-h / 2 - 0.01, base, BLUE), (h / 2 + 0.01, opt, ORANGE)):
            v = fmax(r, c)
            ax.barh(i + dy, v, height=h, color=col)
            ax.text(v, i + dy, f" {v:.1f}", va="center", fontsize=8, color=INK)
    ax.set_yticks(list(y), [f"{c} corner" for c in CORNERS], color=INK)
    ax.invert_yaxis()
    ax.set_xlim(0, max(fmax(opt, "fastest"), fmax(base, "fastest")) * 1.15)
    ax.set_xlabel("max clock frequency, MHz (tool estimate, higher is better)", color=MUTED, fontsize=8)
    ax.grid(axis="x", color=GRID)
    style(ax)
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=BLUE, label="baseline: 1-cycle multiply"),
                       Patch(color=ORANGE, label="fixed: operands registered (2-cycle)")],
              frameon=False, fontsize=8, loc="lower left", bbox_to_anchor=(0, 1.0), ncol=2,
              borderaxespad=0.2)
    ax.set_title("Pipelined core fmax after place and route (OpenLane, sky130)",
                 loc="left", fontsize=10, color=INK, pad=22)
    fig.tight_layout()
    fig.savefig(ROOT / "docs/img/stage5_fmax.png")

    # ---- chart 2: sky130 cell area -----------------------------------
    blocks = [("core_pipe, baseline", base), ("core_pipe, fixed", opt)]
    if npu:
        blocks.append(("npu_array 8x8", npu))
    fig, ax = plt.subplots(figsize=(7, 0.6 + 0.5 * len(blocks)), dpi=150)
    for i, (n, r) in enumerate(blocks):
        a = r["core_area_um2"] / 1e6
        ax.barh(i, a, height=0.55, color=BLUE)
        ax.text(a, i, f" {a:.3f} mm²  ({r['std_cells']:,} cells)", va="center", fontsize=8, color=INK)
    ax.set_yticks(range(len(blocks)), [b[0] for b in blocks], color=INK)
    ax.invert_yaxis()
    ax.set_xlim(0, max(b[1]["core_area_um2"] for b in blocks) / 1e6 * 1.5)
    ax.set_xlabel("core area, mm² (tool estimate, sky130_fd_sc_hd)", color=MUTED, fontsize=8)
    ax.grid(axis="x", color=GRID)
    style(ax)
    ax.set_title("Placed-and-routed area", loc="left", fontsize=10, color=INK)
    fig.tight_layout()
    fig.savefig(ROOT / "docs/img/stage5_area.png")
    print("\n".join(L))


if __name__ == "__main__":
    main()
