#!/usr/bin/env python3
"""Collect OpenLane results: area, cells, per-corner worst setup slack -> fmax,
power, and the critical path's start/end. All numbers are TOOL ESTIMATES
(OpenLane/OpenROAD on sky130_fd_sc_hd, signoff STA with extracted parasitics).

    python3 scripts/asic_metrics.py asic/core_pipe_base/runs/base asic/core_pipe/runs/opt ...
"""

import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def corner_slacks(max_rpt: Path):
    """First (worst) path's slack in each corner section of the max report."""
    text = max_rpt.read_text()
    out = {}
    for m in re.finditer(r"=+ (\w+) Corner =+(.*?)(?==+ \w+ Corner =+|\Z)", text, re.S):
        s = re.search(r"(-?\d+\.\d+)\s+slack \((MET|VIOLATED)\)", m.group(2))
        sp = re.search(r"Startpoint: (\S+)", m.group(2))
        ep = re.search(r"Endpoint: (\S+)", m.group(2))
        if s:
            out[m.group(1).lower()] = {"slack": float(s.group(1)),
                                       "start": sp.group(1) if sp else "?", "end": ep.group(1) if ep else "?"}
    return out


def flop_names(netlist: Path):
    """Map flip-flop instance name -> the register bit it drives (its Q net)."""
    text = netlist.read_text()
    return {m.group(1): m.group(2).lstrip("\\")
            for m in re.finditer(r"sky130_fd_sc_hd__\w*df\w+ (\S+) \(.*?\.Q\((\S+?) ?\)", text, re.S)}


def power(power_rpt: Path):
    text = power_rpt.read_text()
    out = {}
    for m in re.finditer(r"=+ (\w+) Corner =+(.*?)(?==+ \w+ Corner =+|\Z)", text, re.S):
        t = re.search(r"^Total\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)", m.group(2), re.M)
        if t:
            out[m.group(1).lower()] = {"internal_W": float(t.group(1)), "switching_W": float(t.group(2)),
                                       "leakage_W": float(t.group(3)), "total_W": float(t.group(4))}
    return out


def collect(run: Path):
    run = Path(run)
    met = next(csv.DictReader(open(run / "reports" / "metrics.csv")))
    period = float(met["CLOCK_PERIOD"])
    sign = run / "reports" / "signoff"
    nom = next(sign.glob("*-sta-rcx_nom"))
    slacks = corner_slacks(nom / "multi_corner_sta.max.rpt")
    res = {
        "design": met["design_name"], "run": run.name, "clock_period_ns": period,
        "die_area_mm2": float(met["DIEAREA_mm^2"]),
        "core_area_um2": float(met["CoreArea_um^2"]),
        "std_cells": int(met["synth_cell_count"]),
        "flow_status": met["flow_status"],
        "corners": {},
        "power_at_clock_period": power(nom / "multi_corner_sta.power.rpt"),
        "drc_violations": int(met["Magic_violations"]),
        "lvs_errors": int(met["lvs_total_errors"]),
    }
    names = flop_names(next((run / "results" / "final" / "verilog" / "gl").glob("*.nl.v")))
    for c, s in slacks.items():
        crit = period - s["slack"]
        res["corners"][c] = {"worst_slack_ns": s["slack"], "critical_path_ns": round(crit, 2),
                             "fmax_MHz": round(1000.0 / crit, 1),
                             "from": names.get(s["start"], s["start"]), "to": names.get(s["end"], s["end"])}
    return res


def main():
    rows = [collect(Path(r)) for r in sys.argv[1:]]
    out = ROOT / "build" / "results" / "asic_metrics.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    old = json.loads(out.read_text()) if out.exists() else {}
    for r in rows:
        old[f"{r['design']}/{r['run']}"] = r
    out.write_text(json.dumps(old, indent=2))
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    main()
