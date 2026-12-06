"""
The agent — Harmony's hands.

This module is the only place that executes skills. Everything flows through:

    handle(text, channel) -> Intent -> Guard -> Skill -> SkillResult

and every step is written to the audit log.
"""

from __future__ import annotations

import threading
import time
from typing import Any, Callable, Dict, List, Optional

from .. import config
from ..i18n import languages as i18n_languages
from ..mind import get as get_mind
from ..i18n import lexicon
from ..security.audit import audit
from ..security.guard import guard
from ..skills.base import SkillResult
from ..skills.registry import registry
from ..voice.audio import Clip
from ..voice.voiceprint import Voiceprint
from . import brain, personality
from .memory import Memory


class HarmonyAgent:
    def __init__(self) -> None:
        self.memory = Memory()
        self._listeners: List[Callable[[Dict[str, Any]], None]] = []
        self._lock = threading.RLock()

        # Voice gate -----------------------------------------------------
        threshold = config.get("voiceprint_threshold")
        self.voiceprint = Voiceprint(
            config.DATA_DIR / "voiceprint.json",
            threshold=float(threshold) if threshold else None,
        )
        self._locked: bool = bool(self.voiceprint.enrolled and config.get("voice_gate", True))
        self._last_verified: float = 0.0
        self._last_speaker: Optional[str] = None
        self._awake = True
        self._started_at = time.time()

    # -- dashboard event bus ---------------------------------------------
    def subscribe(self, callback: Callable[[Dict[str, Any]], None]) -> None:
        with self._lock:
            self._listeners.append(callback)

    def unsubscribe(self, callback: Callable[[Dict[str, Any]], None]) -> None:
        with self._lock:
            if callback in self._listeners:
                self._listeners.remove(callback)

    def _emit(self, event: str, payload: Dict[str, Any]) -> None:
        message = {"event": event, "at": time.time(), **payload}
        with self._lock:
            listeners = list(self._listeners)
        for listener in listeners:
            try:
                listener(message)
            except Exception:
                continue

    # -- state -----------------------------------------------------------
    @property
    def awake(self) -> bool:
        return self._awake

    def wake(self) -> None:
        self._awake = True
        self._emit("state", {"awake": True})
        audit.record("wake", detail="Harmony woken")

        # Waking is when time catches up with her: mood settles toward baseline,
        # drives move, and she notices how long she has been alone.
        try:
            mind = get_mind()
            mind.state.tick()
            line = mind.greet()
            if line:
                self._emit("spoken", {"text": line})
        except Exception:
            pass

    def sleep(self) -> None:
        self._awake = False
        self._emit("state", {"awake": False})
        audit.record("sleep", detail="Harmony put to sleep")

    # -- voice gate -------------------------------------------------------
    @property
    def is_locked(self) -> bool:
        """Locked means: a voiceprint exists and the boss has not yet spoken."""
        if not config.get("voice_gate", True):
            return False
        if not self.voiceprint.enrolled:
            return False
        return self._locked

    def lock(self, reason: str = "Locked by command.") -> None:
        self._locked = True
        self._emit("lock", {"locked": True, "reason": reason})
        audit.record("lock", detail=reason)

    def unlock(self, score: float, source: str = "voice") -> None:
        self._locked = False
        self._last_verified = time.time()
        self._last_speaker = self.voiceprint.owner_name
        self._emit("unlock", {"locked": False, "score": round(score, 4), "source": source})
        audit.record("unlock", detail=f"Voice verified (score {score:.3f}) via {source}")

    def verify_and_unlock(self, clip: Clip) -> Dict[str, Any]:
        """Check a recording against the voiceprint and open the gate if it matches."""
        result = self.voiceprint.verify(clip)
        if result.matched:
            self.unlock(result.score)
        else:
            self.lock("Voice did not match the enrolled owner.")
            audit.record("voice_rejected", detail=f"score {result.score:.3f}", ok=False)
        return result.as_dict()

    def _auto_lock_check(self) -> None:
        """Re-lock after a stretch of silence, so an open gate does not stay open."""
        if not self.voiceprint.enrolled or self._locked:
            return
        minutes = float(config.get("auto_lock_minutes", 15) or 0)
        if minutes <= 0:
            return
        if time.time() - self._last_verified > minutes * 60:
            self.lock("Auto-locked after inactivity.")

    def status(self) -> Dict[str, Any]:
        pending = guard.pending()
        return {
            "awake": self._awake,
            "uptime_seconds": int(time.time() - self._started_at),
            "owner": config.get("owner_name"),
            "assistant": config.get("assistant_name"),
            "voice_only": config.get("voice_only"),
            "trust_mode": config.get("trust_mode"),
            "pending_confirmation": (
                {"skill": pending.skill, "description": pending.description}
                if pending else None
            ),
            "locked": self.is_locked,
            "voiceprint": self.voiceprint.summary(),
            "last_verified_at": self._last_verified or None,
            "skills": registry.describe(),
        }

    # -- main entry point -------------------------------------------------
    def handle(self, text: str, channel: str = "voice") -> Dict[str, Any]:
        text = (text or "").strip()
        if not text:
            return self._reply("", "", channel, personality.unknown())

        self.memory.add_turn("user", text)
        audit.record("command", channel=channel, detail=text)
        self._emit("user", {"text": text, "channel": channel})

        self._auto_lock_check()

        # The voice gate sits above everything except the lock command itself.
        lowered = text.lower().strip().rstrip(".!")

        if lowered in {"lock", "lock yourself", "lock up", "harmony lock",
                       "lock down", "lockdown"}:
            if not self.voiceprint.enrolled:
                return self._reply(text, "", channel,
                                   "There's no voiceprint enrolled yet, so there's nothing to lock against.")
            self.lock("Locked by voice command.")
            return self._reply(text, "", channel,
                               "Locked. Only your voice opens me again.")

        if self.is_locked:
            audit.record("locked_refusal", channel=channel, detail=text, ok=False)
            return self._reply(
                text, "", channel,
                "I'm locked. I only open for your voice, Boss — say something and I'll check."
            )

        if not self._awake:
            return self._reply(text, "", channel, "I'm asleep, Boss. Wake me first.")

        # A pending confirmation takes priority over everything else.
        pending = guard.pending()
        if pending:
            if guard.is_confirmation(text):
                guard.clear_pending()
                result = self._execute(pending.skill, pending.args, channel)
                return self._finish(text, pending.skill, result, channel)

            if guard.is_cancellation(text):
                guard.clear_pending()
                audit.record("cancelled", channel=channel, detail=pending.description)
                return self._reply(
                    text, "", channel,
                    f"Cancelled, Boss. I won't run that.",
                )

            # Anything else clears the pending action and is parsed normally.
            guard.clear_pending()

        # Her inner life gets first refusal on anything about herself, and
        # registers what his words did to her before any work is attempted.
        mind = get_mind()
        appraisal_seen = mind.observe(text)

        # Parsed before the small talk, so a taught ability can win over her
        # musing without ever being able to shadow a real command.
        intent = brain.parse(text)

        social = mind.social(text)
        if social and social.get("reply"):
            if intent.kind in {"unknown", "chat"}:
                taught = self._try_ability(text, channel)
                if taught:
                    return taught
            audit.record("mind", channel=channel, detail=social["reply"][:120])
            return self._reply(text, "mind", channel, social["reply"])

        if intent.kind == "chat":
            return self._reply(text, "", channel, intent.reply or personality.greeting())

        if intent.kind == "scholar":
            audit.record("scholar_answer", channel=channel,
                         detail=(intent.args or {}).get("title", "") or text)
            return self._reply(text, "scholar", channel,
                               intent.reply or personality.unknown())

        if intent.kind == "unknown":
            # A taught ability gets first refusal on anything built in does not
            # already handle. This is the line that makes an installed ability
            # actually live rather than merely present.
            taught = self._try_ability(text, channel)
            if taught:
                return taught

            language = str(config.get("language", "en-US"))
            if lexicon.base(language) != "en":
                return self._reply(text, "", channel,
                                   intent.reply or lexicon.reply("unknown", language))

            # She thinks about it rather than shrugging. The deliberation
            # engine decides between admitting ignorance and asking what he
            # actually meant.
            thought = mind.reply(text)
            return self._reply(text, "mind", channel, thought["reply"])

        if intent.kind == "confirm":
            # A drafted ability is waiting on exactly this word.
            try:
                from ..skills.abilities import AbilitiesSkill

                installed = AbilitiesSkill().run(action="install")
                if installed.ok:
                    return self._reply(text, "abilities", channel, installed.spoken)
            except Exception:  # noqa: BLE001
                pass

            return self._reply(
                text, "", channel,
                "There's nothing waiting on your confirmation, Boss.",
            )

        if intent.kind == "cancel":
            return self._reply(text, "", channel, "Nothing to cancel, Boss.")

        if intent.kind != "action" or not intent.skill:
            return self._reply(text, "", channel, personality.unknown())

        # Memory is handled inline because it is not a registered skill class.
        if intent.skill == "memory":
            return self._handle_memory(text, intent, channel)

        decision = guard.evaluate(
            intent.skill,
            intent.args,
            channel=channel,
            description=intent.description or intent.skill,
        )

        if not decision.allow:
            if decision.needs_confirmation:
                spoken = personality.confirmation_prompt(intent.description or intent.skill)
                audit.record(
                    "confirm_requested", channel=channel,
                    detail=intent.description or intent.skill,
                    payload={"skill": intent.skill},
                )
                self._emit("confirm", {"skill": intent.skill, "description": intent.description})
                return self._reply(text, "", channel, spoken)
            audit.record("blocked", channel=channel, detail=decision.reason, ok=False)
            return self._reply(text, "", channel, decision.reason)

        result = self._execute(intent.skill, intent.args, channel)
        return self._finish(text, intent.skill, result, channel)

    # -- execution --------------------------------------------------------
    def _execute(self, skill_name: str, args: Dict[str, Any], channel: str) -> SkillResult:
        skill = registry.get(skill_name)
        if skill is None:
            return SkillResult(False, f"I don't have a skill called {skill_name}, Boss.")

        self._emit("thinking", {"skill": skill_name})
        try:
            result = skill.run(**args)
        except TypeError as exc:
            result = SkillResult(False, f"I couldn't run that, Boss: {exc}")
        except Exception as exc:
            result = SkillResult(False, f"Something went wrong, Boss: {exc}")

        audit.record(
            "action",
            channel=channel,
            detail=result.message[:500],
            payload={"skill": skill_name, "args": args, "ok": result.ok},
            ok=result.ok,
        )

        # Doing something changes her. Success eases her, failure makes her
        # want to be more careful next time.
        try:
            get_mind().after_action(skill_name, result.ok, result.message[:200])
        except Exception:
            pass

        return result

    def _finish(self, text: str, skill: str, result: SkillResult, channel: str) -> Dict[str, Any]:
        self._emit(
            "result",
            {"skill": skill, "ok": result.ok, "message": result.message, "data": result.data},
        )
        return self._reply(text, skill, channel, result.spoken or result.message, result=result)

    # -- memory -----------------------------------------------------------
    def _try_ability(self, text: str, channel: str):
        """
        Run a user-taught ability if one claims this sentence.

        Failures are swallowed into a reply rather than raised, because a broken
        ability must never be able to stop her answering.
        """
        try:
            from .. import abilities

            ability = abilities.match(text)
            if not ability:
                return None

            result = abilities.execute(ability.name, text)
            audit.record("ability", channel=channel,
                         detail=f"{ability.name}: {result.get('message', '')[:120]}")
            return self._reply(
                text, "abilities", channel,
                result.get("spoken") or result.get("message") or "Done.",
            )
        except Exception:  # noqa: BLE001
            return None

    def _handle_memory(self, text: str, intent: brain.Intent, channel: str) -> Dict[str, Any]:
        action = intent.args.get("action", "recall")

        if action == "remember":
            fact = (intent.args.get("fact") or "").strip()
            if not fact:
                return self._reply(text, "memory", channel, "Remember what exactly, Boss?")
            entry = self.memory.remember(fact)
            audit.record("memory_save", channel=channel, detail=fact)
            return self._reply(text, "memory", channel, f"Got it, Boss. I'll remember that.")

        if action == "recall":
            facts = self.memory.recall()
            if not facts:
                return self._reply(text, "memory", channel, "I don't have anything stored yet, Boss.")
            spoken = "Here's what I remember: " + "; ".join(f["fact"] for f in facts[-10:])
            return self._reply(text, "memory", channel, spoken)

        if action == "forget":
            query = (intent.args.get("query") or "").strip().lower()
            matches = [f for f in self.memory.recall() if query and query in f["fact"].lower()]
            if not matches:
                return self._reply(text, "memory", channel, "I couldn't find that in my memory, Boss.")
            for m in matches:
                self.memory.forget(m["id"])
            audit.record("memory_forget", channel=channel, detail=query)
            return self._reply(text, "memory", channel, f"Forgotten, Boss.")

        return self._reply(text, "memory", channel, "I didn't follow that, Boss.")

    # -- reply helper -----------------------------------------------------
    def _reply(
        self,
        text: str,
        skill: str,
        channel: str,
        spoken: str,
        result: Optional[SkillResult] = None,
    ) -> Dict[str, Any]:
        self.memory.add_turn("assistant", spoken)
        self._emit("harmony", {"text": spoken, "skill": skill})
        return {
            "ok": result.ok if result else True,
            "spoken": spoken,
            "text": spoken,
            "skill": skill,
            "data": result.data if result else {},
        }


agent = HarmonyAgent()
