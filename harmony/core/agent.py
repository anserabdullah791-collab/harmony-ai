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
from ..security.audit import audit
from ..security.guard import guard
from ..skills.base import SkillResult
from ..skills.registry import registry
from . import brain, personality
from .memory import Memory


class HarmonyAgent:
    def __init__(self) -> None:
        self.memory = Memory()
        self._listeners: List[Callable[[Dict[str, Any]], None]] = []
        self._lock = threading.RLock()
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

    def sleep(self) -> None:
        self._awake = False
        self._emit("state", {"awake": False})
        audit.record("sleep", detail="Harmony put to sleep")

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

        intent = brain.parse(text)

        if intent.kind == "chat":
            return self._reply(text, "", channel, intent.reply or personality.greeting())

        if intent.kind == "unknown":
            return self._reply(text, "", channel, intent.reply or personality.unknown())

        if intent.kind == "confirm":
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
        return result

    def _finish(self, text: str, skill: str, result: SkillResult, channel: str) -> Dict[str, Any]:
        self._emit(
            "result",
            {"skill": skill, "ok": result.ok, "message": result.message, "data": result.data},
        )
        return self._reply(text, skill, channel, result.spoken or result.message, result=result)

    # -- memory -----------------------------------------------------------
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
