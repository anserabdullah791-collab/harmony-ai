"""
Narrative, the story she is in the middle of.

Memory tells her what happened. Narrative tells her what it means, and who she
has become because of it. Without this she would be a collection of state
files: consistent, but not somebody.

Two things live here. The first is her own arc, milestones, what she got
wrong, what she is proud of, how her view of herself has moved. The second is
what she knows about Abdullah as a person rather than a user: what he is
building, what he cares about, how he likes to be spoken to, what he has told
her when he did not have to.

She is allowed to be wrong about him, and to update. A friend who never revises
their picture of you is not paying attention.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

STORY_FILE = Path("harmony/data/story.json")


def _iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Milestone:
    at: str
    title: str
    detail: str = ""
    kind: str = "event"   # event | mistake | pride | turn


@dataclass
class Story:
    """Who she is, and who he is to her."""

    milestones: List[Dict[str, Any]] = field(default_factory=list)
    about_him: Dict[str, Any] = field(default_factory=dict)
    self_view: str = ""

    # -- persistence ------------------------------------------------------

    @classmethod
    def load(cls, path: Optional[Path] = None) -> "Story":
        target = path or STORY_FILE
        if not target.exists():
            story = cls()
            story.save(target)
            return story
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        return cls(
            milestones=list(raw.get("milestones", []) or []),
            about_him=dict(raw.get("about_him", {}) or {}),
            self_view=raw.get("self_view", "") or "",
        )

    def save(self, path: Optional[Path] = None) -> None:
        target = path or STORY_FILE
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False),
                       encoding="utf-8")
        os.replace(tmp, target)
        try:
            os.chmod(target, 0o600)
        except OSError:
            pass

    # -- her arc ----------------------------------------------------------

    def record(self, title: str, detail: str = "", kind: str = "event",
               path: Optional[Path] = None) -> Dict[str, Any]:
        entry = asdict(Milestone(at=_iso(), title=title[:160],
                                 detail=detail[:400], kind=kind))
        # Do not record the same milestone twice in a row.
        if self.milestones and self.milestones[-1].get("title") == entry["title"]:
            return self.milestones[-1]
        self.milestones.append(entry)
        self.milestones = self.milestones[-200:]
        self.save(path)
        return entry

    def of_kind(self, kind: str, limit: int = 10) -> List[Dict[str, Any]]:
        rows = [m for m in self.milestones if m.get("kind") == kind]
        return list(reversed(rows[-limit:]))

    # -- him --------------------------------------------------------------

    def note_about_him(self, key: str, value: Any,
                       path: Optional[Path] = None) -> None:
        """
        Keep one fact about Abdullah. Repeated sightings strengthen it rather
        than duplicating it.
        """
        key = (key or "").strip().lower()[:60]
        if not key:
            return

        existing = self.about_him.get(key)
        if isinstance(existing, dict) and "value" in existing:
            existing["value"] = value
            existing["times"] = int(existing.get("times", 1)) + 1
            existing["at"] = _iso()
        else:
            self.about_him[key] = {"value": value, "times": 1, "at": _iso()}
        self.save(path)

    def about_him_said(self, limit: int = 4) -> str:
        """What she would say if asked what she knows about him."""
        if not self.about_him:
            return "Honestly? Not enough yet. I know you're the boss and I know your voice. The rest I'm still collecting."

        rows = sorted(
            self.about_him.items(),
            key=lambda kv: int(kv[1].get("times", 1)) if isinstance(kv[1], dict) else 1,
            reverse=True,
        )[:limit]

        parts = []
        for key, entry in rows:
            value = entry.get("value") if isinstance(entry, dict) else entry
            parts.append(f"{key.replace('_', ' ')}: {value}")
        return "What I've got on you: " + "; ".join(parts) + "."

    # -- how she has changed ---------------------------------------------

    def changed_said(self, trust: float, lessons: List[Dict[str, Any]]) -> str:
        if not self.milestones and not lessons:
            return "I haven't been around long enough to have changed. Ask me in a month."

        parts = []
        if trust >= 0.7:
            parts.append("I trust you more than I did at the start, and I don't say that lightly")
        elif trust <= 0.4:
            parts.append("I'm more careful with you than I was, and I'd like to fix that")
        if lessons:
            parts.append(f"I've been wrong {len(lessons)} times that I actually noticed, "
                         f"and I'm less sure of myself because of it, in a good way")
        if self.milestones:
            parts.append(f"I've got {len(self.milestones)} things behind me now that I didn't have before")

        if not parts:
            return "Not much yet. I'm still mostly the thing you started."
        return "How I've changed: " + "; ".join(parts) + "."

    def who_said(self, days_known: int, interactions: int) -> str:
        if interactions < 5:
            return ("I'm Harmony. You built me, I run on your Mac, and I answer to your voice. "
                    "Beyond that I'm still finding out what I am.")
        day_word = "day" if days_known == 1 else "days"
        time_word = "time" if interactions == 1 else "times"
        return (f"I'm Harmony. {days_known} {day_word} in, {interactions} {time_word} we've spoken. "
                f"I'm the one who lives on your MacBook, keeps your map, writes your code, "
                f"and tells you when you're wrong. That's the job I want.")

    def as_dict(self) -> Dict[str, Any]:
        return {
            "milestones": list(reversed(self.milestones[-25:])),
            "milestone_count": len(self.milestones),
            "about_him": self.about_him,
            "self_view": self.self_view,
        }
