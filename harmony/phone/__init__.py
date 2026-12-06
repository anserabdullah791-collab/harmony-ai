"""
Phone mode — Harmony running on the phone itself, with no MacBook anywhere.

He asked for her to run on his phone as a server. That is genuinely possible on
Android through Termux, and this module is what makes it sane rather than a
science project. Three decisions carry the whole design.

**1. The phone is the security boundary, so nothing is exposed.**
On the MacBook she binds 0.0.0.0 because the phone has to reach her over Wi-Fi.
On the phone she binds loopback only. Nothing else on the network can open a
socket to her at all, which is strictly safer than the laptop arrangement.

**2. The gate is the phone's own fingerprint sensor, through WebAuthn.**
The speaker-verification model that guards the MacBook needs onnxruntime, and
onnxruntime does not build on Termux, so on the phone she would fall back to
MFCC statistics. Measured on this codebase, that fallback separates the owner
from another voice by about 0.04 of cosine similarity, which is not a gate, it
is a coin toss with a preference. Rather than ship a lock that does not lock,
phone mode uses WebAuthn: the real fingerprint sensor, verified by Android's
secure hardware, checked by this server with a real ECDSA signature. That is a
genuine second factor and it is what he actually asked for.

**3. The voiceprint stays, but as a courtesy, not as the lock.**
If no fingerprint credential is enrolled she still asks for the voiceprint, and
says plainly that on the phone it is the weaker check. She never claims the
phone gate is as strong as the MacBook gate.

What this cannot do, stated once so it is not discovered later: iPhone is out,
because iOS has no Termux and no way to run a Python server in the background.
Android kills background processes unless the battery optimiser is told not to,
which is a setting he has to change by hand.
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any, Dict, Optional

from .. import config

DATA = Path(config.get("data_dir", Path.home() / ".harmony"))
CREDENTIALS = DATA / "phone_credentials.json"


# --------------------------------------------------------------------------
# Where are we running
# --------------------------------------------------------------------------

def is_termux() -> bool:
    """Termux sets PREFIX to its own usr directory; nothing else does."""
    return "com.termux" in os.environ.get("PREFIX", "") or bool(
        os.environ.get("TERMUX_VERSION"))


def is_android() -> bool:
    if is_termux():
        return True
    try:
        return "android" in Path("/proc/version").read_text(encoding="utf-8").lower()
    except OSError:
        return False


def platform_report() -> Dict[str, Any]:
    """What she can and cannot do on this machine, with the reason."""
    phone = bool(config.get("phone_mode", False)) or is_termux()

    notes = []
    if is_termux():
        notes.append("Running inside Termux.")
    if not phone:
        notes.append("Laptop mode: reachable over Wi-Fi, guarded by the voiceprint.")

    return {
        "phone_mode": phone,
        "termux": is_termux(),
        "android": is_android(),
        "python": f"{os.sys.version_info.major}.{os.sys.version_info.minor}",
        "voiceprint_engine": _voiceprint_engine(),
        "fingerprint_available": CREDENTIALS.exists(),
        "host": config.get("host", "0.0.0.0"),
        "https": bool(config.get("https", True)),
        "notes": notes,
        "limits": [
            "iPhone is not supported: no Termux, and no background Python server.",
            "Android stops background apps unless the battery optimiser is told not to.",
            "onnxruntime does not build on Termux, so the speaker model is unavailable "
            "here and the fingerprint sensor is the real lock.",
        ],
    }


def _voiceprint_engine() -> str:
    try:
        from ..voice.encoder import model_available

        return "wespeaker" if model_available() else "mfcc"
    except Exception:  # noqa: BLE001
        return "unavailable"


# --------------------------------------------------------------------------
# Turning phone mode on and off
# --------------------------------------------------------------------------

def enable() -> Dict[str, Any]:
    """
    Switch to phone mode.

    Loopback plus no TLS, because the phone reaches her at localhost and a
    self-signed certificate on loopback is pure friction: Chrome already treats
    localhost as a secure context, so the microphone and the fingerprint sensor
    both work over plain HTTP.
    """
    config.save_config({"phone_mode": True, "host": "127.0.0.1", "https": False})
    return {
        "ok": True,
        "message": "Phone mode on: loopback only, no certificate, open "
                   "http://localhost:8420 on the phone itself.",
        "report": platform_report(),
    }


def disable() -> Dict[str, Any]:
    config.save_config({"phone_mode": False, "host": "0.0.0.0", "https": True})
    return {"ok": True, "message": "Laptop mode on: reachable over Wi-Fi again.",
            "report": platform_report()}


# --------------------------------------------------------------------------
# Credentials
# --------------------------------------------------------------------------

def load_credentials() -> Dict[str, Any]:
    if not CREDENTIALS.exists():
        return {"credentials": []}
    try:
        return json.loads(CREDENTIALS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"credentials": []}


def save_credentials(data: Dict[str, Any]) -> None:
    CREDENTIALS.parent.mkdir(parents=True, exist_ok=True)
    tmp = CREDENTIALS.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(CREDENTIALS)
    try:
        CREDENTIALS.chmod(0o600)
    except OSError:
        pass


def enrolled() -> bool:
    return bool(load_credentials().get("credentials"))


def forget() -> Dict[str, Any]:
    if CREDENTIALS.exists():
        try:
            CREDENTIALS.unlink()
        except OSError as exc:
            return {"ok": False, "message": f"Could not remove it: {exc}"}
    return {"ok": True, "message": "Fingerprint credential removed."}


def termux_hint() -> str:
    """The exact commands, so he does not have to search for them."""
    root = Path(__file__).resolve().parent.parent.parent
    return (
        "1. Install Termux from F-Droid, not the Play Store version.\n"
        "2. pkg update && pkg install python git\n"
        "3. git clone https://github.com/anserabdullah791-collab/harmony-ai\n"
        f"4. cd {root.name} && bash install-termux.sh\n"
        "5. bash run-phone.sh\n"
        "6. Open http://localhost:8420 in Chrome on the phone.\n"
        "7. Termux settings, then disable battery optimisation, or Android will "
        "stop her when the screen goes off."
    )


def disk_space_ok() -> bool:
    try:
        return shutil.disk_usage(DATA).free > 200 * 1024 * 1024
    except OSError:
        return True
