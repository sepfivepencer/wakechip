"""Stage 3: build the NPU with Verilator and run its cocotb test."""

import os
from pathlib import Path

from cocotb_tools.runner import get_runner

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / "tests"
SOURCES = [ROOT / line for line in (ROOT / "rtl" / "npu.f").read_text().split()]


def test_npu():
    build_dir = ROOT / "build" / "sim" / "npu"
    runner = get_runner("verilator")
    runner.build(sources=SOURCES, hdl_toplevel="npu", build_dir=build_dir, always=True,
                 build_args=["-Wall", "-Wno-fatal"] + (["--coverage"] if os.environ.get("COV") == "1" else []))
    pp = os.pathsep.join([str(TESTS), str(TESTS / "stage3"), os.environ.get("PYTHONPATH", "")])
    runner.test(hdl_toplevel="npu", test_module="test_npu", test_dir=TESTS / "stage3",
                build_dir=build_dir, results_xml=str(build_dir / "results.xml"),
                extra_env={"PYTHONPATH": pp})
