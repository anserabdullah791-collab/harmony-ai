"""
The command guard.

This is the single chokepoint between "Harmony heard something" and
"Harmony does something". It decides:

  1. Did this command come from an allowed channel?
  2. Is the target skill enabled?
  3. Does the risk level require confirmation?
  4. Is there a pending confirmation that this message answers?
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

from .. import config
from ..skills.base import Risk
from ..skills.registry import registry


@dataclass
class PendingAction:
    skill: str
    args: Dict[str, Any]
    description: str
    created_at: float
    expires_at: float


@dataclass
class GuardDecision:
    allow: bool
    needs_confirmation: bool = False
    reason: str = ""
    pending: Optional[PendingAction] = None


class Guard:
    def __init__(self) -> None:
        self._pending: Optional[PendingAction] = None
        self._lock = threading.RLock()

    # -- channel ----------------------------------------------------------
    def channel_allowed(self, channel: str) -> bool:
        """When voice_only is on, only the voice channel may issue commands."""
        if not config.get("voice_only", True):
            return True
        return channel == "voice"

    # -- pending confirmations -------------------------------------------
    def pending(self) -> Optional[PendingAction]:
        with self._lock:
            if self._pending and time.time() > self._pending.expires_at:
                self._pending = None
            return self._pending

    def clear_pending(self) -> None:
        with self._lock:
            self._pending = None

    def _set_pending(self, skill: str, args: Dict[str, Any], description: str) -> PendingAction:
        window = int(config.get("confirmation_window_seconds", 30))
        action = PendingAction(
            skill=skill,
            args=args,
            description=description,
            created_at=time.time(),
            expires_at=time.time() + window,
        )
        with self._lock:
            self._pending = action
        return action

    # -- the decision -----------------------------------------------------
    def evaluate(
        self,
        skill_name: str,
        args: Dict[str, Any],
        channel: str = "voice",
        description: str = "",
    ) -> GuardDecision:
        if not self.channel_allowed(channel):
            return GuardDecision(
                allow=False,
                reason=(
                    "I only take commands by voice, Boss. "
                    "That came in another way, so I'm not acting on it."
                ),
            )

        if not registry.is_enabled(skill_name):
            return GuardDecision(
                allow=False,
                reason=f"The {skill_name} skill is switched off in your dashboard, Boss.",
            )

        risk = self.effective_risk(skill_name, args)
        trust = bool(config.get("trust_mode", False))
        confirm_required = bool(config.get("confirm_risky_actions", True))

        needs_confirm = (
            confirm_required
            and not trust
            and risk in (Risk.MEDIUM, Risk.HIGH)
        )

        if needs_confirm:
            action = self._set_pending(skill_name, args, description or skill_name)
            return GuardDecision(
                allow=False,
                needs_confirmation=True,
                reason=f"{description or skill_name} needs your confirmation.",
                pending=action,
            )

        return GuardDecision(allow=True)

    @staticmethod
    def effective_risk(skill_name: str, args: Dict[str, Any]) -> Risk:
        """
        Refine a skill's declared risk using the specific action requested.

        Reading the time should not need a confirmation; deleting a file
        absolutely should. This keeps Harmony calm for safe work and careful
        for anything that changes state.
        """
        base = registry.risk_of(skill_name)

        if skill_name == "system":
            safe_actions = {"time", "info", "battery"}
            action = str(args.get("action", "")).lower()
            if action in safe_actions:
                return Risk.LOW

        if skill_name == "vault":
            # Reading a sealed project is as sensitive as writing one.
            return Risk.HIGH

        if skill_name == "abilities":
            # Writing a draft touches nothing live. Installing it puts code into
            # her own source, and deleting or running one is a real change.
            action = str(args.get("action", "")).lower()
            if action in {"install", "confirm", "remove", "delete", "run"}:
                return Risk.HIGH
            return Risk.LOW

        if skill_name == "camera":
            # "Take a photo" is not an ambiguous request, so asking "shall I?"
            # afterwards is theatre. A clip is continuous, so that one asks.
            action = str(args.get("action", "photo")).lower()
            if action in {"video", "record", "clip"}:
                return Risk.MEDIUM
            return Risk.LOW

        if skill_name == "harmony":
            # Changing her voice or language is reversible in one word. Editing
            # her own source is not, so that stays behind a confirmation.
            action = str(args.get("action", "")).lower()
            sub = str(args.get("sub", "")).lower()
            if action == "self" and sub in {"propose", "apply", "commit", "change"}:
                return Risk.HIGH
            return Risk.LOW

        if skill_name == "apps":
            # Reading mail, a calendar or a repo list changes nothing, so it
            # should not interrupt the boss with a confirmation prompt. Sending,
            # posting and publishing still do.
            action = str(args.get("action", "")).lower()
            read_only = {
                "status", "list", "search", "read", "today", "upcoming",
                "repos", "issues", "notifications", "commits", "channels",
                "history", "me", "guilds", "profile", "media", "now_playing",
                "tasks", "unread_count", "freebusy",
            }
            if action in read_only:
                return Risk.LOW

        if skill_name == "terminal":
            command = str(args.get("command", "")).strip()
            read_only_prefixes = (
                "ls", "pwd", "whoami", "date", "uptime", "df", "du", "ps",
                "cat", "head", "tail", "wc", "grep", "which", "echo",
                "uname", "sw_vers", "git status",
            )
            if any(command.startswith(p) for p in read_only_prefixes):
                return Risk.LOW

        return base

    # -- confirmation replies --------------------------------------------
    @staticmethod
    def is_confirmation(text: str) -> bool:
        t = (text or "").strip().lower()
        yes = ("yes", "yeah", "yep", "do it", "go ahead", "confirm", "sure", "okay do it", "haan", "han")
        return any(t == y or t.startswith(y + " ") or t.startswith(y + ",") for y in yes)

    @staticmethod
    def is_cancellation(text: str) -> bool:
        t = (text or "").strip().lower()
        no = ("no", "cancel", "stop", "don't", "dont", "abort", "never mind", "nahi")
        return any(t == n or t.startswith(n + " ") or t.startswith(n + ",") for n in no)


guard = Guard()
