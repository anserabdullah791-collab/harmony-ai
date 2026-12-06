"""
Packs skill — teacher, management, design and construction playbooks.

"Plan a school A to Z" produces a dated, phased plan with deliverables, checklists
and risks, plus the questions only he can answer. It refuses to invent his site,
his class or his budget, because a plan built on invented facts is worse than no
plan.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from .. import packs as pack_library
from .base import Risk, Skill, SkillResult, SkillSpec


class PacksSkill(Skill):
    spec = SkillSpec(
        name="packs",
        description="Teacher, management, design and construction playbooks",
        risk=Risk.LOW,
        examples=[
            "what packs do you have",
            "plan a school A to Z",
            "make me a construction plan for a house",
            "design plan for a brand identity",
            "management plan for my team",
        ],
    )

    def run(self, action: str = "list", **kwargs: Any) -> SkillResult:
        action = (action or "list").strip().lower()
        if action in {"list", "show", "packs"}:
            return self._list(**kwargs)
        return self._plan(**kwargs)

    def _list(self, **kwargs: Any) -> SkillResult:
        rows = pack_library.all_packs()
        names = ", ".join(f"{p.name} ({len(p.phases)} phases)" for p in rows.values())
        spoken = f"Four packs: {names}."
        return SkillResult(True, spoken,
                           data={"packs": [p.as_dict() for p in rows.values()]},
                           spoken=spoken)

    def _plan(self, goal: str = "", pack: str = "", weeks: int = 12,
              text: str = "", **kwargs: Any) -> SkillResult:
        sentence = text or goal or ""

        chosen = pack_library.get(pack) if pack else pack_library.match(sentence)
        if not chosen:
            spoken = ("Which pack? Teacher, management, design or construction. "
                      "Say something like plan a school A to Z.")
            return SkillResult(False, spoken, spoken=spoken)

        if not goal:
            goal = self._goal_from(sentence, chosen.name)

        start = date.today()
        try:
            result = pack_library.plan(chosen, goal, weeks=weeks, start=start)
        except Exception as exc:  # noqa: BLE001
            return SkillResult(False, str(exc), spoken="I couldn't build that plan.")

        text_plan = pack_library.render(result, verbose=True)
        spoken = pack_library.summarise(result)

        return SkillResult(True, spoken, data={
            "plan": result,
            "text": text_plan,
            "questions": result["questions"],
        }, spoken=spoken)

    @staticmethod
    def _goal_from(sentence: str, pack_name: str) -> str:
        cleaned = (sentence or "").strip()
        for prefix in ("plan a", "plan an", "plan my", "plan the", "make me a",
                       "make a", "create a", "build a", "a plan for"):
            if cleaned.lower().startswith(prefix):
                cleaned = cleaned[len(prefix):].strip()
                break
        return (cleaned or f"A {pack_name} project").strip(" .?!")[:120]
