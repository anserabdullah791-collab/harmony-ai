"""
Kaldi-style log-mel filterbank features for the WeSpeaker encoder.

Matches the preprocessor config shipped with
`onnx-community/wespeaker-voxceleb-resnet34-LM`:

    16 kHz, 25 ms frames, 10 ms shift, Hamming window,
    80 mel bins, 20 Hz to Nyquist, snip_edges=True, no dither.

Pure numpy so Harmony needs no audio toolchain.
"""

from __future__ import annotations

import numpy as np

SAMPLE_RATE = 16000
FRAME_LENGTH = 400     # 25 ms
FRAME_SHIFT = 160      # 10 ms
N_FFT = 512
N_MELS = 80
LOW_FREQ = 20.0
HIGH_FREQ = SAMPLE_RATE / 2.0
MIN_FRAMES = 9


def _hz_to_mel(hz: float) -> float:
    return 1127.0 * np.log(1.0 + hz / 700.0)


def _mel_to_hz(mel: float) -> float:
    return 700.0 * (np.exp(mel / 1127.0) - 1.0)


def _build_filterbank() -> np.ndarray:
    n_bins = N_FFT // 2 + 1
    mel_pts = np.linspace(_hz_to_mel(LOW_FREQ), _hz_to_mel(HIGH_FREQ), N_MELS + 2)
    hz_pts = _mel_to_hz(mel_pts)
    bin_pts = np.floor((N_FFT + 1) * hz_pts / SAMPLE_RATE).astype(int)
    bin_pts = np.clip(bin_pts, 0, n_bins - 1)

    fb = np.zeros((N_MELS, n_bins), dtype=np.float64)
    for m in range(1, N_MELS + 1):
        left, centre, right = bin_pts[m - 1], bin_pts[m], bin_pts[m + 1]
        if centre <= left:
            centre = min(left + 1, n_bins - 1)
        if right <= centre:
            right = min(centre + 1, n_bins - 1)
        for k in range(left, centre):
            fb[m - 1, k] = (k - left) / float(centre - left)
        for k in range(centre, right):
            fb[m - 1, k] = (right - k) / float(right - centre)
    return fb


_FILTERBANK = _build_filterbank()
_WINDOW = np.hamming(FRAME_LENGTH)


def log_mel(samples: np.ndarray, sample_rate: int = SAMPLE_RATE) -> np.ndarray:
    """Return (frames, 80) log-mel features."""
    x = np.asarray(samples, dtype=np.float64).flatten()
    if sample_rate != SAMPLE_RATE:
        from .mfcc import resample
        x = resample(x, sample_rate, SAMPLE_RATE)

    if x.size == 0:
        return np.zeros((0, N_MELS))

    x = x - x.mean()

    if x.size < FRAME_LENGTH:
        return np.zeros((0, N_MELS))

    n_frames = 1 + (x.size - FRAME_LENGTH) // FRAME_SHIFT   # snip_edges
    if n_frames < MIN_FRAMES:
        return np.zeros((0, N_MELS))

    idx = np.arange(FRAME_LENGTH)[None, :] + FRAME_SHIFT * np.arange(n_frames)[:, None]
    frames = x[idx] * _WINDOW[None, :]

    spectrum = np.fft.rfft(frames, n=N_FFT)
    power = np.abs(spectrum) ** 2

    mel = power @ _FILTERBANK.T
    return np.log(np.maximum(mel, 1e-10))
