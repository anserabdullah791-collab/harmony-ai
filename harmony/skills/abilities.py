"""
Abilities skill — teaching her something new, by voice.

The flow is deliberately two-step, and the pause is the point:

    him:   create an ability that tells me the time in Tokyo
    her:   Drafted tokyo_time. It will fire on "tokyo time". Shall I install it?
    him:   yes
    her:   Installed tokyo_time. It is live now.

A single sentence that both writes code into her source and activates it is a
sentence that could be tricked. Two steps mean he always sees what is about to
be installed, and the second step is his.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from .. import abilities
from .base import Risk, Skill, SkillResult, SkillSpec

PENDING = Path("harmony/data/ability_pending.json")


def _save_pending(draft: Dict[str, Any]) -> None:
    PENDING.parent.mkdir(parents=True, exist_ok=True)
    PENDING.write_text(json.dumps(draft, indent=2), encoding="utf-8")


def _load_pending() -> Dict[str, Any]:
    if not PENDING.exists():
        return {}
    try:
        return json.loads(PENDING.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _clear_pending() -> None:
    try:
        PENDING.unlink()
    except OSError:
        pass


class AbilitiesSkill(Skill):
    spec = SkillSpec(
        name="abilities",
        description="Create, install, edit and remove her own new abilities",
        risk=Risk.HIGH,
        examples=[
            "what abilities do you have",
            "create an ability that tells me the time in Tokyo",
            "install it",
            "cancel that ability",
            "delete word_count",
            "show me the code of word_count",
            "turn off word_count",
        ],
    )

    def run(self, action: str = "list", **kwargs: Any) -> SkillResult:
        action = (action or "list").strip().lower()

        handlers = {
            "list": self._list,
            "create": self._create,
            "draft": self._create,
            "install": self._install,
            "confirm": self._install,
            "cancel": self._cancel,
            "remove": self._remove,
            "delete": self._remove,
            "enable": self._enable,
            "disable": self._disable,
            "source": self._source,
            "run": self._run,
        }

        handler = handlers.get(action)
        if not handler:
            return SkillResult(False, f"I don't have a '{action}' ability action.",
                               spoken="I'm not sure what you want me to do with abilities.")
        return handler(**kwargs)

    # -- reading -----------------------------------------------------------

    def _list(self, **kwargs: Any) -> SkillResult:
        found = abilities.discover()
        if not found:
            spoken = ("I have no abilities installed yet. Say 'create an ability "
                      "that...' and I'll write one.")
            return SkillResult(True, spoken, data={"abilities": []}, spoken=spoken)

        live = [a for a in found.values() if not a.error]
        broken = [a for a in found.values() if a.error]

        names = ", ".join(sorted(a.name for a in live))
        spoken = f"{len(live)} abilit{'y' if len(live) == 1 else 'ies'}: {names}."
        if broken:
            spoken += f" {len(broken)} of them are broken and need fixing."

        return SkillResult(True, spoken, data={
            "abilities": [a.as_dict() for a in found.values()],
            "pending": _load_pending().get("name") or "",
        }, spoken=spoken)

    def _source(self, name: str = "", **kwargs: Any) -> SkillResult:
        result = abilities.source(name)
        if not result.get("ok"):
            return SkillResult(False, result.get("message", "Not found."),
                               spoken=result.get("message", "I couldn't find it."))
        spoken = (f"{result['name']} is {len(result['code'].splitlines())} lines. "
                  f"It's open in the dashboard if you want to read it.")
        return SkillResult(True, spoken, data=result, spoken=spoken)

    # -- creating ----------------------------------------------------------

    def _create(self, description: str = "", name: str = "",
                risk: str = "low", **kwargs: Any) -> SkillResult:
        if not description:
            return SkillResult(False, "What should the ability do?",
                               spoken="What should the new ability do?")

        try:
            draft = abilities.draft(description, name=name, risk=risk)
        except abilities.AbilityError as exc:
            return SkillResult(False, str(exc), spoken=str(exc))

        _save_pending(draft)

        plain = draft.get("triggers_spoken") or draft["triggers"]
        triggers = " or ".join(f'"{t}"' for t in plain[:2])
        spoken = (
            f"Drafted {draft['name']}. It will fire when you say {triggers}. "
            f"{draft['note']} Shall I install it?"
        )

        return SkillResult(True, spoken, data={
            "draft": {k: v for k, v in draft.items() if k != "code"},
            "code": draft["code"],
        }, spoken=spoken)

    def _install(self, name: str = "", **kwargs: Any) -> SkillResult:
        pending = _load_pending()
        if not pending:
            return SkillResult(False, "There is no draft waiting.",
                               spoken="There's no draft waiting to be installed.")

        if name and name.strip().lower() != pending.get("name"):
            return SkillResult(False, f"The waiting draft is {pending.get('name')}.",
                               spoken=f"The draft waiting is {pending.get('name')}, not {name}.")

        try:
            result = abilities.install(pending)
        except abilities.AbilityError as exc:
            _clear_pending()
            return SkillResult(False, str(exc), spoken=str(exc))

        _clear_pending()
        return SkillResult(True, result["message"], data=result,
                           spoken=f"Installed {result['name']}. It is live now, on my word.")

    def _cancel(self, **kwargs: Any) -> SkillResult:
        pending = _load_pending()
        _clear_pending()
        if not pending:
            return SkillResult(True, "Nothing was waiting.", spoken="Nothing was waiting.")
        return SkillResult(True, "Draft discarded.",
                           spoken=f"Discarded {pending.get('name')}. Nothing was installed.")

    # -- managing ----------------------------------------------------------

    def _remove(self, name: str = "", **kwargs: Any) -> SkillResult:
        if not name:
            return SkillResult(False, "Which ability?", spoken="Which ability should I delete?")
        result = abilities.remove(name)
        return SkillResult(result["ok"], result["message"],
                           spoken=result["message"])

    def _enable(self, name: str = "", **kwargs: Any) -> SkillResult:
        result = abilities.set_enabled(name, True)
        return SkillResult(result["ok"], result["message"], spoken=result["message"])

    def _disable(self, name: str = "", **kwargs: Any) -> SkillResult:
        result = abilities.set_enabled(name, False)
        return SkillResult(result["ok"], result["message"], spoken=result["message"])

    def _run(self, name: str = "", text: str = "", **kwargs: Any) -> SkillResult:
        if not name:
            return SkillResult(False, "Which ability?", spoken="Which ability?")
        result = abilities.execute(name, text)
        return SkillResult(result.get("ok", False), result.get("message", ""),
                           data=result.get("data") or {},
                           spoken=result.get("spoken") or result.get("message", ""))
