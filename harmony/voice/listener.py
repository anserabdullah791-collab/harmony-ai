"""
Speech input.

The dashboard captures audio in the browser (Web Speech API) and posts the
transcript here, which is the default and most reliable path on macOS.

This module also exposes a helper for optional offline recognition using
`whisper` if the boss installs it — Harmony will use it when available.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

from .. import config


def wake_word_present(text: str) -> bool:
    """True when the transcript contains the configured wake word."""
    if not config.get("require_wake_word", False):
        return True
    word = (config.get("wake_word", "harmony") or "harmony").lower()
    return word in (text or "").lower()


def strip_wake_word(text: str) -> str:
    """Remove the wake word so the command itself is clean."""
    word = (config.get("wake_word", "harmony") or "harmony")
    lowered = (text or "").lower()
    if word in lowered:
        idx = lowered.find(word)
        return (text[:idx] + text[idx + len(word):]).strip(" ,.")
    return (text or "").strip()


def whisper_available() -> bool:
    return shutil.which("whisper") is not None


def transcribe_file(path: str | Path) -> Optional[str]:
    """Optional offline transcription via the `whisper` CLI, when installed."""
    if not whisper_available():
        return None
    source = Path(path)
    if not source.exists():
        return None
    try:
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run(
                ["whisper", str(source), "--output_format", "txt", "--output_dir", tmp],
                capture_output=True, text=True, timeout=600,
            )
            if result.returncode != 0:
                return None
            produced = list(Path(tmp).glob("*.txt"))
            if not produced:
                return None
            return produced[0].read_text(encoding="utf-8", errors="replace").strip()
    except Exception:
        return None
