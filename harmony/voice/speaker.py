"""
Speech output.

Primary path: macOS `say` — native, instant, no dependencies.
Fallback: the browser speaks instead (the dashboard handles that itself).
"""

from __future__ import annotations

import platform
import shutil
import subprocess
import threading
from typing import List

from .. import config

_lock = threading.Lock()


def available_voices() -> List[str]:
    """List installed macOS voices."""
    if platform.system() != "Darwin" or not shutil.which("say"):
        return []
    try:
        out = subprocess.run(
            ["say", "-v", "?"], capture_output=True, text=True, timeout=10
        ).stdout
        voices = []
        for line in out.splitlines():
            if not line.strip():
                continue
            name = line.split()[0]
            if name and name not in voices:
                voices.append(name)
        return voices[:80]
    except Exception:
        return []


def speak(text: str, blocking: bool = False) -> bool:
    """
    Speak text out loud.

    Returns True when the OS voice was used, False when the browser should do it.
    """
    text = (text or "").strip()
    if not text:
        return True
    if not config.get("speak_responses", True):
        return True

    if platform.system() != "Darwin" or not shutil.which("say"):
        return False

    voice = config.get("voice", "Samantha")
    rate = int(config.get("speech_rate", 175))

    def _run() -> None:
        with _lock:
            try:
                subprocess.run(
                    ["say", "-v", voice, "-r", str(rate), text[:1500]],
                    timeout=120,
                    capture_output=True,
                )
            except Exception:
                pass

    if blocking:
        _run()
    else:
        threading.Thread(target=_run, daemon=True).start()
    return True
