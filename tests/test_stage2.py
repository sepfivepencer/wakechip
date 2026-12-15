"""Stage 2 tests: run the official riscv-tests, the C programs and random
differential programs on the cores (Verilator --binary SoC testbench).

    make sw sims              # build programs and simulators first
    pytest -n auto tests/test_stage2.py
    RAND_N=200 pytest tests/test_stage2.py -k random   # more random programs
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SW = ROOT / "build" / "sw"
CROSS = os.environ.get("CROSS", "riscv64-unknown-elf-")
CORES = ["single", "pipe", "pipe-booth"]
sys.path.insert(0, str(ROOT / "tests" / "stage2"))
import random_prog  # noqa: E402

TESTS = sorted(p.stem for p in SW.glob("rv32u*.hex"))
PROGRAMS = {"hello": None, "fib": "fib(20) = 6765", "qsort": "sorted",
            "matmul": "checksum=0x58c59b44"}
N_RAND = int(os.environ.get("RAND_N", "20"))


def run(core: str, hexfile: Path, timeout=120) -> subprocess.CompletedProcess:
    sim = ROOT / "build" / f"sim_{core}" / "Vtb_soc"
    if not sim.exists():
        pytest.skip(f"{sim} not built (run `make sims`)")
    return subprocess.run([str(sim), f"+hex={hexfile}", "+quiet"],
                          capture_output=True, text=True, timeout=timeout)


def stats(out: str) -> dict:
    m = re.search(r"WAKECHIP_STATS (.*)", out)
    return dict(kv.split("=") for kv in m.group(1).split()) if m else {}


@pytest.mark.parametrize("core", CORES)
@pytest.mark.parametrize("test", TESTS)
def test_riscv_tests(core, test):
    if core == "single" and test.startswith("rv32um"):
        pytest.skip("single-cycle core is RV32I only")
    r = run(core, SW / f"{test}.hex")
    st = stats(r.stdout)
    assert r.returncode == 0 and st.get("code") == "0", (
        f"{test} failed on {core}: code {st.get('code')} (failing test number = code >> 1)\n{r.stdout[-500:]}")


@pytest.mark.parametrize("core", CORES)
@pytest.mark.parametrize("prog", list(PROGRAMS))
def test_programs(core, prog):
    isa = "rv32i" if core == "single" else "rv32im"
    r = run(core, SW / f"{prog}-{isa}.hex", timeout=600)
    assert r.returncode == 0, r.stdout[-1000:]
    if PROGRAMS[prog]:
        assert PROGRAMS[prog] in r.stdout


def build_random(seed: int, use_m: bool, tag: str) -> tuple[Path, str]:
    # One file set per (seed, core): pytest-xdist runs the cores in parallel,
    # and two workers writing the same .elf at once gave an empty file.
    out = ROOT / "build" / "rand" / f"r{seed}{'' if use_m else '_i'}_{tag}"
    cmd = [sys.executable, str(ROOT / "tests" / "stage2" / "random_prog.py"),
           "--seed", str(seed), "--out", str(out)] + ([] if use_m else ["--no-m"])
    subprocess.run(cmd, check=True)
    elf = out.with_suffix(".elf")
    march = "rv32im_zicsr" if use_m else "rv32i_zicsr"
    subprocess.run([f"{CROSS}gcc", f"-march={march}", "-mabi=ilp32", "-nostdlib",
                    "-nostartfiles", "-static", "-Wl,--no-warn-rwx-segments",
                    f"-T{ROOT / 'sw/common/link.ld'}", "-o", str(elf),
                    str(out.with_suffix(".S")), str(ROOT / "sw/common/rand_dump.S")], check=True)
    subprocess.run([f"{CROSS}objcopy", "-O", "binary", str(elf), str(out.with_suffix(".bin"))], check=True)
    subprocess.run([sys.executable, str(ROOT / "sw/common/bin2hex.py"),
                    str(out.with_suffix(".bin")), str(out.with_suffix(".hex"))], check=True)
    nm = subprocess.run([f"{CROSS}nm", str(elf)], capture_output=True, text=True, check=True).stdout
    block = int(re.search(r"^([0-9a-f]+) \w block$", nm, re.M).group(1), 16)
    d = json.loads(out.with_suffix(".json").read_text())
    prog = [tuple(x) for x in d["prog"]]
    regs, mem = random_prog.iss(prog, d["regs"], d["mem"], block)
    return out.with_suffix(".hex"), random_prog.expected_output(regs, mem)


@pytest.mark.parametrize("core", CORES)
@pytest.mark.parametrize("seed", range(1, N_RAND + 1))
def test_random_programs(core, seed):
    use_m = core != "single"
    hexfile, expected = build_random(seed * 10 + use_m, use_m, core)
    r = run(core, hexfile)
    got = r.stdout.split("WAKECHIP_STATS")[0]
    assert r.returncode == 0, r.stdout[-500:]
    assert got == expected, f"seed {seed} on {core}: register/memory mismatch\n" + "\n".join(
        f"  line {i}: got {g} expected {e}" for i, (g, e) in
        enumerate(zip(got.split(), expected.split())) if g != e)
