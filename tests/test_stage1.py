"""pytest entry point: build each Stage 1 block with Verilator and run its
cocotb testbench.

    pytest -n auto tests/test_stage1.py        # all blocks, in parallel
    pytest tests/test_stage1.py -k booth       # one block
    COV=1 pytest tests/test_stage1.py          # + Verilator line/toggle coverage
    WAVES=1 pytest tests/test_stage1.py -k fifo  # + FST waveform for GTKWave
    N_RANDOM=50000 RANDOM_SEED=123 pytest ...  # longer / reproducible run
"""

import os
from pathlib import Path

import pytest
from cocotb_tools.runner import get_runner

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / "tests"
SOURCES = [ROOT / line for line in (ROOT / "rtl" / "files.f").read_text().split()]

COV = os.environ.get("COV") == "1"
WAVES = os.environ.get("WAVES") == "1"

# (pytest id, toplevel module, cocotb test module, test names or None=all, parameters)
CASES = [
    ("alu", "alu", "test_alu", None, {}),
    ("regfile", "regfile", "test_regfile", None, {}),
    ("mul_shiftadd", "mul_shiftadd", "test_mul", None, {}),
    ("mul_booth", "mul_booth", "test_mul", None, {}),
    ("fifo_d2", "fifo", "test_fifo", None, {"DEPTH": 2, "WIDTH": 8}),
    ("fifo_d8", "fifo", "test_fifo", None, {"DEPTH": 8, "WIDTH": 16}),
    ("seq_detect_moore", "seq_detect_moore", "test_fsm", "detector_random", {}),
    ("seq_detect_mealy", "seq_detect_mealy", "test_fsm", "detector_random", {}),
    ("wake_debounce", "wake_debounce", "test_fsm", "debounce_random", {"HITS": 3, "HOLDOFF": 8}),
]


@pytest.mark.parametrize("case_id,top,module,testcase,params", CASES, ids=[c[0] for c in CASES])
def test_block(case_id, top, module, testcase, params):
    build_dir = ROOT / "build" / "sim" / case_id
    build_args = ["-Wall", "-Wno-fatal"]
    if COV:
        build_args += ["--coverage"]
    if WAVES:
        build_args += ["--trace-fst", "--trace-structs"]

    runner = get_runner("verilator")
    runner.build(
        sources=SOURCES,
        hdl_toplevel=top,
        parameters=params,
        build_args=build_args,
        build_dir=build_dir,
        waves=WAVES,
        always=True,
    )
    os.environ["PYTHONPATH"] = os.pathsep.join(
        [str(TESTS), str(TESTS / "stage1"), os.environ.get("PYTHONPATH", "")])
    runner.test(
        hdl_toplevel=top,
        test_module=module,
        testcase=testcase,
        test_dir=TESTS / "stage1",
        build_dir=build_dir,
        results_xml=str(build_dir / "results.xml"),
        waves=WAVES,
        plusargs=[f"+verilator+coverage+file+{build_dir / 'coverage.dat'}"] if COV else [],
        extra_env={"PYTHONPATH": os.environ["PYTHONPATH"]},
    )
