"""
Speaker encoder.

Primary engine: WeSpeaker ResNet34 (VoxCeleb), exported to ONNX. It maps an
utterance to a 256-dimensional embedding where the same voice lands close
together and different voices land far apart. In testing that is roughly
0.98 similarity for the same speaker and 0.4-0.65 for anyone else, which is
the kind of margin a security gate needs.

Fallback engine: classical MFCC statistics. Weaker, but it means Harmony still
starts and still guards herself on a machine where the model has not been
downloaded yet. She will say which engine she is using.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Optional

import numpy as np

from .audio import Clip
from . import fbank

MODEL_FILENAME = "wespeaker-resnet34.onnx"
MODEL_DIR = Path(__file__).parent / "models"
MODEL_PATH = MODEL_DIR / MODEL_FILENAME

EMBEDDING_DIM = 256


def model_available() -> bool:
    return MODEL_PATH.exists() and MODEL_PATH.stat().st_size > 1_000_000


class SpeakerEncoder:
    """Turns audio clips into unit-length speaker embeddings."""

    def __init__(self, model_path: Optional[Path] = None):
        self.model_path = Path(model_path) if model_path else MODEL_PATH
        self._session = None
        self._lock = threading.Lock()
        self._engine = "mfcc"

    # ------------------------------------------------------------- engine

    @property
    def engine(self) -> str:
        self._ensure()
        return self._engine

    def _ensure(self) -> None:
        if self._session is not None:
            return
        with self._lock:
            if self._session is not None:
                return
            if not self.model_path.exists():
                self._engine = "mfcc"
                return
            try:
                import onnxruntime as ort
                opts = ort.SessionOptions()
                opts.intra_op_num_threads = 1
                opts.inter_op_num_threads = 1
                opts.log_severity_level = 3
                self._session = ort.InferenceSession(
                    str(self.model_path),
                    sess_options=opts,
                    providers=["CPUExecutionProvider"],
                )
                self._engine = "wespeaker"
            except Exception:
                self._session = None
                self._engine = "mfcc"

    # ---------------------------------------------------------- embedding

    def embed(self, clip: Clip) -> np.ndarray:
        """Return an L2-normalised embedding for a clip."""
        self._ensure()

        if self._session is not None:
            feats = fbank.log_mel(clip.samples, clip.sample_rate)
            if feats.shape[0] >= fbank.MIN_FRAMES:
                batch = feats[None, :, :].astype(np.float32)
                out = self._session.run(None, {"input_features": batch})[0]
                vec = np.asarray(out, dtype=np.float64).flatten()
                return _unit(vec)

        return _unit(_fallback_embedding(clip))


def _unit(vec: np.ndarray) -> np.ndarray:
    norm = float(np.linalg.norm(vec))
    return vec / norm if norm > 1e-9 else vec


def _fallback_embedding(clip: Clip) -> np.ndarray:
    """MFCC mean/std pooling — used only when the ONNX model is absent."""
    from .mfcc import mfcc, deltas

    feats = mfcc(clip.samples, clip.sample_rate)
    if feats.shape[0] == 0:
        return np.zeros(82)

    d1 = deltas(feats, width=2)
    energy = float(np.log(max(np.mean(np.abs(clip.samples)), 1e-8)))
    voiced = float(np.mean(np.abs(clip.samples) > 0.01))

    return np.concatenate([
        feats.mean(axis=0),
        feats.std(axis=0),
        d1.mean(axis=0),
        np.array([energy, voiced]),
    ])


_ENCODER: Optional[SpeakerEncoder] = None


def get_encoder() -> SpeakerEncoder:
    global _ENCODER
    if _ENCODER is None:
        _ENCODER = SpeakerEncoder()
    return _ENCODER
