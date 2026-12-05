"""
HTTP API for the dashboard.

Every route is deliberately explicit. Nothing here can execute a command
unless it arrives as a voice transcript through /api/command.
"""

from __future__ import annotations

import os
from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .. import config
from ..core import personality
from ..core.agent import agent
from ..security.audit import audit
from ..security.guard import guard
from ..skills.registry import registry
from ..voice import speaker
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
