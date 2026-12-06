"""
Vault skill — secret projects, behind his voice and his passphrase.

The voice gate is upstream: the agent only reaches this skill after the voiceprint
matched. This skill adds the second factor, which is a passphrase he types rather
than says, because a passphrase spoken aloud into a room is not a secret.
"""

from __future__ import annotations

from typing import Any

from .. import vault
from .base import Risk, Skill, SkillResult, SkillSpec


class VaultSkill(Skill):
    spec = SkillSpec(
        name="vault",
        description="Encrypted secret projects, opened with your voice and passphrase",
        risk=Risk.HIGH,
        examples=[
            "is the vault unlocked",
            "lock the vault",
            "what is in the vault",
            "open my project called Orion",
            "create a project called Orion",
        ],
    )

    def run(self, action: str = "status", **kwargs: Any) -> SkillResult:
        action = (action or "status").strip().lower()
        handlers = {
            "status": self._status,
            "list": self._list,
            "lock": self._lock,
            "new": self._new,
            "create": self._new,
            "read": self._read,
            "open": self._read,
            "delete": self._delete,
        }
        handler = handlers.get(action)
        if not handler:
            return SkillResult(False, f"I don't know the action {action}.",
                               spoken="I'm not sure what to do with the vault there.")
        return handler(**kwargs)

    def _status(self, **kwargs: Any) -> SkillResult:
        state = vault.status()
        if not state["initialised"]:
            spoken = ("The vault doesn't exist yet. Make one in the dashboard, "
                      "where you can type the passphrase.")
        elif state["unlocked"]:
            spoken = f"Unlocked. {state['projects']} projects inside. Say lock the vault when done."
        else:
            spoken = ("Locked. Unlock it in the dashboard, where you can type the "
                      "passphrase. I won't take it spoken.")
        return SkillResult(True, spoken, data=state, spoken=spoken)

    def _list(self, **kwargs: Any) -> SkillResult:
        if not vault.is_unlocked():
            return SkillResult(False, "The vault is locked.",
                               spoken="The vault is locked. Unlock it in the dashboard first.")

        rows = vault.list_projects()
        if not rows:
            spoken = "The vault is open and empty."
            return SkillResult(True, spoken, data={"projects": []}, spoken=spoken)

        names = ", ".join(r["title"] for r in rows[:8])
        spoken = f"{len(rows)} in the vault: {names}."
        return SkillResult(True, spoken, data={"projects": rows}, spoken=spoken)

    def _lock(self, **kwargs: Any) -> SkillResult:
        result = vault.lock()
        return SkillResult(True, result["message"], spoken="Locked. The key is gone from memory.")

    def _new(self, title: str = "", description: str = "", **kwargs: Any) -> SkillResult:
        result = vault.create_project(title, description)
        return SkillResult(result["ok"], result["message"], spoken=result["message"])

    def _read(self, project: str = "", entry: str = "", **kwargs: Any) -> SkillResult:
        result = vault.read_entry(project, entry)
        return SkillResult(result["ok"], result["message"], data=result,
                           spoken=result["message"][:400])

    def _delete(self, project: str = "", **kwargs: Any) -> SkillResult:
        result = vault.delete_project(project)
        return SkillResult(result["ok"], result["message"], spoken=result["message"])
