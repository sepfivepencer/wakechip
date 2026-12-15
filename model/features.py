"""MFCC features for the wake-word model, in plain NumPy.

1 s of 16 kHz audio -> 49 frames x 10 MFCC (30 ms window, 20 ms hop),
the "Hello Edge" (Zhang et al., 2017) front end. This runs on the host;
the chip receives the int8 features.
"""

import wave

import numpy as np

SR = 16000
WIN = 480       # 30 ms
HOP = 320       # 20 ms
NFFT = 512
NMEL = 40
NMFCC = 10
FRAMES = 49     # (16000 - 480) // 320 + 1


def read_wav(path):
    with wave.open(str(path), "rb") as w:
        assert w.getframerate() == SR and w.getsampwidth() == 2
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768.0
    return x


def fix_length(x, n=SR):
    return np.pad(x, (0, max(0, n - len(x))))[:n]


def _mel_filterbank():
    def hz2mel(f):
        return 2595.0 * np.log10(1.0 + f / 700.0)

    def mel2hz(m):
        return 700.0 * (10 ** (m / 2595.0) - 1.0)

    mels = np.linspace(hz2mel(20.0), hz2mel(4000.0), NMEL + 2)
    bins = np.floor((NFFT + 1) * mel2hz(mels) / SR).astype(int)
    fb = np.zeros((NMEL, NFFT // 2 + 1), dtype=np.float32)
    for i in range(NMEL):
        lo, c, hi = bins[i], bins[i + 1], bins[i + 2]
        for k in range(lo, c):
            fb[i, k] = (k - lo) / max(c - lo, 1)
        for k in range(c, hi):
            fb[i, k] = (hi - k) / max(hi - c, 1)
    return fb


def _dct_matrix():
    n = np.arange(NMEL)
    k = np.arange(NMFCC)[:, None]
    d = np.cos(np.pi / NMEL * (n + 0.5) * k) * np.sqrt(2.0 / NMEL)
    d[0] /= np.sqrt(2.0)
    return d.astype(np.float32)


FB = _mel_filterbank()
DCT = _dct_matrix()
HANN = np.hanning(WIN).astype(np.float32)


def mfcc(x):
    """x: float audio of exactly 1 s -> (49, 10) float32."""
    idx = np.arange(WIN)[None, :] + HOP * np.arange(FRAMES)[:, None]
    frames = x[idx] * HANN
    spec = np.abs(np.fft.rfft(frames, NFFT)) ** 2
    logmel = np.log(spec @ FB.T + 1e-6)
    return (logmel @ DCT.T).astype(np.float32)
