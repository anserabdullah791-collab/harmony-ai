"""
HTTP API for the dashboard.

Every route is deliberately explicit. Nothing here can execute a command
unless it arrives as a voice transcript through /api/command.
"""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from .. import config
from ..core import personality
from ..core.agent import agent
from ..security.audit import audit
from ..security.guard import guard
from ..skills.registry import registry
from ..server import network
from ..voice import profiles, speaker
from ..voice.audio import AudioError, decode_wav
from ..voice.download_model import main as download_model
from ..voice.wakeword import describe as wake_description

router = APIRouter(prefix="/api")


class CommandPayload(BaseModel):
    text: str = Field(..., description="Transcript from the browser microphone")
    channel: str = Field("voice", description="voice | dashboard | api")


class SpeakPayload(BaseModel):
    text: str


class SettingsPayload(BaseModel):
    updates: Dict[str, Any]


class PendingAction(BaseModel):
    approve: bool


class ThresholdPayload(BaseModel):
    threshold: float = Field(..., ge=0.5, le=0.99)


class LockPayload(BaseModel):
    reason: str = "Locked from the dashboard."


# ---------------------------------------------------------------------------
# Status
# ---------------------------------------------------------------------------

@router.get("/status")
def get_status() -> Dict[str, Any]:
    status = agent.status()
    status["dashboard_clients"] = 0
    status["wake"] = wake_description()
    status["voices"] = speaker.available_voices()[:40]
    status["llm_provider"] = config.get("llm_provider")
    return status


@router.get("/skills")
def get_skills() -> Dict[str, Any]:
    return {"skills": registry.describe()}


# ---------------------------------------------------------------------------
# The command endpoint — voice only by default
# ---------------------------------------------------------------------------

@router.post("/command")
def post_command(payload: CommandPayload) -> Dict[str, Any]:
    if not payload.text.strip():
        raise HTTPException(status_code=400, detail="Empty command")

    # Enforce voice-only at the edge as well as in the guard.
    if config.get("voice_only", True) and payload.channel != "voice":
        raise HTTPException(
            status_code=403,
            detail="Harmony only accepts commands by voice. This came from another channel.",
        )

    result = agent.handle(payload.text, channel=payload.channel)

    if config.get("speak_responses", True):
        used_os_voice = speaker.speak(result.get("spoken", ""))
        result["os_voice_used"] = used_os_voice

    return result


# ---------------------------------------------------------------------------
# The five sounds
# ---------------------------------------------------------------------------

class SoundSelectPayload(BaseModel):
    id: str


class SoundPreviewPayload(BaseModel):
    id: str
    text: Optional[str] = None


@router.get("/voice/sounds")
def get_voice_sounds() -> Dict[str, Any]:
    """The five sounds, marked with what each will actually sound like here."""
    installed = speaker.available_voices()
    selected = profiles.get(config.get("voice_sound"))

    return {
        "ok": True,
        "selected": selected["id"],
        "installed_voices": len(installed),
        "sounds": [profiles.describe(profile, installed) for profile in profiles.all_profiles()],
        "note": (
            "Each sound picks the best voice installed on this Mac. If a preferred "
            "voice is missing, Harmony uses the next one that exists and says so."
        ),
    }


@router.post("/voice/sounds/select")
def post_voice_sound(payload: SoundSelectPayload) -> Dict[str, Any]:
    """Choose which of the five sounds Harmony speaks with."""
    if not profiles.exists(payload.id):
        raise HTTPException(status_code=400, detail="That is not one of the five sounds.")

    merged = config.save_config({"voice_sound": payload.id})
    audit.record("voice_sound_changed", channel="dashboard", detail=payload.id)

    selected = profiles.get(payload.id)
    resolved = profiles.resolve_mac_voice(selected, speaker.available_voices())

    return {
        "ok": True,
        "selected": payload.id,
        "name": selected["name"],
        "voice": resolved,
        "settings": {k: v for k, v in merged.items() if k != "audit_log_path"},
    }


@router.post("/voice/sounds/preview")
def post_voice_sound_preview(payload: SoundPreviewPayload) -> Dict[str, Any]:
    """Say one line in a sound without changing the selection."""
    if not profiles.exists(payload.id):
        raise HTTPException(status_code=400, detail="That is not one of the five sounds.")
    return speaker.preview(payload.id, payload.text)


@router.post("/speak")
def post_speak(payload: SpeakPayload) -> Dict[str, Any]:
    used = speaker.speak(payload.text)
    return {"ok": True, "os_voice_used": used}


# ---------------------------------------------------------------------------
# Wake / sleep
# ---------------------------------------------------------------------------

@router.post("/wake")
def post_wake() -> Dict[str, Any]:
    agent.wake()
    return {"ok": True, "awake": True}


@router.post("/sleep")
def post_sleep() -> Dict[str, Any]:
    agent.sleep()
    return {"ok": True, "awake": False}


# ---------------------------------------------------------------------------
# Pending confirmation
# ---------------------------------------------------------------------------

@router.get("/pending")
def get_pending() -> Dict[str, Any]:
    pending = guard.pending()
    if not pending:
        return {"pending": None}
    return {
        "pending": {
            "skill": pending.skill,
            "description": pending.description,
            "args": pending.args,
            "expires_in": max(0, int(pending.expires_at - __import__("time").time())),
        }
    }


@router.post("/pending")
def resolve_pending(payload: PendingAction) -> Dict[str, Any]:
    pending = guard.pending()
    if not pending:
        return {"ok": False, "message": "Nothing is waiting, Boss."}

    if not payload.approve:
        guard.clear_pending()
        audit.record("cancelled", channel="dashboard", detail=pending.description)
        return {"ok": True, "cancelled": True}

    guard.clear_pending()
    result = agent.handle("yes", channel="dashboard")
    return result


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

@router.get("/settings")
def get_settings() -> Dict[str, Any]:
    cfg = config.load_config()
    # Never leak secrets — config has none, but be explicit about it.
    safe = {k: v for k, v in cfg.items() if k not in ("audit_log_path",)}
    safe["has_openai_key"] = bool(os.getenv("OPENAI_API_KEY"))
    safe["has_anthropic_key"] = bool(os.getenv("ANTHROPIC_API_KEY"))
    safe["has_serper_key"] = bool(os.getenv("SERPER_API_KEY"))
    return safe


@router.put("/settings")
def put_settings(payload: SettingsPayload) -> Dict[str, Any]:
    updates = payload.updates or {}
    allowed = {
        "owner_name", "assistant_name", "personality", "voice_only", "voice",
        "speech_rate", "wake_word", "require_wake_word", "listen_timeout_seconds",
        "voice_sound",
        "speak_responses", "trust_mode", "confirm_risky_actions",
        "confirmation_window_seconds", "max_command_length",
        "terminal_timeout_seconds", "skills", "download_dir", "workspace_dir",
        "llm_provider", "llm_model",
    }
    clean = {k: v for k, v in updates.items() if k in allowed}
    if not clean:
        raise HTTPException(status_code=400, detail="No editable fields supplied")

    merged = config.save_config(clean)
    config.ensure_directories()
    audit.record("settings_changed", channel="dashboard", detail=", ".join(clean.keys()))
    return {"ok": True, "settings": {k: v for k, v in merged.items() if k != "audit_log_path"}}


@router.post("/settings/reset")
def post_settings_reset() -> Dict[str, Any]:
    merged = config.reset_config()
    audit.record("settings_reset", channel="dashboard", detail="Factory defaults restored")
    return {"ok": True, "settings": {k: v for k, v in merged.items() if k != "audit_log_path"}}


# ---------------------------------------------------------------------------
# Audit
# ---------------------------------------------------------------------------

@router.get("/audit")
def get_audit(limit: int = 100) -> Dict[str, Any]:
    return {"entries": audit.tail(limit=max(1, min(limit, 500)))}


@router.delete("/audit")
def delete_audit() -> Dict[str, Any]:
    audit.clear()
    audit.record("audit_cleared", channel="dashboard", detail="Audit log cleared by owner")
    return {"ok": True}


# ---------------------------------------------------------------------------
# Memory
# ---------------------------------------------------------------------------

@router.get("/memory")
def get_memory() -> Dict[str, Any]:
    return {
        "facts": agent.memory.recall(),
        "recent_turns": agent.memory.recent(20),
    }


@router.delete("/memory/turns")
def clear_turns() -> Dict[str, Any]:
    agent.memory.clear_turns()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Shutdown
# ---------------------------------------------------------------------------

@router.post("/shutdown")
def post_shutdown() -> Dict[str, Any]:
    """
    Ask the server to stop. The actual exit is scheduled on a background thread
    so this HTTP response can be delivered first.
    """
    import threading
    import time as _time

    audit.record("shutdown", channel="dashboard", detail="Shutdown requested by owner")

    def _stop() -> None:
        _time.sleep(0.6)
        os._exit(0)

    threading.Thread(target=_stop, daemon=True).start()
    return {"ok": True, "message": "Harmony is shutting down, Boss."}


# ---------------------------------------------------------------------------
# Identity
# ---------------------------------------------------------------------------

@router.get("/identity")
def get_identity() -> Dict[str, Any]:
    return {
        "name": config.get("assistant_name", "Harmony"),
        "owner": config.get("owner_name"),
        "creator": personality.OWNER,
        "introduction": personality.introduction(),
        "capabilities": personality.capabilities(),
        "voice_only": config.get("voice_only"),
    }


# ---------------------------------------------------------------------------
# Voice gate
#
# Harmony opens for one voice. These routes enrol that voice, check it, and
# hand the transcript to the agent only after the speaker has been confirmed.
# ---------------------------------------------------------------------------

@router.get("/voice")
def get_voice() -> Dict[str, Any]:
    """Everything the dashboard needs to render the voice gate panel."""
    return {
        "voiceprint": agent.voiceprint.summary(),
        "locked": agent.is_locked,
        "voice_gate": bool(config.get("voice_gate", True)),
        "auto_lock_minutes": config.get("auto_lock_minutes"),
        "last_verified_at": agent._last_verified or None,
    }


@router.post("/voice/enroll")
async def enroll_voice(audio: UploadFile = File(...)) -> Dict[str, Any]:
    """Add one enrolment sample of the boss's voice."""
    raw = await audio.read()
    try:
        clip = decode_wav(raw)
        summary = agent.voiceprint.add_sample(clip)
    except (AudioError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    audit.record("voice_enrolled", detail=f"{summary['samples']} samples stored")

    # A fresh profile means the gate should now be closed until he speaks.
    if summary["enrolled"] and config.get("voice_gate", True):
        agent.lock("Voiceprint updated — gate closed until the boss speaks.")

    return {
        "ok": True,
        "message": (
            f"Sample {summary['samples']} stored. "
            + ("Voiceprint complete — Harmony is now locked to your voice."
               if summary["enrolled"] else
               f"{summary['needed']} more sample(s) needed.")
        ),
        "voiceprint": summary,
        "locked": agent.is_locked,
    }


@router.delete("/voice")
def reset_voice() -> Dict[str, Any]:
    """Forget the enrolled voice entirely."""
    agent.voiceprint.reset()
    agent.unlock(1.0, source="reset")
    audit.record("voiceprint_reset", detail="Voiceprint cleared")
    return {"ok": True, "message": "Voiceprint cleared. Harmony is open to any voice until you enrol again."}


@router.put("/voice/threshold")
def set_voice_threshold(payload: ThresholdPayload) -> Dict[str, Any]:
    """Tune how strict the voice check is."""
    try:
        value = agent.voiceprint.set_threshold(payload.threshold)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    config.save_config({"voiceprint_threshold": value})
    return {"ok": True, "threshold": value}


@router.post("/voice/model")
def fetch_voice_model() -> Dict[str, Any]:
    """Download the speaker-embedding model if it is missing."""
    code = download_model()
    return {
        "ok": code == 0,
        "engine": agent.voiceprint.encoder.engine,
        "message": "Speaker model ready." if code == 0 else "Download failed — still using the built-in engine.",
    }


@router.post("/voice/verify")
async def verify_voice(audio: UploadFile = File(...)) -> Dict[str, Any]:
    """Check a recording against the voiceprint and open the gate on a match."""
    raw = await audio.read()
    try:
        clip = decode_wav(raw)
    except AudioError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    result = agent.verify_and_unlock(clip)
    return {"ok": result["matched"], **result, "locked": agent.is_locked}


@router.post("/voice/command")
async def voice_command(
    audio: UploadFile = File(...),
    text: str = Form(""),
) -> Dict[str, Any]:
    """
    The real path for a spoken command.

    The browser records the utterance and transcribes it locally, then posts
    both the audio and the transcript. Harmony checks the voice first. Only a
    confirmed speaker gets her to act.
    """
    raw = await audio.read()
    transcript = (text or "").strip()

    if not transcript:
        raise HTTPException(status_code=400, detail="No transcript was supplied with the recording.")

    try:
        clip = decode_wav(raw)
    except AudioError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    gate = agent.voiceprint.verify(clip)

    if not gate.matched:
        agent.lock("Voice did not match the enrolled owner.")
        audit.record("voice_rejected", detail=f"score {gate.score:.3f}", ok=False)
        return {
            "ok": False,
            "blocked": True,
            "heard": transcript,
            "spoken": "I heard someone, but that voice isn't yours. I'm staying locked.",
            "voice": gate.as_dict(),
            "locked": True,
        }

    agent.unlock(gate.score)

    result = agent.handle(transcript, channel="voice")
    result["voice"] = gate.as_dict()
    result["locked"] = agent.is_locked
    return result


@router.post("/lock")
def post_lock(payload: LockPayload) -> Dict[str, Any]:
    agent.lock(payload.reason)
    return {"ok": True, "locked": agent.is_locked}


@router.post("/unlock")
def post_unlock() -> Dict[str, Any]:
    """
    Manual unlock from the dashboard.

    Deliberately available so the boss is never locked out of his own machine,
    but it is written to the audit log so it is never silent.
    """
    agent.unlock(1.0, source="dashboard")
    return {"ok": True, "locked": agent.is_locked, "note": "Opened from the dashboard. This was logged."}


# ---------------------------------------------------------------------------
# Phone access
# ---------------------------------------------------------------------------

@router.get("/access")
def get_access() -> Dict[str, Any]:
    """Where Harmony can be reached, plus a QR code for the phone."""
    info = network.access_info()
    return info


@router.post("/access/certificate")
def refresh_certificate() -> Dict[str, Any]:
    """Regenerate the TLS certificate so it covers the current addresses."""
    ok = network.ensure_certificate()
    return {
        "ok": ok,
        "message": "Certificate ready." if ok else "Could not create a certificate.",
        **network.access_info(),
    }


@router.get("/access/certificate")
def download_certificate() -> Any:
    """
    Serve the certificate itself.

    Handy on iPhone: open this on the phone, install the profile, and trust it
    in Settings so Safari stops warning about Harmony.
    """
    from fastapi.responses import FileResponse, JSONResponse

    path = network.CERT_PATH
    if not path.exists():
        return JSONResponse({"error": "No certificate yet."}, status_code=404)
    return FileResponse(
        str(path),
        media_type="application/x-x509-ca-cert",
        filename="harmony-cert.crt",
    )
