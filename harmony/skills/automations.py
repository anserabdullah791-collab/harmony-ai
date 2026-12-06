"""
Automations skill — alarms and reminders, by voice.

"Wake me at six" is the whole specification. What it needs underneath is a clock
parser that reads how he actually talks ("six", "6:30 am", "6 baje", "in 20
minutes", "every weekday at 7"), and an honest statement of where the alarm will
actually sound, because a MacBook that is asleep does not ring.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from .. import automations
from ..automations import engine
from .base import Risk, Skill, SkillResult, SkillSpec


class AutomationsSkill(Skill):
    spec = SkillSpec(
        name="automations",
        description="Alarms, reminders and routines that actually fire",
        risk=Risk.LOW,
        examples=[
            "wake me at six",
            "set an alarm for 6:30 am",
            "remind me to call Ali at 5pm",
            "every weekday at 7 in the morning",
            "what alarms do I have",
            "delete my wake up alarm",
        ],
    )

    def run(self, action: str = "list", **kwargs: Any) -> SkillResult:
        action = (action or "list").strip().lower()
        handlers = {
            "add": self._add, "create": self._add, "set": self._add,
            "alarm": self._add, "remind": self._add, "reminder": self._add,
            "list": self._list, "show": self._list,
            "remove": self._remove, "delete": self._remove, "cancel": self._remove,
            "enable": self._enable, "disable": self._disable,
            "status": self._status, "capability": self._capability,
        }
        handler = handlers.get(action)
        if not handler:
            return SkillResult(False, f"I don't know the action {action}.",
                               spoken="I'm not sure what to do with alarms there.")
        return handler(**kwargs)

    # -- creating ----------------------------------------------------------

    def _add(self, text: str = "", label: str = "", at: str = "",
             kind: str = "alarm", **kwargs: Any) -> SkillResult:
        sentence = text or kwargs.get("sentence") or ""

        relative = automations.parse_relative(sentence)
        clock = automations.parse_clock(sentence)
        days = automations.parse_days(sentence)

        if relative and not at:
            at = f"{relative.hour:02d}:{relative.minute:02d}"
            day = relative.date().isoformat()
            when_label = f"in {sentence.split('in')[-1].strip()}" if "in" in sentence else "shortly"
        else:
            day = ""

        if not at and not clock:
            return SkillResult(
                False, "What time?",
                spoken="What time should I set it for? Say something like six, or half past six.",
            )

        hour, minute = clock if clock else (0, 0)
        if not at:
            at = f"{hour:02d}:{minute:02d}"

        # A bare "6" for a wake-up means morning; for a reminder it means evening
        # if the morning has passed. This is the one place guessing is kind.
        if not day and not days:
            today = date.today()
            from datetime import datetime

            now = datetime.now().astimezone()
            try:
                h, m = (int(x) for x in at.split(":"))
            except ValueError:
                h, m = 6, 0
            candidate = now.replace(hour=h, minute=m, second=0, microsecond=0)
            if candidate <= now and "wake" not in sentence.lower() and h < 12:
                at = f"{h + 12:02d}:{m:02d}"

        if not label:
            label = self._label_from(sentence, kind)

        try:
            created = automations.add(
                label=label, at=at, kind=kind, days=days, date=day,
                action="speak", message=sentence,
            )
        except ValueError as exc:
            return SkillResult(False, str(exc), spoken=str(exc))

        engine.start()

        repeat = ""
        if created.days:
            repeat = " every " + ", ".join(
                automations.DAYS[i] for i in created.days
            ) if len(created.days) < 7 else " every day"

        nxt = automations.next_fire_time(created)
        spoken = (f"Set. {created.label} at {created.at}{repeat}. "
                  f"Next is {self._pretty(nxt)}. I'll ring on the MacBook and in the "
                  f"dashboard, but I can't set your phone's own alarm.")
        return SkillResult(True, spoken, data={"automation": created.as_dict()},
                           spoken=spoken)

    @staticmethod
    def _label_from(sentence: str, kind: str) -> str:
        lowered = sentence.lower()
        if "wake" in lowered:
            return "Wake up"
        if "remind" in lowered:
            import re

            m = re.search(r"remind\s+me\s+(?:to\s+|that\s+)?(.+?)(?:\s+(?:at|by|in)\b|$)",
                          sentence, re.I)
            if m and m.group(1).strip():
                # Keep his capitalisation: "Call Ali" must not become "Call ali".
                label = m.group(1).strip()[:60]
                return label[0].upper() + label[1:]
        return "Reminder" if kind == "reminder" else "Alarm"

    @staticmethod
    def _pretty(iso: str) -> str:
        if not iso:
            return "not scheduled"
        from datetime import datetime

        try:
            when = datetime.fromisoformat(iso)
        except ValueError:
            return iso
        return when.strftime("%A %d %B at %H:%M")

    # -- reading -----------------------------------------------------------

    def _list(self, **kwargs: Any) -> SkillResult:
        rows = automations.list_all()
        if not rows:
            spoken = "No alarms yet. Say 'wake me at six' and I'll set one."
            return SkillResult(True, spoken, data={"automations": []}, spoken=spoken)

        parts = []
        for row in rows[:6]:
            state = "" if row["enabled"] else " (off)"
            parts.append(f"{row['label']} at {row['at']}{state}")

        spoken = f"{len(rows)} set: " + "; ".join(parts) + "."
        return SkillResult(True, spoken, data={"automations": rows}, spoken=spoken)

    def _status(self, **kwargs: Any) -> SkillResult:
        state = engine.status()
        spoken = (f"{state['count']} automations, {state['enabled']} on. "
                  f"Next: {state['next_label'] or 'nothing'}.")
        return SkillResult(True, spoken, data=state, spoken=spoken)

    def _capability(self, **kwargs: Any) -> SkillResult:
        spoken = automations.describe_capability()
        return SkillResult(True, spoken, spoken=spoken)

    # -- managing ----------------------------------------------------------

    def _remove(self, name: str = "", **kwargs: Any) -> SkillResult:
        identifier = name or kwargs.get("label") or ""
        if not identifier:
            return SkillResult(False, "Which one?", spoken="Which alarm should I delete?")
        result = automations.remove(identifier)
        return SkillResult(result["ok"], result["message"], spoken=result["message"])

    def _enable(self, name: str = "", **kwargs: Any) -> SkillResult:
        result = automations.set_enabled(name, True)
        return SkillResult(result["ok"], result["message"], spoken=result["message"])

    def _disable(self, name: str = "", **kwargs: Any) -> SkillResult:
        result = automations.set_enabled(name, False)
        return SkillResult(result["ok"], result["message"], spoken=result["message"])
