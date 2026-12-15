"""Train, quantize and export the stand-in wake-word model.

    python3 model/dataset.py <speech_commands_dir>   # once
    python3 model/train.py                           # -> model/wakechip_kws.npz

The export (model/wakechip_kws.npz) is the interface to the chip. To run a
different model (for example one exported from TinyTorch), write the same
keys; see model/README.md.
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import kws_model as km  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def adam(p, g, st, lr, t, b1=0.9, b2=0.999):
    for k in p:
        st.setdefault(k, [np.zeros_like(p[k]), np.zeros_like(p[k])])
        m, v = st[k]
        m[:] = b1 * m + (1 - b1) * g[k]
        v[:] = b2 * v + (1 - b2) * g[k] ** 2
        p[k] -= lr * (m / (1 - b1 ** t)) / (np.sqrt(v / (1 - b2 ** t)) + 1e-8)


def shift_time(x, rng, max_shift=5):
    out = np.empty_like(x)
    for i in range(len(x)):
        s = rng.integers(-max_shift, max_shift + 1)
        out[i] = np.roll(x[i], s, axis=0)
        if s > 0:
            out[i, :s] = x[i, :1]
        elif s < 0:
            out[i, s:] = x[i, -1:]
    return out


def accuracy(pred, y):
    tp = np.sum((pred == 1) & (y == 1))
    fp = np.sum((pred == 1) & (y == 0))
    fn = np.sum((pred == 0) & (y == 1))
    return dict(acc=float(np.mean(pred == y)), recall=float(tp / max(tp + fn, 1)),
                false_alarm=float(fp / max(np.sum(y == 0), 1)))


def main():
    d = np.load(ROOT / "build" / "kws_data.npz")
    Xtr, ytr = d["X_train"], d["y_train"]
    mean, std = Xtr.mean(axis=(0, 1)), Xtr.std(axis=(0, 1)) + 1e-6
    norm = lambda x: (x - mean) / std  # noqa: E731
    rng = np.random.default_rng(0)
    p = km.init_params(rng)
    st, t = {}, 0
    epochs, bs = 40, 64
    for ep in range(epochs):
        lr = 3e-3 * (0.5 * (1 + np.cos(np.pi * ep / epochs)))
        order = rng.permutation(len(ytr))
        losses = []
        for i in range(0, len(order), bs):
            idx = order[i:i + bs]
            xb = norm(shift_time(Xtr[idx], rng))
            loss, g = km.loss_and_grads(p, xb, ytr[idx])
            t += 1
            adam(p, g, st, lr, t)
            losses.append(loss)
        if ep % 5 == 4 or ep == epochs - 1:
            val = accuracy(km.forward(p, norm(d["X_val"])).argmax(1), d["y_val"])
            print(f"epoch {ep + 1:2d} loss {np.mean(losses):.4f} val {val}")

    float_test = accuracy(km.forward(p, norm(d["X_test"])).argmax(1), d["y_test"])
    q = km.quantize(p, Xtr[:2000], mean, std)
    preds = np.array([int(np.argmax(km.int_forward(q, km.quantize_input(q, x))))
                      for x in d["X_test"]])
    int_test = accuracy(preds, d["y_test"])
    print("test float32:", float_test)
    print("test int8   :", int_test)
    out = ROOT / "model" / "wakechip_kws.npz"
    np.savez(out, **{k: np.asarray(v) for k, v in q.items()},
             float_test_acc=float_test["acc"], int8_test_acc=int_test["acc"],
             int8_test_recall=int_test["recall"], int8_test_false_alarm=int_test["false_alarm"])
    print("wrote", out)


if __name__ == "__main__":
    main()
