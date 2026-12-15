"""Make feature files that the simulator loads into RAM (+feat=...).

Layout at byte address 0xC0000:
    word 0       : number of windows
    then windows : 49 x 10 int8 MFCC each, padded to 512 bytes, at 0xC0010 + 512*i

Two inputs are produced, each with the expected integer logits per window
(from the bit-exact Python reference) for the test to compare:
    stream : a 6 s "audio stream" (noise, words, "marvin" twice), windows every 0.25 s
    clips  : 24 individual test-set clips (half "marvin")

    python3 model/make_inputs.py <speech_commands_dir>
"""

import json
import random
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import kws_model as km  # noqa: E402
from features import SR, fix_length, mfcc, read_wav  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "model" / "inputs"   # committed, so CI needs no dataset


def write(name, windows, labels, q, meta):
    OUT.mkdir(parents=True, exist_ok=True)
    blob = bytearray(16 + 512 * len(windows))
    blob[0:4] = len(windows).to_bytes(4, "little")
    expected = []
    for i, w in enumerate(windows):
        xq = km.quantize_input(q, w)
        blob[16 + 512 * i: 16 + 512 * i + 490] = xq.astype(np.int8).tobytes()
        expected.append([int(v) for v in km.int_forward(q, xq)])
    with open(OUT / f"{name}.hex", "w") as f:
        for i in range(0, len(blob), 4):
            f.write(f"{int.from_bytes(blob[i:i + 4], 'little'):08x}\n")
    (OUT / f"{name}.json").write_text(json.dumps(
        {"labels": labels, "logits": expected, **meta}, indent=1))
    print(f"wrote {name}: {len(windows)} windows")


def main(src):
    src = Path(src)
    q = dict(np.load(ROOT / "model" / "wakechip_kws.npz"))
    test = sorted((src / "testing_list.txt").read_text().split())
    rng = random.Random(1)
    marvin = [t for t in test if t.startswith("marvin/")]
    other = [t for t in test if not t.startswith("marvin/") and
             t.split("/")[0] in ("yes", "no", "up", "down", "left", "right", "stop", "go")]
    rng.shuffle(marvin)
    rng.shuffle(other)

    # individual clips
    clips = marvin[:12] + other[:12]
    rng.shuffle(clips)
    write("clips", [mfcc(fix_length(read_wav(src / c))) for c in clips],
          [int(c.startswith("marvin/")) for c in clips], q, {"files": clips})

    # stream: silence/noise, word, marvin, word, word, marvin
    noise = read_wav(sorted((src / "_background_noise_").glob("white_noise.wav"))[0])[:SR] * 0.02
    parts = [noise, fix_length(read_wav(src / other[20])), fix_length(read_wav(src / marvin[20])),
             fix_length(read_wav(src / other[21])), noise, fix_length(read_wav(src / marvin[21]))]
    audio = np.concatenate(parts)
    hop = SR // 4
    starts = range(0, len(audio) - SR + 1, hop)
    windows = [mfcc(audio[s:s + SR]) for s in starts]
    write("stream", windows, [], q,
          {"segments": ["noise", other[20], marvin[20], other[21], "noise", marvin[21]],
           "hop_s": 0.25, "marvin_at_s": [2.0, 5.0]})


if __name__ == "__main__":
    main(sys.argv[1])
