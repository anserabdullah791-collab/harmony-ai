"""
Wake word handling.

Two modes:

  passive   : the browser always listens; Harmony ignores anything that does
              not contain the wake word when require_wake_word is on.
  push-to-talk : the boss holds the mic button, no wake word needed.
"""

from __future__ import annotations

from .. import config
from .listener import strip_wake_word, wake_word_present


def should_handle(transcript: str) -> bool:
    return wake_word_present(transcript)


def prepare(transcript: str) -> str:
    return strip_wake_word(transcript)


def describe() -> dict:
    return {
        "wake_word": config.get("wake_word", "harmony"),
        "require_wake_word": bool(config.get("require_wake_word", False)),
        "voice_only": bool(config.get("voice_only", True)),
    }
