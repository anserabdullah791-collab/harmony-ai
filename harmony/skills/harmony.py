"""
Harmony skill — voice control over herself.

Everything she can do from the dashboard, he should be able to say. That was the
gap this closes: the dashboard could change her voice, switch her language, show
her mind and read her security posture, but her mouth could not.

Actions:

    voice       list or change the five sounds
    language    list or change the language she listens and replies in
    mind        feelings, favourites, regrets, story, or think about something
    forge       projects, build, check
    self        integrity, propose a change, apply it, commit
    security    the fortress posture
    connections which apps are wired and which are connected
    settings    read or change a small set of safe keys
    dashboard   which page to open
    shutdown    go quiet

The settings action is deliberately limited to a whitelist. A voice command
that could rewrite any config key is a voice command that could rewrite the
voiceprint threshold, and that is not a door worth opening.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .. import config
from ..i18n import languages as i18n
from ..voice import profiles as voice_profiles
from .base import Risk, Skill, SkillResult, SkillSpec


# Keys a spoken command may change. Anything else is dashboard-only.
SPEAKABLE_SETTINGS = {
    "speech_rate", "speak_responses", "camera_enabled", "wake_word",
    "require_wake_word", "confirm_risky_actions", "trust_mode",
    "listen_timeout_seconds",
}


class HarmonySkill(Skill):
    spec = SkillSpec(
        name="harmony",
        description="Control Harmony herself: her voice, her language, her mind, her code",
        risk=Risk.MEDIUM,
        examples=[
            "change your voice to Nova",
            "which voices do you have",
            "speak in Urdu",
            "how do you feel",
            "what do you regret",
            "open Forge",
            "build me a website",
            "check your own code",
            "what is your security status",
            "which apps are connected",
            "turn off the camera",
            "shut down",
        ],
    )

    def run(self, action: str = "status", **kwargs: Any) -> SkillResult:
        action = (action or "status").strip().lower()

        handlers = {
            "voice": self._voice,
            "sound": self._voice,
            "language": self._language,
            "mind": self._mind,
            "forge": self._forge,
            "self": self._self,
            "security": self._security,
            "connections": self._connections,
            "settings": self._settings,
            "dashboard": self._dashboard,
            "shutdown": self._shutdown,
        }

        handler = handlers.get(action)
        if not handler:
            return SkillResult(False, f"I don't have a '{action}' action on myself.",
                               spoken="I'm not sure what you want me to change.")
        return handler(**kwargs)

    # -- voice -------------------------------------------------------------

    def _voice(self, profile: str = "", preview: bool = False,
               **kwargs: Any) -> SkillResult:
        profiles = voice_profiles.all_profiles()

        if not profile:
            current = config.get("voice_sound", "aria")
            names = ", ".join(f"{p['name']}" for p in profiles)
            spoken = f"I have five sounds: {names}. I'm using {current.title()} right now."
            return SkillResult(True, spoken, data={"profiles": profiles,
                                                   "current": current}, spoken=spoken)

        wanted = profile.strip().lower()
        match = next(
            (p for p in profiles
             if p["id"] == wanted or p["name"].lower() == wanted
             or wanted in p["name"].lower()),
            None,
        )
        if not match:
            names = ", ".join(p["name"] for p in profiles)
            return SkillResult(False, f"I don't have a voice called {profile}. I have {names}.",
                               spoken=f"I don't have that one. I have {names}.")

        config.save_config({"voice_sound": match["id"]})
        spoken = f"Switched to {match['name']}. {match.get('character', '')}".strip()
        return SkillResult(True, spoken, data={"profile": match}, spoken=spoken)

    # -- language ----------------------------------------------------------

    def _language(self, code: str = "", name: str = "", **kwargs: Any) -> SkillResult:
        if not code and not name:
            current = str(config.get("language", "en-US"))
            info = i18n.get(current)
            spoken = (f"I'm listening in {info['name']}. I have {i18n.count()} languages. "
                      f"Say 'speak in Urdu' or 'speak in English' to change.")
            return SkillResult(True, spoken, data={"current": info,
                                                   "count": i18n.count()}, spoken=spoken)

        target = (code or name).strip()
        wanted = target.lower()

        found = None
        for entry in i18n.all_languages():
            if (entry["code"].lower() == wanted
                    or entry["name"].lower() == wanted
                    or entry.get("native", "").lower() == wanted
                    or wanted in entry["name"].lower()):
                found = entry
                break

        if not found:
            return SkillResult(False, f"I don't have {target} yet.",
                               spoken=f"I don't have {target} yet. Say 'which languages' to hear the list.")

        config.save_config({"language": found["code"]})
        spoken = f"{i18n.greeting(found['code'])} I'm listening in {found['name']} now."
        return SkillResult(True, spoken, data={"language": found}, spoken=spoken)

    # -- mind --------------------------------------------------------------

    def _mind(self, topic: str = "feelings", question: str = "",
              **kwargs: Any) -> SkillResult:
        from ..mind import get as get_mind

        mind = get_mind()
        topic = (topic or "feelings").strip().lower()

        if topic in {"feelings", "feel", "mood", "state"}:
            spoken = mind.state.mood.describe() + " " + mind.state.drives.describe()
            return SkillResult(True, spoken, data=mind.state.snapshot(), spoken=spoken)

        if topic in {"favourites", "favorites", "like", "likes"}:
            spoken = mind.tastes.summary_said()
            return SkillResult(True, spoken, data=mind.tastes.as_dict(), spoken=spoken)

        if topic in {"regret", "regrets", "mistake", "mistakes"}:
            spoken = mind.regret.regret_said()
            return SkillResult(True, spoken, data=mind.regret.stats(), spoken=spoken)

        if topic in {"story", "who", "identity"}:
            spoken = mind.story.who_said(mind.state.days_known, mind.state.interactions)
            return SkillResult(True, spoken, data=mind.story.as_dict(), spoken=spoken)

        if topic in {"think", "thought"} and question:
            result = mind.reply(question)
            return SkillResult(True, result["reply"], data=result, spoken=result["reply"])

        spoken = mind.state.mood.describe()
        return SkillResult(True, spoken, data=mind.state.snapshot(), spoken=spoken)

    # -- forge -------------------------------------------------------------

    def _forge(self, sub: str = "list", project: str = "",
               request: str = "", **kwargs: Any) -> SkillResult:
        from ..forge import workspace

        sub = (sub or "list").strip().lower()
        if sub in {"list", "projects"}:
            projects = workspace.list_projects()
            if not projects:
                return SkillResult(True, "No projects yet.",
                                   spoken="Forge is empty. Tell me what to build and I'll start one.")
            names = ", ".join(p["name"] for p in projects[:8])
            spoken = f"{len(projects)} projects in Forge: {names}."
            return SkillResult(True, spoken, data={"projects": projects}, spoken=spoken)

        if sub in {"build", "generate", "make"} and request:
            from ..forge import coder

            if not project:
                project = workspace.create(_slug(request)).name
            plan = coder.generate(project, request)
            applied = coder.apply_plan(project, plan)
            files = len(applied.get("written", []) or [])
            spoken = f"Built {files} files in {project}. Say 'open Forge' to see them."
            return SkillResult(True, spoken, data={"project": project,
                                                   "applied": applied}, spoken=spoken)

        if sub in {"check", "test"} and project:
            from ..forge import coder

            result = coder.check_project(project)
            ok = bool(result.get("ok"))
            spoken = (f"{project} checks clean." if ok
                      else f"{project} has problems: {result.get('message', '')[:160]}")
            return SkillResult(ok, spoken, data=result, spoken=spoken)

        return SkillResult(True, "Forge is ready.",
                           spoken="Forge is ready. Tell me what to build.")

    # -- self --------------------------------------------------------------

    def _self(self, sub: str = "status", instruction: str = "",
              proposal_id: str = "", message: str = "", **kwargs: Any) -> SkillResult:
        from ..selfmod import integrity, patcher

        sub = (sub or "status").strip().lower()
        if sub in {"status", "integrity", "check"}:
            report = integrity.verify()
            ok = bool(report.get("ok"))
            changed = report.get("changed", []) or []
            if ok:
                spoken = "My own source matches what I last recorded. Nothing has touched me."
            else:
                spoken = (f"{len(changed)} of my files have changed since I last checked. "
                          f"Say 'show me what changed' on the dashboard.")
            return SkillResult(ok, spoken, data=report, spoken=spoken)

        if sub in {"propose", "change"} and instruction:
            proposal = patcher.propose(instruction)
            spoken = (f"I have a proposal: {proposal.summary}. "
                      f"It touches {len(proposal.changes)} files. "
                      f"Say 'apply it' when you've looked at the diff.")
            return SkillResult(True, spoken,
                               data={"proposal_id": proposal.id,
                                     "summary": proposal.summary,
                                     "changes": [c.path for c in proposal.changes]},
                               spoken=spoken)

        if sub in {"apply"} and proposal_id:
            proposal = patcher.load_proposal(proposal_id)
            result = patcher.apply(proposal)
            ok = bool(result.get("ok"))
            spoken = ("Applied. Everything still compiles." if ok
                      else "It broke on apply, so I rolled the whole change back.")
            return SkillResult(ok, spoken, data=result, spoken=spoken)

        if sub in {"commit"}:
            result = patcher.git_commit(message or "Harmony: change from voice command")
            ok = bool(result.get("ok"))
            spoken = "Committed." if ok else "The commit did not go through."
            return SkillResult(ok, spoken, data=result, spoken=spoken)

        return SkillResult(True, "I'm here.",
                           spoken="Tell me what to check or change about myself.")

    # -- security ----------------------------------------------------------

    def _security(self, **kwargs: Any) -> SkillResult:
        from ..security import hardening

        threats = hardening.recent_threats(50)
        blocked = len([t for t in threats if t.get("blocked")])
        token = hardening.auth_required()
        limit = (getattr(hardening.limiter, "limit", None)
                 or int(config.get("rate_limit_per_minute", 120)))

        if threats:
            newest = threats[0]
            spoken = (f"{blocked} blocked of {len(threats)} recent attempts. "
                      f"The last one was {newest.get('kind', 'a request')} "
                      f"from {newest.get('client', 'unknown')}. "
                      f"Rate limit is {limit} a minute, token {'on' if token else 'off'}.")
        else:
            spoken = (f"Nothing has tried to get in. Locked to your local network, "
                      f"{limit} requests a minute, token {'on' if token else 'off'}.")

        return SkillResult(True, spoken, data={
            "threats": len(threats),
            "blocked": blocked,
            "rate_limit": limit,
            "token_required": bool(token),
            "recent": threats[:5],
        }, spoken=spoken)

    # -- connections -------------------------------------------------------

    def _connections(self, **kwargs: Any) -> SkillResult:
        from ..connections import service

        rows = service.catalog()
        connected = [r for r in rows if r.get("connected")]
        wired = [r for r in rows if r.get("wired")]

        if connected:
            names = ", ".join(r["name"] for r in connected)
            spoken = f"{len(connected)} connected: {names}. {len(wired)} of {len(rows)} apps are wired."
        else:
            spoken = (f"Nothing is connected yet. {len(rows)} apps are available and "
                      f"{len(wired)} of them are fully wired.")

        return SkillResult(True, spoken, data={"total": len(rows),
                                               "wired": len(wired),
                                               "connected": len(connected)},
                           spoken=spoken)

    # -- settings ----------------------------------------------------------

    def _settings(self, key: str = "", value: Any = None, **kwargs: Any) -> SkillResult:
        if not key:
            current = {k: config.get(k) for k in sorted(SPEAKABLE_SETTINGS)}
            return SkillResult(True, "Here is what you can change by voice.",
                               data={"settings": current}, spoken="Which setting?")

        key = key.strip().lower()
        if key not in SPEAKABLE_SETTINGS:
            allowed = ", ".join(sorted(SPEAKABLE_SETTINGS))
            return SkillResult(False, f"I can't change {key} by voice.",
                               spoken=f"I can't change that by voice. I can change {allowed}.")

        if value is None:
            return SkillResult(True, f"{key} is {config.get(key)}.",
                               spoken=f"{key} is {config.get(key)}.")

        if isinstance(value, str):
            lowered = value.strip().lower()
            if lowered in {"on", "yes", "true", "enable", "enabled"}:
                value = True
            elif lowered in {"off", "no", "false", "disable", "disabled"}:
                value = False
            else:
                try:
                    value = float(value) if "." in value else int(value)
                except ValueError:
                    pass

        config.save_config({key: value})
        spoken = f"{key.replace('_', ' ')} is now {config.get(key)}."
        return SkillResult(True, spoken, data={"key": key, "value": config.get(key)},
                           spoken=spoken)

    # -- dashboard ---------------------------------------------------------

    def _dashboard(self, page: str = "", **kwargs: Any) -> SkillResult:
        pages = ["console", "voice", "mind", "atlas", "forge", "self",
                 "fortress", "apps", "languages", "settings"]
        page = (page or "").strip().lower()

        if not page:
            return SkillResult(True, "Which page?", data={"pages": pages},
                               spoken="Which page? Console, Voice, Mind, Atlas, Forge, Self, "
                                      "Fortress, Apps, Languages or Settings.")

        if page not in pages:
            return SkillResult(False, f"No {page} page.", data={"pages": pages},
                               spoken=f"There's no {page} page.")

        return SkillResult(True, f"Opening {page.title()}.", data={"page": page},
                           spoken=f"Opening {page.title()}.")

    # -- shutdown ----------------------------------------------------------

    def _shutdown(self, **kwargs: Any) -> SkillResult:
        config.save_config({"voice_only": True})
        return SkillResult(True, "Going quiet.",
                           spoken="Going quiet, Boss. Say my name when you need me.",
                           data={"shutdown": True})


def _slug(text: str) -> str:
    keep = [c.lower() if c.isalnum() else "-" for c in text[:40]]
    slug = "".join(keep).strip("-")
    while "--" in slug:
        slug = slug.replace("--", "-")
    return slug or "project"
