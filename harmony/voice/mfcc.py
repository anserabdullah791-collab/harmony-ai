"""
Minimal MFCC front-end in pure numpy.

Harmony needs a compact, dependency-light way to turn a spoken utterance into a
numeric fingerprint. MFCCs are the classic tool for that: they describe the
spectral envelope of speech, which is shaped mostly by the speaker's vocal tract
rather than by the words being said.

Deliberately no librosa, no torch. Just numpy.
"""

from __future__ import annotations

import numpy as np

SAMPLE_RATE = 16000
FRAME_LEN = 400      # 25 ms at 16 kHz
FRAME_HOP = 160      # 10 ms
N_FFT = 512
N_MELS = 40
N_MFCC = 20
PRE_EMPHASIS = 0.97
FMIN = 20.0
FMAX = 8000.0


def resample(signal: np.ndarray, orig_sr: int, target_sr: int = SAMPLE_RATE) -> np.ndarray:
    """Linear resampling. Good enough for speaker features."""
    if orig_sr == target_sr or signal.size == 0:
        return signal.astype(np.float64)
    duration = signal.shape[0] / float(orig_sr)
    target_len = max(1, int(round(duration * target_sr)))
    src_idx = np.linspace(0.0, 1.0, num=signal.shape[0], endpoint=False)
    dst_idx = np.linspace(0.0, 1.0, num=target_len, endpoint=False)
    return np.interp(dst_idx, src_idx, signal).astype(np.float64)


def _hz_to_mel(hz):
    return 2595.0 * np.log10(1.0 + np.asarray(hz, dtype=np.float64) / 700.0)


def _mel_to_hz(mel):
    return 700.0 * (10.0 ** (np.asarray(mel, dtype=np.float64) / 2595.0) - 1.0)


def _mel_filterbank(n_mels: int = N_MELS, n_fft: int = N_FFT,
                    sr: int = SAMPLE_RATE, fmin: float = FMIN,
                    fmax: float = FMAX) -> np.ndarray:
    """Triangular mel filters as a (n_mels, n_fft//2 + 1) matrix."""
    n_bins = n_fft // 2 + 1
    mel_pts = np.linspace(_hz_to_mel(fmin), _hz_to_mel(fmax), n_mels + 2)
    hz_pts = _mel_to_hz(mel_pts)
    bin_pts = np.floor((n_fft + 1) * hz_pts / sr).astype(int)
    bin_pts = np.clip(bin_pts, 0, n_bins - 1)

    fb = np.zeros((n_mels, n_bins), dtype=np.float64)
    for m in range(1, n_mels + 1):
        left, centre, right = bin_pts[m - 1], bin_pts[m], bin_pts[m + 1]
        if centre == left:
            centre = min(left + 1, n_bins - 1)
        if right == centre:
            right = min(centre + 1, n_bins - 1)
        for k in range(left, centre):
            fb[m - 1, k] = (k - left) / float(centre - left)
        for k in range(centre, right):
            fb[m - 1, k] = (right - k) / float(right - centre)
    return fb


_FB = _mel_filterbank()


def _dct_matrix(n_out: int, n_in: int) -> np.ndarray:
    """Orthonormal DCT-II matrix."""
    k = np.arange(n_out)[:, None]
    n = np.arange(n_in)[None, :]
    mat = np.cos(np.pi * k * (2 * n + 1) / (2.0 * n_in))
    mat *= np.sqrt(2.0 / n_in)
    mat[0, :] *= np.sqrt(0.5)
    return mat


_DCT = _dct_matrix(N_MFCC, N_MELS)


def mfcc(signal: np.ndarray, sr: int = SAMPLE_RATE) -> np.ndarray:
    """Return an (frames, N_MFCC) MFCC matrix for a mono float signal."""
    x = np.asarray(signal, dtype=np.float64).flatten()
    if x.size == 0:
        return np.zeros((0, N_MFCC))

    x = resample(x, sr, SAMPLE_RATE)

    # Silence gate: drop near-silent head/tail so pauses don't dominate.
    peak = np.max(np.abs(x)) or 1.0
    loud = np.abs(x) > peak * 0.05
    if loud.any():
        first, last = np.argmax(loud), len(loud) - np.argmax(loud[::-1])
        x = x[first:last]

    # Pre-emphasis lifts the higher frequencies that carry consonant detail.
    x = np.append(x[0], x[1:] - PRE_EMPHASIS * x[:-1])

    if x.size < FRAME_LEN:
        x = np.pad(x, (0, FRAME_LEN - x.size))

    n_frames = 1 + (x.size - FRAME_LEN) // FRAME_HOP
    idx = np.arange(FRAME_LEN)[None, :] + FRAME_HOP * np.arange(n_frames)[:, None]
    frames = x[idx]

    # Hamming window
    frames = frames * np.hamming(FRAME_LEN)[None, :]

    spectrum = np.fft.rfft(frames, n=N_FFT)
    power = (np.abs(spectrum) ** 2) / N_FFT

    mel_energy = power @ _FB.T
    mel_energy = np.maximum(mel_energy, 1e-10)
    log_mel = np.log(mel_energy)

    return log_mel @ _DCT.T


def deltas(feats: np.ndarray, width: int = 2) -> np.ndarray:
    """Standard regression deltas across time."""
    if feats.shape[0] < 2 * width + 1:
        return np.zeros_like(feats)
    padded = np.pad(feats, ((width, width), (0, 0)), mode="edge")
    denom = 2.0 * sum(i * i for i in range(1, width + 1))
    out = np.zeros_like(feats)
    for t in range(feats.shape[0]):
        acc = np.zeros(feats.shape[1])
        for i in range(1, width + 1):
            acc += i * (padded[t + width + i] - padded[t + width - i])
        out[t] = acc / denom
    return out
