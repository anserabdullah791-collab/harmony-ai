"""
Phone skill — running on the phone, and the fingerprint gate, by voice.

Mostly this answers questions, because phone mode is a startup flag and changing
it while she is running would move the socket out from under him. It can turn the
mode on for the next start, and it can tell him the exact Termux commands without
him having to look them up.
"""

from __future__ import annotations

from typing import Any

from .. import phone
from .base import Risk, Skill, SkillResult, SkillSpec


class PhoneSkill(Skill):
    spec = SkillSpec(
        name="phone",
        description="Running Harmony on the phone itself, and the fingerprint gate",
        risk=Risk.LOW,
        examples=[
            "can you run on my phone without the MacBook",
            "phone mode",
            "how do I install you on my phone",
            "is my fingerprint enrolled",
            "forget my fingerprint",
        ],
    )

    def run(self, action: str = "status", **kwargs: Any) -> SkillResult:
        action = (action or "status").strip().lower()
        handlers = {
            "status": self._status,
            "report": self._status,
            "enable": self._enable,
            "disable": self._disable,
            "hint": self._hint,
            "install": self._hint,
            "fingerprint": self._fingerprint,
            "forget": self._forget,
        }
        handler = handlers.get(action)
        if not handler:
            return SkillResult(False, f"I don't know the action {action}.",
                               spoken="I'm not sure what you mean about the phone.")
        return handler(**kwargs)

    def _status(self, **kwargs: Any) -> SkillResult:
        report = phone.platform_report()
        engine = report["voiceprint_engine"]
        finger = "enrolled" if phone.enrolled() else "not enrolled"

        if report["phone_mode"]:
            spoken = (f"I'm in phone mode. Bound to {report['host']} only, so nothing "
                      f"else on the network can reach me. Fingerprint is {finger}.")
        else:
            spoken = (f"I'm on the computer, reachable over Wi-Fi. To run on the phone "
                      f"with no MacBook, say 'install on my phone' and I'll give you "
                      f"the steps. Fingerprint is {finger}.")

        if engine == "mfcc":
            spoken += " The speaker model is not available here, so the fingerprint is the real lock."

        return SkillResult(True, spoken, data=report, spoken=spoken)

    def _enable(self, **kwargs: Any) -> SkillResult:
        result = phone.enable()
        spoken = (result["message"] + " It takes effect the next time I start.")
        return SkillResult(True, spoken, data=result, spoken=spoken)

    def _disable(self, **kwargs: Any) -> SkillResult:
        result = phone.disable()
        return SkillResult(True, result["message"], data=result,
                           spoken=result["message"] + " It takes effect next start.")

    def _hint(self, **kwargs: Any) -> SkillResult:
        hint = phone.termux_hint()
        spoken = ("Here is how: install Termux from F-Droid, not the Play Store. "
                  "Then pkg install python git, clone the harmony-ai repo, run "
                  "install-termux.sh, then run-phone.sh, then open localhost 8420 "
                  "in Chrome. Turn off battery optimisation or Android will stop me.")
        return SkillResult(True, hint, data={"steps": hint}, spoken=spoken)

    def _fingerprint(self, **kwargs: Any) -> SkillResult:
        if phone.enrolled():
            spoken = "A fingerprint is enrolled. I open on it."
        else:
            spoken = ("No fingerprint yet. Open the Phone page on the phone and "
                      "tap enrol. You need Chrome, because it uses the phone's sensor.")
        return SkillResult(True, spoken, data={"enrolled": phone.enrolled()},
                           spoken=spoken)

    def _forget(self, **kwargs: Any) -> SkillResult:
        result = phone.forget()
        return SkillResult(result["ok"], result["message"], spoken=result["message"])
