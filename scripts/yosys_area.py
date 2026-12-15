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
TOPS = ["alu", "regfile", "mul_shiftadd", "mul_booth", "fifo",
        "seq_detect_moore", "seq_detect_mealy", "wake_debounce"]
OUT = ROOT / "build" / "results" / "yosys_area.json"


def synth(top: str) -> dict:
    reads = "; ".join(f"read_verilog -sv {ROOT / f}" for f in FILES)
    script = f"{reads}; synth -flatten -top {top}; abc -g AND,NAND,OR,NOR,XOR,XNOR,MUX; opt_clean; stat"
    out = subprocess.run(["yosys", "-q", "-p", script + "; tee -o /dev/stdout stat"],
                         capture_output=True, text=True)
    if out.returncode:
        sys.exit(f"yosys failed on {top}:\n{out.stderr[-2000:]}")
    text = out.stdout
    cells = int(re.findall(r"Number of cells:\s+(\d+)", text)[-1])
    ffs = sum(int(n) for n in re.findall(r"\$_(?:S?DFF\w*|DFFE\w*|ALDFF\w*)_?\s+(\d+)", text))
    return {"top": top, "cells": cells, "flops": ffs}


def main() -> None:
    rows = [synth(t) for t in TOPS]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rows, indent=2))
    print(f"{'block':18} {'cells':>7} {'flops':>7}   (Yosys generic-gate estimate)")
    for r in rows:
        print(f"{r['top']:18} {r['cells']:7d} {r['flops']:7d}")


if __name__ == "__main__":
    main()
