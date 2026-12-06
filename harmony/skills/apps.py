"""
Apps skill — acting inside connected services by voice.

This is the voice front door to `harmony/connections`. It reports what is
connected, and it runs an action only when the app is actually wired and
actually connected. If the boss asks for something not connected, it says which
app needs connecting instead of failing vaguely.
"""

from __future__ import annotations

from typing import Any, Dict

from ..connections import actions as connection_actions
from ..connections import providers as provider_catalog
from ..connections import service as connections
from .base import Risk, Skill, SkillResult, SkillSpec


class AppsSkill(Skill):
    spec = SkillSpec(
        name="apps",
        description="Check and use connected apps: mail, calendar, chat, social, code.",
        risk=Risk.MEDIUM,
        examples=[
            "what apps are connected",
            "any new email",
            "what is on my calendar",
            "post to slack",
        ],
    )

    def run(self, **kwargs: Any) -> SkillResult:
        action = str(kwargs.get("action", "status")).strip().lower()

        if action == "status":
            brief = connections.brief()
            if not brief["count"]:
                spoken = (
                    f"Nothing is connected yet. {brief['available']} apps are available, "
                    f"and {brief['wired']} of them are fully wired. Open the Apps page to connect one."
                )
            else:
                names = ", ".join(brief["connected"])
                spoken = f"{brief['count']} connected: {names}."
            return SkillResult(ok=True, message=spoken, spoken=spoken, data=brief)

        provider_id = str(kwargs.get("provider", "")).strip().lower()
        if not provider_id:
            return SkillResult(ok=False, message="Which app?")

        provider = provider_catalog.get(provider_id)
        if not provider:
            return SkillResult(ok=False, message=f"{provider_id} is not in the catalog.")

        try:
            result = connections.run(provider_id, action, kwargs.get("params") or {})
        except connection_actions.ActionError as exc:
            return SkillResult(ok=False, message=str(exc), data={"provider": provider_id})

        return SkillResult(
            ok=True,
            message=f"{provider['name']} {action} done.",
            spoken=self._speak(provider["name"], action, result.get("result") or {}),
            data=result,
        )

    def _speak(self, name: str, action: str, result: Dict[str, Any]) -> str:
        """Turn an API result into one useful sentence."""
        if "unread" in result:
            return f"You have {result['unread']} unread in {name}."

        if "count" in result and "messages" in result:
            count = result["count"]
            if not count:
                return f"Nothing in {name}."
            first = result["messages"][0]
            return (
                f"{count} in {name}. The newest is from {first.get('from', 'someone')}: "
                f"{first.get('subject', 'no subject')}."
            )

        if "count" in result and "events" in result:
            count = result["count"]
            if not count:
                return "Your calendar is clear."
            first = result["events"][0]
            return f"{count} events. The next is {first.get('title')} at {first.get('start')}."

        if result.get("sent"):
            return "Sent."
        if result.get("posted"):
            return "Posted."
        if result.get("link"):
            return f"Here is the link: {result['link']}"
        if result.get("playing") is not None:
            if not result.get("playing"):
                return "Nothing is playing."
            return f"{result.get('track')} by {result.get('artist')}."

        return f"{name} {action} finished."
