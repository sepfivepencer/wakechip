"""The WakeChip wake-word model: float training (NumPy only), int8
post-training quantization, and the bit-exact integer reference.

Network (input 49 frames x 10 MFCC):
    conv1d k3 s2  10 -> 32, ReLU    (24 x 32)
    conv1d k3 s2  32 -> 32, ReLU    (11 x 32)
    conv1d k3 s2  32 -> 32, ReLU    ( 5 x 32)
    global average pool over time    (32)
    dense 32 -> 2                    (logits: [not-wake, wake])

Every conv is a matrix multiply: "im2col" for a k=3, stride=2 conv just takes
3 consecutive frames (3*C contiguous int8 values) as one row of A. In memory
the input is [T][C] row-major, so row t of A starts at frame 2t, and the
NPU's A_STRIDE = 2*C bytes. No copying needed (layer 1 pads K 30 -> 32).
"""

import numpy as np

T_IN, C_IN = 49, 10
CONVS = [(10, 32), (32, 32), (32, 32)]
N_CLASSES = 2


def conv_out_len(t):
    return (t - 3) // 2 + 1


def im2col(x):
    """x: (B, T, C) -> (B, T_out, 3C), frame-major (matches memory order)."""
    t_out = conv_out_len(x.shape[1])
    idx = 2 * np.arange(t_out)
    return np.concatenate([x[:, idx + k, :] for k in range(3)], axis=2)


def col2im(dcols, t_in, c):
    dx = np.zeros((dcols.shape[0], t_in, c), dtype=dcols.dtype)
    idx = 2 * np.arange(dcols.shape[1])
    for k in range(3):
        np.add.at(dx, (slice(None), idx + k), dcols[:, :, k * c:(k + 1) * c])
    return dx


# ----------------------------------------------------------------- float model
def init_params(rng):
    p = {}
    for i, (ci, co) in enumerate(CONVS):
        p[f"W{i}"] = rng.normal(0, np.sqrt(2.0 / (3 * ci)), (3 * ci, co)).astype(np.float32)
        p[f"b{i}"] = np.zeros(co, dtype=np.float32)
    p["Wfc"] = rng.normal(0, np.sqrt(1.0 / 32), (32, N_CLASSES)).astype(np.float32)
    p["bfc"] = np.zeros(N_CLASSES, dtype=np.float32)
    return p


def forward(p, x, keep=False):
    cache = []
    h = x
    for i in range(len(CONVS)):
        cols = im2col(h)
        z = cols @ p[f"W{i}"] + p[f"b{i}"]
        cache.append((h.shape, cols, z))
        h = np.maximum(z, 0)
    g = h.mean(axis=1)
    logits = g @ p["Wfc"] + p["bfc"]
    return (logits, cache, h, g) if keep else logits


def loss_and_grads(p, x, y, pos_weight=1.5):
    logits, cache, h, g = forward(p, x, keep=True)
    z = logits - logits.max(axis=1, keepdims=True)
    prob = np.exp(z) / np.exp(z).sum(axis=1, keepdims=True)
    w = np.where(y == 1, pos_weight, 1.0)
    loss = -(w * np.log(prob[np.arange(len(y)), y] + 1e-9)).mean()
    d = prob.copy()
    d[np.arange(len(y)), y] -= 1
    d *= w[:, None] / len(y)
    grads = {"Wfc": g.T @ d, "bfc": d.sum(0)}
    dg = d @ p["Wfc"].T
    dh = np.repeat(dg[:, None, :], h.shape[1], axis=1) / h.shape[1]
    for i in reversed(range(len(CONVS))):
        shape, cols, z = cache[i]
        dz = dh * (z > 0)
        grads[f"W{i}"] = np.einsum("btk,btn->kn", cols, dz)
        grads[f"b{i}"] = dz.sum(axis=(0, 1))
        if i > 0:
            dh = col2im(dz @ p[f"W{i}"].T, shape[1], shape[2])
    return loss, grads


# ------------------------------------------------------------- quantization
def requant(v, mult, shift, relu):
    """Exactly npu_requant.sv: int32 -> int8 with rounding and saturation."""
    p = np.asarray(v, dtype=np.int64) * np.int64(mult)
    if shift:
        p = (p + (np.int64(1) << np.int64(shift - 1))) >> np.int64(shift)
    if relu:
        p = np.maximum(p, 0)
    return np.clip(p, -128, 127).astype(np.int64)


def to_mult_shift(m):
    """Real scale m (0 < m < 1) -> (mult, shift) with mult < 2^31."""
    shift = 0
    while m * (1 << (shift + 1)) < (1 << 31) - 1 and shift < 62:
        shift += 1
    return int(round(m * (1 << shift))), shift


def quantize(p, x_cal, mean, std):
    """Symmetric per-tensor int8 post-training quantization."""
    xn = (x_cal - mean) / std
    s_x = np.percentile(np.abs(xn), 99.9) / 127.0
    q = {"mean": mean, "std": std, "s_x": np.float64(s_x)}
    h = xn
    s_in = s_x
    for i in range(len(CONVS)):
        W = p[f"W{i}"]
        s_w = np.abs(W).max() / 127.0
        z = np.maximum(im2col(h) @ W + p[f"b{i}"], 0)
        s_out = np.percentile(z, 99.99) / 127.0
        q[f"W{i}"] = np.clip(np.round(W / s_w), -127, 127).astype(np.int8)
        q[f"b{i}"] = np.round(p[f"b{i}"] / (s_in * s_w)).astype(np.int32)
        q[f"mult{i}"], q[f"shift{i}"] = to_mult_shift(s_in * s_w / s_out)
        h, s_in = z, s_out
    t3 = h.shape[1]
    g = h.mean(axis=1)
    s_g = np.percentile(g, 99.99) / 127.0
    q["mult_gap"], q["shift_gap"] = to_mult_shift(s_in / (t3 * s_g))
    s_w = np.abs(p["Wfc"]).max() / 127.0
    q["Wfc"] = np.clip(np.round(p["Wfc"] / s_w), -127, 127).astype(np.int8)
    q["bfc"] = np.round(p["bfc"] / (s_g * s_w)).astype(np.int32)
    return q


def quantize_input(q, x):
    xn = (x - q["mean"]) / q["std"]
    return np.clip(np.round(xn / q["s_x"]), -128, 127).astype(np.int8)


def int_forward(q, xq, trace=None):
    """Integer reference: bit-exact with the C program on CPU and on the NPU.
    xq: (49, 10) int8 -> int32 logits (2,)."""
    h = xq.astype(np.int64)[None]
    for i in range(len(CONVS)):
        acc = im2col(h)[0] @ q[f"W{i}"].astype(np.int64) + q[f"b{i}"].astype(np.int64)
        h = requant(acc, q[f"mult{i}"], q[f"shift{i}"], relu=True)[None]
        if trace is not None:
            trace.append(h[0].copy())
    s = h[0].sum(axis=0)
    g = requant(s, q["mult_gap"], q["shift_gap"], relu=False)
    if trace is not None:
        trace.append(g.copy())
    return g @ q["Wfc"].astype(np.int64) + q["bfc"].astype(np.int64)
