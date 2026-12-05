"""
Audio helpers for Harmony.

The dashboard records speech in the browser and encodes it as 16-bit PCM WAV
before upload, so decoding on the server is a plain `wave` read with no ffmpeg
and no native audio libraries. That keeps Harmony portable on any MacBook.
"""

from __future__ import annotations

import io
import wave
from dataclasses import dataclass

import numpy as np


class AudioError(ValueError):
    """Raised when uploaded audio cannot be understood."""


@dataclass
class Clip:
    samples: np.ndarray   # mono float64 in [-1, 1]
    sample_rate: int
    duration: float       # seconds

    def is_usable(self, min_seconds: float = 0.4, min_rms: float = 0.004) -> bool:
        if self.duration < min_seconds:
            return False
        if self.samples.size == 0:
            return False
        return float(np.sqrt(np.mean(self.samples ** 2))) >= min_rms


def decode_wav(data: bytes) -> Clip:
    """Decode WAV bytes into a mono float Clip."""
    if not data:
        raise AudioError("Empty audio payload.")

    try:
        with wave.open(io.BytesIO(data), "rb") as wf:
            channels = wf.getnchannels()
            width = wf.getsampwidth()
            rate = wf.getframerate()
            frames = wf.readframes(wf.getnframes())
    except (wave.Error, EOFError) as exc:
        raise AudioError(
            "Could not read the audio. Harmony expects 16-bit PCM WAV from the dashboard."
        ) from exc

    if width != 2:
        raise AudioError(f"Expected 16-bit audio, got {width * 8}-bit.")

    pcm = np.frombuffer(frames, dtype="<i2").astype(np.float64) / 32768.0

    if channels > 1:
        pcm = pcm.reshape(-1, channels).mean(axis=1)

    if rate <= 0:
        raise AudioError("Audio has an invalid sample rate.")

    return Clip(samples=pcm, sample_rate=rate, duration=pcm.size / float(rate))


def trim_silence(clip: Clip, threshold_ratio: float = 0.06) -> Clip:
    """Strip leading and trailing near-silence so features focus on speech."""
    x = clip.samples
    if x.size == 0:
        return clip
    peak = float(np.max(np.abs(x))) or 1.0
    mask = np.abs(x) > peak * threshold_ratio
    if not mask.any():
        return clip
    start = int(np.argmax(mask))
    end = len(mask) - int(np.argmax(mask[::-1]))
    trimmed = x[start:end]
    return Clip(samples=trimmed, sample_rate=clip.sample_rate,
                duration=trimmed.size / float(clip.sample_rate))
