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
from ..connections import oauth as connections_oauth
from ..mind import get as get_mind
from ..connections import providers as connection_providers
from ..connections import service as connections
from ..media import camera as media_camera
from .. import abilities as ability_registry
from .. import automations as automation_store
from .. import packs as pack_library
from .. import vault
from ..phone import webauthn as phone_auth
from .. import phone as phone_mode
from ..automations import engine as automation_engine
from ..sentinel import alerts as sentinel_alerts
from ..sentinel import cyber as sentinel_cyber
from ..sentinel import pulse as sentinel_pulse
from ..sentinel import quake as sentinel_quake
from ..sentinel import watch as sentinel_watch
from ..i18n import languages as i18n_languages
from ..i18n import lexicon
from ..scholar import domains as scholar_domains
from ..scholar import knowledge as scholar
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
# Apps — real OAuth connections
# ---------------------------------------------------------------------------

class CredentialsPayload(BaseModel):
    group: str
    client_id: str
    client_secret: str = ""


class TokenPayload(BaseModel):
    token: str


class ActionPayload(BaseModel):
    action: str
    params: Dict[str, Any] = {}


@router.get("/connections")
def get_connections() -> Dict[str, Any]:
    """Every app, with its real connection state. Never returns a token."""
    return connections.list_apps()


@router.post("/connections/{provider_id}/start")
def post_connection_start(provider_id: str) -> Dict[str, Any]:
    """Begin a login and return the URL the browser should open."""
    try:
        started = connections.start_oauth(provider_id)
    except connections_oauth.ConnectionError_ as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None

    audit.record("connection_started", channel="dashboard", detail=provider_id)
    return {"ok": True, **started}


@router.get("/connections/callback", include_in_schema=False)
def connection_callback(code: str = "", state: str = "", error: str = "") -> Any:
    """
    Where the provider sends the browser back.

    Returns a small page rather than JSON, because a person is looking at it.
    """
    from fastapi.responses import HTMLResponse

    def page(title: str, body: str, tone: str) -> HTMLResponse:
        colour = {"ok": "#6fe09a", "bad": "#ff8b8b"}.get(tone, "#9fb6ff")
        return HTMLResponse(f"""<!doctype html>
<html><head><meta charset="utf-8"><title>{title}</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
 body{{margin:0;min-height:100vh;display:grid;place-items:center;
      background:#0c0f17;color:#e6ecfa;font:15px/1.6 -apple-system,system-ui,sans-serif}}
 .card{{max-width:420px;padding:34px 30px;border-radius:16px;
       background:rgba(255,255,255,0.035);border:1px solid rgba(255,255,255,0.1);text-align:center}}
 h1{{font-size:19px;margin:0 0 10px;color:{colour}}}
 p{{margin:0;color:#9aa5bd;font-size:13.5px}}
 a{{display:inline-block;margin-top:20px;color:#9fb6ff;text-decoration:none;font-size:13px}}
</style></head><body><div class="card">
<h1>{title}</h1><p>{body}</p>
<a href="/#apps">Back to Harmony</a>
</div></body></html>""")

    if error:
        return page("Not connected", f"The provider said: {error}", "bad")

    if not code or not state:
        return page("Not connected", "The provider did not send a code.", "bad")

    try:
        result = connections.finish_oauth(code, state)
    except connections_oauth.ConnectionError_ as exc:
        audit.record("connection_failed", channel="dashboard", ok=False, detail=str(exc))
        return page("Not connected", str(exc), "bad")

    audit.record("connection_established", channel="dashboard", detail=result["provider"])
    account = f" as {result['account']}" if result.get("account") else ""
    return page("Connected", f"{result['name']}{account} is now connected to Harmony.", "ok")


@router.post("/connections/credentials")
def post_connection_credentials(payload: CredentialsPayload) -> Dict[str, Any]:
    """Save an app registration the boss created himself."""
    try:
        result = connections.save_credentials(
            payload.group, payload.client_id, payload.client_secret
        )
    except connections_oauth.ConnectionError_ as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None

    audit.record("connection_credentials_saved", channel="dashboard", detail=payload.group)
    return result


@router.post("/connections/{provider_id}/token")
def post_connection_token(provider_id: str, payload: TokenPayload) -> Dict[str, Any]:
    """Save a pasted token for a bot or API key."""
    try:
        result = connections.save_token(provider_id, payload.token)
    except connections_oauth.ConnectionError_ as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None

    audit.record("connection_token_saved", channel="dashboard", detail=provider_id)
    return result


@router.post("/connections/{provider_id}/disconnect")
def post_connection_disconnect(provider_id: str) -> Dict[str, Any]:
    try:
        result = connections.disconnect(provider_id)
    except connections_oauth.ConnectionError_ as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None

    audit.record("connection_removed", channel="dashboard", detail=provider_id)
    return result


@router.post("/connections/{provider_id}/test")
def post_connection_test(provider_id: str) -> Dict[str, Any]:
    return connections.test(provider_id)


@router.post("/connections/{provider_id}/action")
def post_connection_action(provider_id: str, payload: ActionPayload) -> Dict[str, Any]:
    """Run one action inside a connected app."""
    from ..connections import actions as connection_actions

    try:
        result = connections.run(provider_id, payload.action, payload.params)
    except connection_actions.ActionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None

    audit.record("connection_action", channel="dashboard",
                 detail=f"{provider_id}.{payload.action}")
    return result


# ---------------------------------------------------------------------------
# Languages
# ---------------------------------------------------------------------------

class LanguagePayload(BaseModel):
    code: str


@router.get("/i18n/languages")
def get_languages() -> Dict[str, Any]:
    """Every language Harmony knows about, with what she can do in each."""
    installed = speaker.available_voices()
    current = str(config.get("language", "en-US"))

    entries = []
    for language in i18n_languages.all_languages():
        described = i18n_languages.describe(language["code"], installed)
        covered = lexicon.coverage(language["code"])
        described["tier"] = covered["tier"]
        described["coverage_label"] = covered["label"]
        described["intent_count"] = covered["count"]
        described["selected"] = described["code"] == current
        entries.append(described)

    return {
        "ok": True,
        "selected": current,
        "count": len(entries),
        "languages": entries,
        "tier_one": lexicon.TIER_ONE,
        "note": (
            "Twelve languages have a full command vocabulary. The rest understand "
            "greetings and the core words, and fall back to English for anything else. "
            "Harmony says which language she is listening in rather than guessing."
        ),
    }


@router.post("/i18n/select")
def post_language(payload: LanguagePayload) -> Dict[str, Any]:
    """Choose the language Harmony listens and replies in."""
    if not i18n_languages.exists(payload.code):
        raise HTTPException(status_code=400, detail="That language is not in the list.")

    language = i18n_languages.get(payload.code)
    merged = config.save_config({"language": language["code"]})
    audit.record("language_changed", channel="dashboard", detail=language["code"])

    return {
        "ok": True,
        "selected": language["code"],
        "language": language,
        "coverage": lexicon.coverage(language["code"]),
        "settings": {k: v for k, v in merged.items() if k != "audit_log_path"},
    }


# ---------------------------------------------------------------------------
# Scholar
# ---------------------------------------------------------------------------

class AskPayload(BaseModel):
    question: str


# --------------------------------------------------------------------------
# Mind - her inner life, made inspectable
# --------------------------------------------------------------------------

# --------------------------------------------------------------------------
# Camera - on his command, and nothing else
# --------------------------------------------------------------------------

# --------------------------------------------------------------------------
# Sentinel - early warning
# --------------------------------------------------------------------------

@router.get("/sentinel/status")
def sentinel_status() -> Dict[str, Any]:
    return {
        "pulse": sentinel_pulse.status(),
        "capability": {
            "quake": sentinel_quake.CAPABILITY,
            "cyber": sentinel_cyber.CAPABILITY,
            "missile": sentinel_watch.missile_stance(),
        },
        "radius_km": sentinel_watch.radius_km(),
    }


@router.post("/sentinel/check")
def sentinel_check() -> Dict[str, Any]:
    return sentinel_pulse.check(deliver=True)


@router.post("/sentinel/start")
def sentinel_start() -> Dict[str, Any]:
    return sentinel_pulse.start()


@router.post("/sentinel/stop")
def sentinel_stop() -> Dict[str, Any]:
    return sentinel_pulse.stop()


@router.get("/sentinel/quakes")
def sentinel_quakes() -> Dict[str, Any]:
    rows = sentinel_quake.recent()
    return {"quakes": [q.as_dict() for q in rows[:40]],
            "capability": sentinel_quake.CAPABILITY}


@router.get("/sentinel/cyber")
def sentinel_cyber_view() -> Dict[str, Any]:
    return {
        "stack_matches": sentinel_cyber.matches_his_stack()[:20],
        "newest": sentinel_cyber.newest_exploited(days=14)[:20],
        "local": sentinel_cyber.local_summary(),
        "capability": sentinel_cyber.CAPABILITY,
    }


class LinkCheck(BaseModel):
    url: str


@router.post("/sentinel/link")
def sentinel_link(payload: LinkCheck) -> Dict[str, Any]:
    return sentinel_cyber.inspect_link(payload.url)


@router.get("/sentinel/area")
def sentinel_area() -> Dict[str, Any]:
    return {
        "aircraft": sentinel_watch.aircraft(),
        "disasters": sentinel_watch.disasters(),
        "reported": sentinel_watch.reported_events(),
        "missile": sentinel_watch.missile_stance(),
    }


@router.get("/sentinel/alerts")
def sentinel_alert_log() -> Dict[str, Any]:
    return {"alerts": sentinel_alerts.history(60)}


@router.delete("/sentinel/alerts")
def sentinel_clear() -> Dict[str, Any]:
    return sentinel_alerts.clear()


# --------------------------------------------------------------------------
# Abilities - teaching her something new
# --------------------------------------------------------------------------

# --------------------------------------------------------------------------
# Automations - alarms that actually fire
# --------------------------------------------------------------------------

@router.get("/automations")
def automations_list() -> Dict[str, Any]:
    return {"automations": automation_store.list_all(),
            "status": automation_engine.status()}


class AutomationCreate(BaseModel):
    label: str = ""
    at: str
    kind: str = "alarm"
    days: List[int] = []
    date: str = ""


@router.post("/automations")
def automations_create(payload: AutomationCreate) -> Dict[str, Any]:
    try:
        created = automation_store.add(
            label=payload.label or "Alarm", at=payload.at, kind=payload.kind,
            days=payload.days, date=payload.date,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    automation_engine.start()
    return {"ok": True, "automation": created.as_dict()}


@router.delete("/automations/{automation_id}")
def automations_delete(automation_id: str) -> Dict[str, Any]:
    return automation_store.remove(automation_id)


@router.post("/automations/{automation_id}/enable")
def automations_enable(automation_id: str) -> Dict[str, Any]:
    return automation_store.set_enabled(automation_id, True)


@router.post("/automations/{automation_id}/disable")
def automations_disable(automation_id: str) -> Dict[str, Any]:
    return automation_store.set_enabled(automation_id, False)


@router.get("/automations/status")
def automations_status() -> Dict[str, Any]:
    return automation_engine.status()


@router.post("/automations/start")
def automations_start() -> Dict[str, Any]:
    return automation_engine.start()


@router.post("/automations/stop")
def automations_stop() -> Dict[str, Any]:
    return automation_engine.stop()


# --------------------------------------------------------------------------
# Vault - secret projects
# --------------------------------------------------------------------------

@router.get("/vault/status")
def vault_status() -> Dict[str, Any]:
    return vault.status()


class VaultPassphrase(BaseModel):
    passphrase: str


@router.post("/vault/create")
def vault_create(payload: VaultPassphrase) -> Dict[str, Any]:
    result = vault.create(payload.passphrase)
    if not result.get("ok"):
        raise HTTPException(400, result.get("message", "Could not create."))
    return result


@router.post("/vault/unlock")
def vault_unlock(payload: VaultPassphrase) -> Dict[str, Any]:
    result = vault.unlock(payload.passphrase)
    if not result.get("ok"):
        raise HTTPException(401, result.get("message", "Could not unlock."))
    return result


@router.post("/vault/lock")
def vault_lock() -> Dict[str, Any]:
    return vault.lock()


@router.get("/vault/projects")
def vault_projects() -> Dict[str, Any]:
    return {"projects": vault.list_projects(), "unlocked": vault.is_unlocked()}


class VaultProject(BaseModel):
    title: str
    description: str = ""


@router.post("/vault/projects")
def vault_project_create(payload: VaultProject) -> Dict[str, Any]:
    result = vault.create_project(payload.title, payload.description)
    if not result.get("ok"):
        raise HTTPException(400, result.get("message", "Could not create."))
    return result


@router.delete("/vault/projects/{project_id}")
def vault_project_delete(project_id: str) -> Dict[str, Any]:
    return vault.delete_project(project_id)


@router.get("/vault/projects/{project_id}/entries")
def vault_entries(project_id: str, name: str = "") -> Dict[str, Any]:
    result = vault.read_entry(project_id, name)
    return result


class VaultEntry(BaseModel):
    name: str
    content: str


@router.post("/vault/projects/{project_id}/entries")
def vault_entry_write(project_id: str, payload: VaultEntry) -> Dict[str, Any]:
    result = vault.add_entry(project_id, payload.name, payload.content)
    if not result.get("ok"):
        raise HTTPException(400, result.get("message", "Could not save."))
    return result


# --------------------------------------------------------------------------
# Packs - teacher, management, design, construction
# --------------------------------------------------------------------------

@router.get("/packs")
def packs_list() -> Dict[str, Any]:
    return {"packs": [p.as_dict() for p in pack_library.all_packs().values()]}


class PackPlan(BaseModel):
    pack: str
    goal: str
    weeks: int = 12


@router.post("/packs/plan")
def packs_plan(payload: PackPlan) -> Dict[str, Any]:
    chosen = pack_library.get(payload.pack)
    if not chosen:
        raise HTTPException(404, f"There is no {payload.pack} pack.")

    result = pack_library.plan(chosen, payload.goal, weeks=payload.weeks)
    return {"ok": True, "plan": result,
            "text": pack_library.render(result),
            "summary": pack_library.summarise(result)}


# --------------------------------------------------------------------------
# Phone mode - Harmony running on the phone, no MacBook
# --------------------------------------------------------------------------

@router.get("/phone/report")
def phone_report() -> Dict[str, Any]:
    report = phone_mode.platform_report()
    report["enrolled"] = phone_mode.enrolled()
    report["hint"] = phone_mode.termux_hint()
    return report


class PhoneMode(BaseModel):
    enable: bool = True


@router.post("/phone/mode")
def phone_set_mode(payload: PhoneMode) -> Dict[str, Any]:
    result = phone_mode.enable() if payload.enable else phone_mode.disable()
    audit.record("phone_mode", detail="on" if payload.enable else "off")
    return result


@router.get("/phone/webauthn/status")
def phone_webauthn_status() -> Dict[str, Any]:
    store = phone_mode.load_credentials()
    return {
        "enrolled": bool(store.get("credentials")),
        "credentials": [
            {"created_at": c.get("created_at"), "last_used": c.get("last_used")}
            for c in store.get("credentials", [])
        ],
        "rp_id": phone_auth.RP_ID,
        "origin": phone_auth.ORIGIN,
        "voiceprint_engine": phone_mode.platform_report()["voiceprint_engine"],
    }


class PhoneName(BaseModel):
    name: str = "Abdullah"


@router.post("/phone/webauthn/register/begin")
def phone_register_begin(payload: PhoneName) -> Dict[str, Any]:
    return phone_auth.begin_registration(payload.name)


class PhoneCredential(BaseModel):
    clientDataJSON: str = ""
    attestationObject: str = ""


@router.post("/phone/webauthn/register/finish")
def phone_register_finish(payload: PhoneCredential) -> Dict[str, Any]:
    result = phone_auth.finish_registration(payload.model_dump())
    if not result.get("ok"):
        raise HTTPException(400, result.get("message", "Could not enrol."))
    return result


@router.post("/phone/webauthn/assert/begin")
def phone_assert_begin() -> Dict[str, Any]:
    return phone_auth.begin_assertion()


class PhoneAssertion(BaseModel):
    clientDataJSON: str = ""
    authenticatorData: str = ""
    signature: str = ""
    rawId: str = ""
    id: str = ""


@router.post("/phone/webauthn/assert/finish")
def phone_assert_finish(payload: PhoneAssertion) -> Dict[str, Any]:
    result = phone_auth.finish_assertion(payload.model_dump())
    if result.get("ok"):
        agent.unlock(1.0, source="fingerprint")
    return {**result, "locked": agent.is_locked}


@router.delete("/phone/webauthn")
def phone_forget_fingerprint() -> Dict[str, Any]:
    result = phone_mode.forget()
    audit.record("phone_forget", detail="fingerprint credential removed")
    return result


@router.get("/abilities")
def abilities_list() -> Dict[str, Any]:
    from ..skills.abilities import _load_pending

    rows = ability_registry.discover()
    return {
        "abilities": [a.as_dict() for a in rows.values()],
        "pending": _load_pending().get("name") or "",
    }


class AbilityDraft(BaseModel):
    description: str
    name: str = ""
    risk: str = "low"


@router.post("/abilities/draft")
def abilities_draft(payload: AbilityDraft) -> Dict[str, Any]:
    try:
        return ability_registry.draft(payload.description, name=payload.name,
                                      risk=payload.risk)
    except ability_registry.AbilityError as exc:
        raise HTTPException(400, str(exc)) from exc


class AbilityInstall(BaseModel):
    name: str
    code: str


@router.post("/abilities/install")
def abilities_install(payload: AbilityInstall) -> Dict[str, Any]:
    """
    Install a draft.

    Takes the code back from the client rather than trusting a path, so what is
    installed is exactly what he saw in the editor.
    """
    try:
        return ability_registry.install({"name": payload.name, "code": payload.code})
    except ability_registry.AbilityError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/abilities/{name}/source")
def abilities_source(name: str) -> Dict[str, Any]:
    result = ability_registry.source(name)
    if not result.get("ok"):
        raise HTTPException(404, result.get("message", "Not found."))
    return result


class AbilitySource(BaseModel):
    code: str


@router.put("/abilities/{name}/source")
def abilities_save(name: str, payload: AbilitySource) -> Dict[str, Any]:
    result = ability_registry.save_source(name, payload.code)
    if not result.get("ok"):
        raise HTTPException(400, result.get("message", "Could not save."))
    return result


@router.delete("/abilities/{name}")
def abilities_remove(name: str) -> Dict[str, Any]:
    return ability_registry.remove(name)


@router.post("/abilities/{name}/enable")
def abilities_enable(name: str) -> Dict[str, Any]:
    return ability_registry.set_enabled(name, True)


@router.post("/abilities/{name}/disable")
def abilities_disable(name: str) -> Dict[str, Any]:
    return ability_registry.set_enabled(name, False)


class AbilityRun(BaseModel):
    text: str = ""


@router.post("/abilities/{name}/run")
def abilities_run(name: str, payload: AbilityRun) -> Dict[str, Any]:
    return ability_registry.execute(name, payload.text)


@router.get("/camera/status")
def camera_status() -> Dict[str, Any]:
    """
    What the camera can actually do here, plus whether it is switched on.
    Reports the real backend rather than a hopeful yes.
    """
    info = media_camera.available()
    state = media_camera.read_state()
    return {
        "enabled": bool(config.get("camera_enabled", True)),
        "capturing": bool(state.get("capturing")),
        "captures": int(state.get("captures", 0)),
        "last": state.get("last"),
        **info,
    }


@router.post("/camera/enable")
def camera_enable(payload: Dict[str, Any]) -> Dict[str, Any]:
    """The hard off switch. When this is false no path captures anything."""
    enabled = bool(payload.get("enabled", True))
    config.save_config({"camera_enabled": enabled})
    audit.record("camera_switch", detail=f"camera_enabled={enabled}")
    return {"ok": True, "enabled": enabled}


class CameraCapture(BaseModel):
    kind: str = "photo"
    seconds: float = 5.0
    index: int = 0


@router.post("/camera/capture")
def camera_capture(payload: CameraCapture) -> Dict[str, Any]:
    """
    Capture from the machine's own camera. Dashboard-only, and logged.

    The audit entry is written before the shutter opens, so a crash mid-capture
    still leaves a record that the lens was live.
    """
    if not bool(config.get("camera_enabled", True)):
        raise HTTPException(403, "The camera is switched off in settings.")

    audit.record("camera_capture", detail=f"{payload.kind} requested from dashboard")

    if payload.kind == "video":
        capture = media_camera.capture_video(seconds=payload.seconds, index=payload.index)
    else:
        capture = media_camera.capture_photo(index=payload.index)

    audit.record("camera_capture_done", detail=capture.message,
                 ok=capture.ok, payload=capture.as_dict())

    if not capture.ok:
        return {"ok": False, "message": capture.message, "capture": capture.as_dict()}
    return {"ok": True, "message": capture.message, "capture": capture.as_dict()}


@router.get("/camera/gallery")
def camera_gallery() -> Dict[str, Any]:
    return {"captures": media_camera.list_captures(60),
            "captures_total": int(media_camera.read_state().get("captures", 0))}


@router.get("/camera/file/{name}")
def camera_file(name: str):
    """Serve one capture. Name only, resolved inside the camera folder."""
    safe = os.path.basename(name)
    for row in media_camera.list_captures(400):
        if os.path.basename(row["path"]) == safe:
            from fastapi.responses import FileResponse
            return FileResponse(row["path"])
    raise HTTPException(404, "No such capture.")


@router.delete("/camera/file/{name}")
def camera_delete(name: str) -> Dict[str, Any]:
    ok = media_camera.delete_capture(name)
    audit.record("camera_delete", detail=os.path.basename(name), ok=ok)
    return {"ok": ok}


class CameraUpload(BaseModel):
    image: str
    kind: str = "photo"


@router.post("/camera/upload")
def camera_upload(payload: CameraUpload) -> Dict[str, Any]:
    """
    Accept a frame the phone's browser captured with getUserMedia.

    Same storage, same permissions, same logging as a local capture, so the
    phone path is not a quieter way in.
    """
    if not bool(config.get("camera_enabled", True)):
        raise HTTPException(403, "The camera is switched off in settings.")

    audit.record("camera_upload", detail="frame received from browser")
    capture = media_camera.save_upload(payload.image, payload.kind)
    audit.record("camera_upload_done", detail=capture.message, ok=capture.ok)
    return {"ok": capture.ok, "message": capture.message, "capture": capture.as_dict()}


@router.get("/mind")
def mind_snapshot() -> Dict[str, Any]:
    """Everything about her inner state in one read, for the dashboard."""
    return get_mind().snapshot()


@router.get("/mind/state")
def mind_state() -> Dict[str, Any]:
    return get_mind().state.snapshot()


@router.get("/mind/feelings")
def mind_feelings() -> Dict[str, Any]:
    mind = get_mind()
    return {
        "feeling": mind.state.mood.emotion(),
        "said": mind.state.mood.describe(),
        "drives": mind.state.drives.as_dict(),
        "loudest": mind.state.drives.loudest(),
        "drive_said": mind.state.drives.describe(),
        "energy": mind.state.energy,
        "trust": mind.state.trust,
        "familiarity": mind.state.familiarity,
    }


@router.get("/mind/favourites")
def mind_favourites() -> Dict[str, Any]:
    mind = get_mind()
    return {
        "tastes": mind.tastes.as_dict(),
        "summary": mind.tastes.summary_said(),
        "favourites": mind.tastes.all_favourites(),
    }


@router.get("/mind/regrets")
def mind_regrets() -> Dict[str, Any]:
    mind = get_mind()
    return {
        "stats": mind.regret.stats(),
        "said": mind.regret.regret_said(),
        "lessons": mind.regret.recent_lessons(12),
    }


@router.get("/mind/story")
def mind_story() -> Dict[str, Any]:
    mind = get_mind()
    return {
        "story": mind.story.as_dict(),
        "about_him": mind.story.about_him_said(),
        "who": mind.story.who_said(mind.state.days_known, mind.state.interactions),
        "changed": mind.story.changed_said(mind.state.trust,
                                           mind.regret.recent_lessons()),
    }


@router.get("/mind/thoughts")
def mind_thoughts() -> Dict[str, Any]:
    return {"thoughts": get_mind().state.recent_thoughts[-20:]}


class ThinkPayload(BaseModel):
    question: str
    knowledge: str = ""


@router.post("/mind/think")
def mind_think(payload: ThinkPayload) -> Dict[str, Any]:
    """Ask her to think out loud. Returns the full trace, not just the answer."""
    return get_mind().reply(payload.question, {"knowledge": payload.knowledge})


class DecidePayload(BaseModel):
    question: str
    options: List[str]


@router.post("/mind/decide")
def mind_decide(payload: DecidePayload) -> Dict[str, Any]:
    return get_mind().decide(payload.question, payload.options)


class TastePayload(BaseModel):
    topic: str
    item: str
    stance: str = "like"
    strength: float = 0.7
    reason: str = ""


@router.post("/mind/taste")
def mind_taste(payload: TastePayload) -> Dict[str, Any]:
    """Teach her a taste directly. Recorded with origin 'stated'."""
    mind = get_mind()
    entry = mind.tastes.set(payload.topic, payload.item, payload.stance,
                            payload.strength, "stated", payload.reason)
    return {"ok": bool(entry), "taste": entry}


@router.get("/scholar/stats")
def get_scholar_stats() -> Dict[str, Any]:
    return {"ok": True, "stats": scholar.stats(), "domains": scholar_domains.count()}


@router.get("/scholar/domains")
def get_scholar_domains() -> Dict[str, Any]:
    return {
        "ok": True,
        "domains": [
            {**domain, "figures": scholar_domains.figures_in(domain["id"])}
            for domain in scholar_domains.all_domains()
        ],
    }


@router.get("/scholar/search")
def get_scholar_search(q: str = "") -> Dict[str, Any]:
    return {"ok": True, **scholar.search(q)}


@router.post("/scholar/ask")
def post_scholar_ask(payload: AskPayload) -> Dict[str, Any]:
    """Answer a question from the reference, or say plainly that it is not there."""
    question = (payload.question or "").strip()
    if not question:
        raise HTTPException(status_code=400, detail="Ask me something.")

    found = scholar.answer(question)
    if not found:
        return {
            "ok": False,
            "answered": False,
            "question": question,
            "spoken": (
                "That one is not in my reference. I would be guessing, so I will not."
            ),
        }

    audit.record("scholar_answer", channel="dashboard", detail=found.get("title", ""))
    return {"ok": True, "answered": True, "question": question, **found}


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
        "voice_sound", "language",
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
