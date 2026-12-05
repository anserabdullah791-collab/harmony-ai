"""
Workspace file skill.

Read-only access to files inside the configured workspace. Harmony cannot read
outside that folder.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, List

from .. import config
from .base import Risk, Skill, SkillResult, SkillSpec

MAX_READ_BYTES = 200_000


class FilesSkill(Skill):
    spec = SkillSpec(
        name="files",
        description="List, read and search files inside the Harmony workspace.",
        risk=Risk.MEDIUM,
        examples=["what's in my workspace", "read notes.txt"],
    )

    def _workspace(self) -> Path:
        ws = Path(config.get("workspace_dir")).expanduser().resolve()
        ws.mkdir(parents=True, exist_ok=True)
        return ws

    def _resolve(self, relative: str) -> Path | None:
        ws = self._workspace()
        candidate = (ws / relative).resolve()
        if candidate == ws or ws in candidate.parents:
            return candidate
        return None

    def run(self, action: str = "list", path: str = "", query: str = "", **_: Any) -> SkillResult:
        ws = self._workspace()
        action = (action or "list").strip().lower()

        if action == "list":
            entries: List[dict] = []
            for item in sorted(ws.iterdir())[:200]:
                entries.append(
                    {
                        "name": item.name,
                        "type": "dir" if item.is_dir() else "file",
                        "size": item.stat().st_size if item.is_file() else 0,
                    }
                )
            names = ", ".join(e["name"] for e in entries[:20]) or "nothing yet"
            return SkillResult(
                True,
                f"{len(entries)} items in workspace.",
                data={"path": str(ws), "entries": entries},
                spoken=f"Your workspace has {len(entries)} items: {names}.",
            )

        if action == "read":
            target = self._resolve(path)
            if target is None:
                return SkillResult(False, "That file is outside my workspace, Boss.")
            if not target.is_file():
                return SkillResult(False, "I can't find that file, Boss.")
            if target.stat().st_size > MAX_READ_BYTES:
                return SkillResult(False, "That file is too big to read out, Boss.")
            try:
                text = target.read_text(encoding="utf-8", errors="replace")
            except OSError as exc:
                return SkillResult(False, f"I couldn't read it, Boss: {exc}")
            return SkillResult(
                True,
                text[:6000],
                data={"path": str(target), "text": text[:MAX_READ_BYTES]},
                spoken=text[:700],
            )

        if action == "search":
            query = (query or "").strip()
            if not query:
                return SkillResult(False, "What should I search for, Boss?")
            hits: List[dict] = []
            for item in ws.rglob("*"):
                if not item.is_file() or item.stat().st_size > MAX_READ_BYTES:
                    continue
                try:
                    if query.lower() in item.read_text(encoding="utf-8", errors="ignore").lower():
                        hits.append({"name": item.name, "path": str(item)})
                except OSError:
                    continue
                if len(hits) >= 50:
                    break
            return SkillResult(
                True,
                f"{len(hits)} files mention '{query}'.",
                data={"query": query, "hits": hits},
                spoken=f"I found {len(hits)} files mentioning {query}, Boss.",
            )

        return SkillResult(False, f"Unknown file action '{action}', Boss.")
