"""
Speech output.

Primary path: macOS `say` — native, instant, no dependencies.
Fallback: the browser speaks instead (the dashboard handles that itself).

Which voice she uses is not hard-coded. It comes from one of the five profiles
in `profiles.py`, and the profile is resolved against the voices actually
installed on this Mac, so choosing "Ember" on a Mac without the Indian English
voices still produces speech rather than silence.
"""

from __future__ import annotations

import platform
import shutil
import subprocess
import threading
import time
from typing import Dict, List, Optional

from .. import config
from . import profiles

_lock = threading.Lock()

_voice_cache: Dict[str, object] = {"at": 0.0, "names": []}
_VOICE_CACHE_SECONDS = 300


def available_voices() -> List[str]:
    """List installed macOS voices, cached for five minutes."""
    now = time.time()
    cached = _voice_cache.get("names") or []
    if cached and now - float(_voice_cache.get("at") or 0) < _VOICE_CACHE_SECONDS:
        return list(cached)  # type: ignore[arg-type]

    if platform.system() != "Darwin" or not shutil.which("say"):
        return []

    try:
        out = subprocess.run(
            ["say", "-v", "?"], capture_output=True, text=True, timeout=10
        ).stdout
    except Exception:
        return []

    voices: List[str] = []
    for line in out.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        # Lines look like: "Samantha            en_US    # Hello! My name is Samantha."
        name = stripped.split("  ")[0].strip()
        if name and name not in voices:
            voices.append(name)

    _voice_cache["names"] = voices
    _voice_cache["at"] = now
    return voices


def current_profile() -> Dict[str, object]:
    """The selected sound, resolved for this machine."""
    selected = profiles.get(config.get("voice_sound"))
    return profiles.describe(selected, available_voices())


def speak(text: str, blocking: bool = False, profile_id: Optional[str] = None) -> bool:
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

    selected = profiles.get(profile_id or config.get("voice_sound"))
    resolved = profiles.resolve_mac_voice(selected, available_voices())

    # Fall back to any configured voice, then to the system default voice, so a
    # missing profile never turns into silence.
    voice = resolved or config.get("voice") or None
    rate = int(selected.get("rate") or config.get("speech_rate") or 178)

    command = ["say"]
    if voice:
        command += ["-v", str(voice)]
    command += ["-r", str(rate), text[:1500]]

    def _run() -> None:
        with _lock:
            try:
                subprocess.run(command, timeout=180, capture_output=True)
            except Exception:
                pass

    if blocking:
        _run()
    else:
        threading.Thread(target=_run, daemon=True).start()
    return True


def preview(profile_id: str, text: Optional[str] = None) -> Dict[str, object]:
    """Say one line in a given sound, for the picker in the dashboard."""
    selected = profiles.get(profile_id)
    resolved = profiles.resolve_mac_voice(selected, available_voices())
    line = (text or selected.get("sample") or "This is Harmony.").strip()

    used_os_voice = speak(line, profile_id=profile_id)

    return {
        "ok": True,
        "profile": selected["id"],
        "name": selected["name"],
        "voice": resolved,
        "os_voice_used": used_os_voice,
        "rate": selected.get("rate"),
        "pitch": selected.get("pitch"),
        "text": line,
    }
