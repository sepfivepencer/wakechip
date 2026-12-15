"""Build MFCC train/val/test sets from Google Speech Commands v0.02.

Wake word: "marvin". Negatives: 13 other words + 1 s slices of background
noise. Uses the official validation/testing lists.

    python3 model/dataset.py /path/to/speech_commands_v0.02  # -> build/kws_data.npz
"""

import random
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from features import SR, fix_length, mfcc, read_wav  # noqa: E402

WAKE = "marvin"
OTHERS = ["yes", "no", "up", "down", "left", "right", "on", "off", "stop", "go",
          "house", "bird", "sheila"]
ROOT = Path(__file__).resolve().parents[1]


def main(src):
    src = Path(src)
    rng = random.Random(0)
    val = set((src / "validation_list.txt").read_text().split())
    test = set((src / "testing_list.txt").read_text().split())
    split_items = {"train": [], "val": [], "test": []}
    for word in [WAKE] + OTHERS:
        files = sorted((src / word).glob("*.wav"))
        if word != WAKE:  # keep negatives ~3x the wake word overall
            rng.shuffle(files)
            files = files[:500]
        for f in files:
            rel = f"{word}/{f.name}"
            s = "val" if rel in val else "test" if rel in test else "train"
            split_items[s].append((f, int(word == WAKE)))
    # background noise slices: negatives with no speech
    noise = []
    for f in sorted((src / "_background_noise_").glob("*.wav")):
        x = read_wav(f)
        for i in range(0, len(x) - SR, SR // 2):
            noise.append(x[i:i + SR])
    rng.shuffle(noise)
    n_noise = {"train": 600, "val": 80, "test": 80}

    out = {}
    for s, items in split_items.items():
        X, y = [], []
        for f, label in items:
            X.append(mfcc(fix_length(read_wav(f))))
            y.append(label)
        for _ in range(n_noise[s]):
            X.append(mfcc(noise.pop() * rng.uniform(0.1, 1.0)))
            y.append(0)
        out[f"X_{s}"] = np.stack(X)
        out[f"y_{s}"] = np.array(y, dtype=np.int64)
        print(f"{s}: {len(y)} clips, {int(np.sum(y))} '{WAKE}'")
    dst = ROOT / "build" / "kws_data.npz"
    dst.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(dst, **out)
    print("wrote", dst)


if __name__ == "__main__":
    main(sys.argv[1])
