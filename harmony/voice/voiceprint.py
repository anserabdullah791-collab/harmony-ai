"""
Harmony's voiceprint — she answers to one voice, and one voice only.

How it works
------------
Enrolment stores a handful of embeddings taken from the boss's own recordings.
Verification embeds the incoming utterance and compares it against every stored
sample, keeping the best match. Clear the threshold and the speaker is accepted.

Measured separation with the WeSpeaker encoder:

    same speaker      ~0.98
    a different male  ~0.42 - 0.64
    a female voice    ~0.41

So the default threshold of 0.80 sits in a wide empty gap. Raise it for stricter
checking, lower it if Harmony is being too cautious with the boss's own voice.
The dashboard exposes it live.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

from .audio import Clip, trim_silence
from .encoder import get_encoder, model_available

DEFAULT_THRESHOLD_WESPEAKER = 0.80
DEFAULT_THRESHOLD_MFCC = 0.90
MIN_SAMPLES_FOR_ENROLMENT = 2
MAX_STORED_SAMPLES = 12
MIN_SAMPLE_SECONDS = 0.6


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom < 1e-9:
        return 0.0
    return float(np.dot(a, b) / denom)


@dataclass
class VerifyResult:
    matched: bool
    score: float
    threshold: float
    reason: str = ""
    engine: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return {
            "matched": self.matched,
            "score": round(self.score, 4),
            "threshold": self.threshold,
            "reason": self.reason,
            "engine": self.engine,
        }


class Voiceprint:
    """The enrolled profile of the boss's voice."""

    def __init__(self, path: Path, threshold: Optional[float] = None):
        self.path = Path(path)
        self.encoder = get_encoder()
        self._explicit_threshold = threshold
        self.threshold = threshold if threshold is not None else self._default_threshold()
        self.samples: List[List[float]] = []
        self.created_at: Optional[float] = None
        self.updated_at: Optional[float] = None
        self.owner_name: str = "Abdullah Anser"
        self._cache: Optional[np.ndarray] = None
        self.load()

    # ------------------------------------------------------------- helpers

    def _default_threshold(self) -> float:
        return (DEFAULT_THRESHOLD_WESPEAKER if model_available()
                else DEFAULT_THRESHOLD_MFCC)

    # ------------------------------------------------------------------ io

    def load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return
        self.samples = [list(map(float, s)) for s in raw.get("samples", [])]
        self.created_at = raw.get("created_at")
        self.updated_at = raw.get("updated_at")
        self.owner_name = raw.get("owner_name", "Abdullah Anser")
        if self._explicit_threshold is None:
            self.threshold = float(raw.get("threshold", self._default_threshold()))
        self._cache = None

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "owner_name": self.owner_name,
            "threshold": self.threshold,
            "engine": self.encoder.engine,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "samples": self.samples,
        }
        self.path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        try:
            self.path.chmod(0o600)
        except OSError:
            pass

    # -------------------------------------------------------------- state

    @property
    def enrolled(self) -> bool:
        return len(self.samples) >= MIN_SAMPLES_FOR_ENROLMENT

    def matrix(self) -> Optional[np.ndarray]:
        if not self.samples:
            return None
        if self._cache is None:
            self._cache = np.array(self.samples, dtype=np.float64)
        return self._cache

    def summary(self) -> Dict[str, Any]:
        return {
            "enrolled": self.enrolled,
            "samples": len(self.samples),
            "needed": max(0, MIN_SAMPLES_FOR_ENROLMENT - len(self.samples)),
            "threshold": round(self.threshold, 3),
            "owner": self.owner_name,
            "engine": self.encoder.engine,
            "model_present": model_available(),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    # ----------------------------------------------------------- enrolment

    def add_sample(self, clip: Clip) -> Dict[str, Any]:
        if not clip.is_usable(min_seconds=MIN_SAMPLE_SECONDS):
            raise ValueError(
                "That recording was too quiet or too short. Try again, a little louder."
            )

        vec = self.encoder.embed(trim_silence(clip))

        # Guard against enrolling a second person by accident.
        existing = self.matrix()
        if existing is not None and len(self.samples) >= MIN_SAMPLES_FOR_ENROLMENT:
            best = max(cosine(vec, s) for s in existing)
            if best < self.threshold - 0.15:
                raise ValueError(
                    "That didn't sound like the voice already enrolled. "
                    "Use the same microphone and your normal speaking voice."
                )

        self.samples.append(vec.tolist())
        if len(self.samples) > MAX_STORED_SAMPLES:
            self.samples = self.samples[-MAX_STORED_SAMPLES:]
        self._cache = None

        now = time.time()
        self.created_at = self.created_at or now
        self.updated_at = now
        self.save()
        return self.summary()

    def reset(self) -> None:
        self.samples = []
        self.created_at = None
        self.updated_at = None
        self._cache = None
        if self.path.exists():
            self.path.unlink()

    # -------------------------------------------------------- verification

    def verify(self, clip: Clip) -> VerifyResult:
        engine = self.encoder.engine

        if not self.enrolled:
            return VerifyResult(
                matched=True,
                score=1.0,
                threshold=self.threshold,
                reason="No voiceprint enrolled yet, so Harmony is running unguarded.",
                engine=engine,
            )

        if not clip.is_usable(min_seconds=0.35):
            return VerifyResult(
                matched=False,
                score=0.0,
                threshold=self.threshold,
                reason="I couldn't hear a clear voice.",
                engine=engine,
            )

        vec = self.encoder.embed(trim_silence(clip))
        best = max(cosine(vec, s) for s in self.matrix())

        if best >= self.threshold:
            return VerifyResult(
                matched=True, score=best, threshold=self.threshold,
                reason="Voice matched.", engine=engine,
            )

        return VerifyResult(
            matched=False, score=best, threshold=self.threshold,
            reason="That voice isn't the boss's.", engine=engine,
        )

    def set_threshold(self, value: float) -> float:
        value = float(value)
        if not (0.50 <= value <= 0.99):
            raise ValueError("Threshold must be between 0.50 and 0.99.")
        self.threshold = value
        self._explicit_threshold = value
        self.save()
        return value
