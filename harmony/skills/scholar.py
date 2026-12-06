"""
Scholar skill — asking Harmony a question she actually has the answer to.

Most scholar questions are caught earlier by the brain, which routes them
straight to an answer. This skill exists for the explicit form ("ask the
scholar about X") and for the dashboard, where a question can be typed.

It answers from a curated reference: 118 elements, 34 physical constants, 66
equations, 154 definitions, 54 dated events, 63 figures and 20 domains. Outside
that, it says so. It never guesses, and it never invents a citation.
"""

from __future__ import annotations

from typing import Any, Dict

from ..scholar import knowledge
from .base import Risk, Skill, SkillResult, SkillSpec


class ScholarSkill(Skill):
    spec = SkillSpec(
        name="scholar",
        description="Answer questions in history, science, engineering and the humanities.",
        risk=Risk.LOW,
        examples=[
            "what is entropy",
            "who is Ibn Khaldun",
            "what is the speed of light",
            "formula for the ideal gas law",
            "when was the Battle of Badr",
        ],
    )

    def run(self, **kwargs: Any) -> SkillResult:
        action = str(kwargs.get("action", "ask")).strip().lower()

        if action == "stats":
            counts = knowledge.stats()
            spoken = (
                f"I hold {counts['elements']} elements, {counts['constants']} constants, "
                f"{counts['equations']} equations, {counts['terms']} definitions, "
                f"{counts['events']} dated events, {counts['figures']} people and "
                f"{counts['domains']} fields."
            )
            return SkillResult(ok=True, message=spoken, spoken=spoken, data=counts)

        if action == "search":
            query = str(kwargs.get("query", "")).strip()
            found = knowledge.search(query)
            spoken = (
                f"{found['count']} matches for {query}."
                if found["count"]
                else f"Nothing in my reference mentions {query}."
            )
            return SkillResult(ok=True, message=spoken, spoken=spoken, data=found)

        question = str(kwargs.get("question") or kwargs.get("query") or "").strip()
        if not question:
            return SkillResult(ok=False, message="What would you like me to look up?")

        found = knowledge.answer(question)
        if not found:
            spoken = (
                "That one is not in my reference, so I would be guessing. "
                "Ask me about a constant, an element, an equation, a definition, "
                "a person or a dated event, or connect a language model for open questions."
            )
            return SkillResult(ok=False, message=spoken, spoken=spoken,
                               data={"question": question})

        return SkillResult(
            ok=True,
            message=found["text"],
            spoken=found["text"],
            data=found,
        )
