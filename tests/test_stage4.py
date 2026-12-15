"""Stage 4: full wake-word inference on the SoC in Verilator.

Both builds (CPU-only and NPU) must print exactly the logits of the Python
integer reference for every window, and the stream must wake the chip twice.

    make sw sims && pytest tests/test_stage4.py
"""

import json
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SIM = ROOT / "build" / "sim_soc" / "Vtb_soc"
INPUTS = ROOT / "model" / "inputs"


def run(backend, inp):
    if not SIM.exists():
        pytest.skip("SoC sim not built (make sims)")
    r = subprocess.run([str(SIM), f"+hex={ROOT}/build/sw/kws_{backend}-rv32im.hex",
                        f"+feat={INPUTS}/{inp}.hex", "+quiet"],
                       capture_output=True, text=True, timeout=1200)
    assert r.returncode == 0, r.stdout[-2000:]
    return r.stdout


@pytest.mark.parametrize("backend", ["cpu", "npu"])
@pytest.mark.parametrize("inp", ["stream", "clips"])
def test_kws(backend, inp):
    out = run(backend, inp)
    exp = json.loads((INPUTS / f"{inp}.json").read_text())
    got = [[int(a), int(b)] for a, b in re.findall(r"logits (-?\d+) (-?\d+)", out)]
    assert got == exp["logits"], "logits differ from the Python integer reference"
    wakes = int(re.search(r"WAKE_COUNT (\d+)", out).group(1))
    if inp == "stream":
        assert wakes == 2, f"expected 2 wake events in the stream, got {wakes}"
    else:
        pred = [int(b > a) for a, b in got]
        correct = sum(p == y for p, y in zip(pred, exp["labels"]))
        print(f"{backend}: {correct}/{len(pred)} clips correct")
        assert correct >= 0.85 * len(pred)
