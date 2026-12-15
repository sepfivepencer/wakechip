#!/usr/bin/env python3
"""Synthesize each Stage 1 block with Yosys to generic gates and record the
cell count. These are TOOL ESTIMATES with a generic gate library, not a real
standard-cell library: use them to compare designs, not as silicon area.
(Stage 5 replaces this with OpenLane + sky130.)"""

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = (ROOT / "rtl" / "files.f").read_text().split()
CORE = FILES + (ROOT / "rtl" / "core.f").read_text().split()
NPU = (ROOT / "rtl" / "npu.f").read_text().split()
TOPS = ["alu", "regfile", "mul_shiftadd", "mul_booth", "fifo",
        "seq_detect_moore", "seq_detect_mealy", "wake_debounce"]
# Stage 5: whole blocks. (name, top, files, parameters)
BIG = [
    ("core_single", "core_single", CORE, {}),
    ("core_pipe (fast mul)", "core_pipe", CORE, {"FAST_MUL": 1}),
    ("core_pipe (Booth mul)", "core_pipe", CORE, {"FAST_MUL": 0}),
    ("npu_array 8x8", "npu_array", NPU, {}),
    ("npu (M<=16, 1 KiB spad)", "npu", NPU, {"MAX_M": 16, "SPAD_W": 128}),
]
OUT = ROOT / "build" / "results" / "yosys_area.json"


def synth(top: str, files=None, params=None, name=None) -> dict:
    reads = "; ".join(f"read_verilog -sv {ROOT / f}" for f in (files or FILES))
    chp = "".join(f"; chparam -set {k} {v} {top}" for k, v in (params or {}).items())
    script = (f"{reads}{chp}; synth -flatten -top {top}; "
              "abc -g AND,NAND,OR,NOR,XOR,XNOR,MUX; opt_clean; stat")
    out = subprocess.run(["yosys", "-q", "-p", script + "; tee -o /dev/stdout stat"],
                         capture_output=True, text=True)
    if out.returncode:
        sys.exit(f"yosys failed on {top}:\n{out.stderr[-2000:]}")
    text = out.stdout
    cells = int(re.findall(r"Number of cells:\s+(\d+)", text)[-1])
    ffs = sum(int(n) for n in re.findall(r"\$_(?:S?DFF\w*|DFFE\w*|ALDFF\w*)_?\s+(\d+)", text))
    return {"top": name or top, "cells": cells, "flops": ffs}


def main() -> None:
    big = "--big" in sys.argv
    rows = [synth(t) for t in TOPS]
    if big:
        rows += [synth(top, files, params, name) for name, top, files, params in BIG]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rows, indent=2))
    print(f"{'block':26} {'cells':>7} {'flops':>7}   (Yosys generic-gate estimate)")
    for r in rows:
        print(f"{r['top']:26} {r['cells']:7d} {r['flops']:7d}")


if __name__ == "__main__":
    main()
