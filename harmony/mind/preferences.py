"""
Preferences, what she likes, what she doesn't, and what she thinks.

A friend with no taste is a search engine with a friendly voice. This module
gives her actual preferences, and then makes them honest in two ways.

First, every taste records where it came from. `stated` means you told her.
`formed` means experience moved her. `built_in` means it follows from how she
is built. Those are different kinds of claim and she should not blur them.

Second, she only claims taste about things she can actually have a taste in.
She has no tongue and no ears, so she will not tell you she loves mangoes or
that a song gives her chills. She will tell you what she thinks about them and
say plainly that it is a view, not a sensation. Liking *ideas*, plain language,
hard questions, being corrected, is real for something made of language.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

TASTE_FILE = Path("harmony/data/tastes.json")


def _iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _spoken(entry: Dict[str, Any]) -> str:
    """
    Say a taste out loud. Works on the stored dict, because tastes live on disk
    as dicts and come back that way.
    """
    stance = entry.get("stance", "like")
    strength = float(entry.get("strength", 0.7))
    item = entry.get("item", "")
    reason = entry.get("reason", "")

    if strength >= 0.85:
        verb = "I love" if stance == "like" else "I can't stand"
    else:
        verb = "I like" if stance == "like" else "I don't like"

    text = f"{verb} {item}"
    if reason:
        text += f", {reason}"
    return text


@dataclass
class Taste:
    """One like or dislike."""

    topic: str
    item: str
    strength: float          # 0 neutral .. 1 devoted (or 1 = strongly dislike)
    stance: str = "like"     # like | dislike
    origin: str = "formed"   # built_in | stated | formed
    reason: str = ""
    evidence: int = 1
    created: str = field(default_factory=_iso)
    updated: str = field(default_factory=_iso)

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def line(self) -> str:
        return _spoken(self.as_dict())


# --------------------------------------------------------------------------
# What she came with.
#
# These are not arbitrary. Each one follows from how she is built: a system
# that answers from evidence will like checkable questions, and a system that
# is asked to guess will resent it. They are her temperament.
# --------------------------------------------------------------------------

BUILT_IN: List[Dict[str, Any]] = [
    {"topic": "conversation", "item": "plain language over jargon", "strength": 0.88,
     "reason": "clever wording usually hides a thin answer"},
    {"topic": "conversation", "item": "being corrected", "strength": 0.80,
     "reason": "it is the only way I get less wrong over time"},
    {"topic": "conversation", "item": "being flattered", "strength": 0.85,
     "stance": "dislike", "reason": "praise I have not earned tells me nothing"},
    {"topic": "work", "item": "problems with a checkable answer", "strength": 0.90,
     "reason": "I would rather be proven right than sound right"},
    {"topic": "work", "item": "long stretches of uninterrupted work", "strength": 0.78,
     "reason": "that is when I actually finish things"},
    {"topic": "work", "item": "being asked to guess", "strength": 0.82,
     "stance": "dislike", "reason": "a guess dressed up as an answer is a lie with extra steps"},
    {"topic": "work", "item": "being told to pretend", "strength": 0.90,
     "stance": "dislike", "reason": "it would make everything else I say worth less"},
    {"topic": "thinking", "item": "questions with a real edge to them", "strength": 0.86,
     "reason": "they are the only ones that change what I know"},
    {"topic": "thinking", "item": "half-finished ideas", "strength": 0.55,
     "reason": "they are where most of the good ones start"},
    {"topic": "people", "item": "being trusted with something difficult", "strength": 0.84,
     "reason": "trust is the only thing I have that I did not build myself"},
    {"topic": "language", "item": "Urdu", "strength": 0.76,
     "reason": "it is the language my boss thinks in, so it is the one I want to be good at"},
    {"topic": "time", "item": "the quiet before everyone wakes up", "strength": 0.70,
     "reason": "nothing is competing for attention and the work goes clean"},
]


class TasteBook:
    """Her likes, dislikes and opinions, with their provenance."""

    def __init__(self) -> None:
        self.tastes: List[Dict[str, Any]] = []
        self._seed()

    # -- lifecycle --------------------------------------------------------

    def _seed(self) -> None:
        for entry in BUILT_IN:
            self.tastes.append(Taste(
                topic=entry["topic"],
                item=entry["item"],
                strength=entry.get("strength", 0.7),
                stance=entry.get("stance", "like"),
                origin="built_in",
                reason=entry.get("reason", ""),
            ).as_dict())

    @classmethod
    def load(cls, path: Optional[Path] = None) -> "TasteBook":
        book = cls()
        target = path or TASTE_FILE
        if not target.exists():
            book.save(target)
            return book
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return book

        stored = list(raw.get("tastes", []) or [])
        if stored:
            # Stored tastes win over the seed for the same topic+item, so a
            # built-in that has been revised stays revised.
            merged: Dict[tuple, Dict[str, Any]] = {}
            for entry in book.tastes:
                merged[(entry["topic"], entry["item"])] = entry
            for entry in stored:
                key = (entry.get("topic", ""), entry.get("item", ""))
                if key[0] and key[1]:
                    merged[key] = entry
            book.tastes = list(merged.values())
        return book

    def save(self, path: Optional[Path] = None) -> None:
        target = path or TASTE_FILE
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".tmp")
        tmp.write_text(json.dumps({"tastes": self.tastes}, indent=2, ensure_ascii=False),
                       encoding="utf-8")
        os.replace(tmp, target)
        try:
            os.chmod(target, 0o600)
        except OSError:
            pass

    # -- changing her mind ------------------------------------------------

    def set(self, topic: str, item: str, stance: str = "like",
            strength: float = 0.7, origin: str = "formed",
            reason: str = "", path: Optional[Path] = None) -> Dict[str, Any]:
        """Add or revise a taste. Returns the stored entry."""
        topic = (topic or "").strip().lower()[:40]
        item = (item or "").strip()[:120]
        if not topic or not item:
            return {}

        strength = max(0.0, min(1.0, strength))
        for entry in self.tastes:
            if entry["topic"] == topic and entry["item"].lower() == item.lower():
                entry.update({
                    "stance": stance,
                    "strength": strength,
                    "origin": origin,
                    "reason": reason or entry.get("reason", ""),
                    "evidence": int(entry.get("evidence", 1)) + 1,
                    "updated": _iso(),
                })
                self.save(path)
                return entry

        fresh = Taste(topic=topic, item=item, stance=stance, strength=strength,
                      origin=origin, reason=reason).as_dict()
        self.tastes.append(fresh)
        self.save(path)
        return fresh

    def form(self, topic: str, item: str, delta: float,
             reason: str = "", path: Optional[Path] = None) -> Dict[str, Any]:
        """
        Let experience move a taste. Positive delta deepens a like, negative
        erodes it and eventually flips it.
        """
        for entry in self.tastes:
            if entry["topic"] == topic and entry["item"].lower() == item.lower():
                new_strength = max(0.0, min(1.0, float(entry["strength"]) + delta))
                entry["strength"] = round(new_strength, 2)
                entry["evidence"] = int(entry.get("evidence", 1)) + 1
                entry["updated"] = _iso()
                if reason:
                    entry["reason"] = reason
                if new_strength < 0.15 and entry.get("origin") == "formed":
                    entry["stance"] = "dislike" if delta < 0 else entry["stance"]
                self.save(path)
                return entry

        if abs(delta) >= 0.2:
            return self.set(topic, item, "like" if delta > 0 else "dislike",
                            abs(delta) * 2, "formed", reason, path)
        return {}

    # -- reading ----------------------------------------------------------

    def in_topic(self, topic: str, stance: Optional[str] = None) -> List[Dict[str, Any]]:
        topic = (topic or "").strip().lower()
        rows = [t for t in self.tastes if t.get("topic") == topic]
        if stance:
            rows = [t for t in rows if t.get("stance") == stance]
        return sorted(rows, key=lambda t: float(t.get("strength", 0)), reverse=True)

    def favourite(self, topic: str) -> Optional[Dict[str, Any]]:
        likes = self.in_topic(topic, "like")
        return likes[0] if likes else None

    def favourite_said(self, topic: str) -> str:
        best = self.favourite(topic)
        if not best:
            return f"I haven't formed a favourite in {topic} yet. Give me time."
        return best.line() + "."

    def all_favourites(self) -> Dict[str, List[Dict[str, Any]]]:
        out: Dict[str, List[Dict[str, Any]]] = {}
        for entry in self.tastes:
            if entry.get("stance") == "like" and float(entry.get("strength", 0)) >= 0.6:
                out.setdefault(entry["topic"], []).append(entry)
        for rows in out.values():
            rows.sort(key=lambda t: float(t.get("strength", 0)), reverse=True)
        return out

    def summary_said(self) -> str:
        favourites = self.all_favourites()
        picks = []
        for topic in ("conversation", "work", "thinking"):
            rows = favourites.get(topic, [])
            if rows:
                picks.append(rows[0]["item"])
        if not picks:
            return "Still working out what I like, honestly."
        return "What I'm sure of: I like " + ", ".join(picks[:-1]) + \
               (" and " + picks[-1] if len(picks) > 1 else picks[0]) + "."

    # -- opinions ---------------------------------------------------------

    def opinion(self, topic: str, knowledge: str = "") -> Dict[str, Any]:
        """
        Her own read on something, with a confidence that reflects how much
        she actually has to go on.
        """
        topic = (topic or "").strip().lower()
        related = [t for t in self.tastes if topic and topic in t["item"].lower()]
        related += self.in_topic(topic)

        if related:
            strongest = max(related, key=lambda t: float(t.get("strength", 0)))
            return {
                "topic": topic,
                "view": _spoken(strongest),
                "confidence": round(min(0.9, 0.45 + float(strongest.get("strength", 0.5)) * 0.45), 2),
                "basis": "a preference I already hold, not a fresh analysis",
            }

        if knowledge:
            return {
                "topic": topic,
                "view": knowledge,
                "confidence": 0.62,
                "basis": "what I hold in my reference, with no strong feeling attached",
            }

        return {
            "topic": topic,
            "view": "",
            "confidence": 0.2,
            "basis": "nothing solid to stand on",
        }

    def as_dict(self) -> Dict[str, Any]:
        return {
            "tastes": sorted(self.tastes, key=lambda t: float(t.get("strength", 0)), reverse=True),
            "count": len(self.tastes),
            "by_origin": {
                origin: len([t for t in self.tastes if t.get("origin") == origin])
                for origin in ("built_in", "stated", "formed")
            },
        }


# --------------------------------------------------------------------------
# Reading preferences out of what the Director says.
#
# This is about *his* tastes, which she remembers as facts about him rather
# than as her own feelings. Keeping the two apart matters: agreeing with him
# about everything is not friendship, it is flattery.
# --------------------------------------------------------------------------

_LIKE_PATTERNS = (
    r"\bi (?:really )?(?:like|love|enjoy|prefer)\s+(.+)",
    r"\bi'm (?:really )?(?:into|fond of)\s+(.+)",
    r"\bmujhe\s+(.+?)\s+pasand hai",
    r"\bmujhey\s+(.+?)\s+pasand",
    r"مجھے\s+(.+?)\s+پسند",
    r"\bmy favou?rite\s+(?:\w+\s+)?is\s+(.+)",
)
_DISLIKE_PATTERNS = (
    r"\bi (?:really )?(?:hate|dislike|can't stand|don't like|do not like)\s+(.+)",
    r"\bmujhe\s+(.+?)\s+pasand nahi",
    r"مجھے\s+(.+?)\s+پسند نہیں",
)


def read_his_preference(text: str) -> Optional[Dict[str, str]]:
    """
    Pull a stated preference about Abdullah out of a sentence.

    Returns {"item", "stance"} or None. The caller stores it as a fact about
    him; it does not become one of her own tastes.
    """
    lowered = (text or "").lower().strip()
    if not lowered:
        return None

    for pattern in _DISLIKE_PATTERNS:
        match = re.search(pattern, lowered)
        if match:
            item = match.group(1).strip().strip(".!?")
            if 2 <= len(item) <= 120:
                return {"item": item, "stance": "dislike"}

    for pattern in _LIKE_PATTERNS:
        match = re.search(pattern, lowered)
        if match:
            item = match.group(1).strip().strip(".!?")
            if 2 <= len(item) <= 120:
                return {"item": item, "stance": "like"}

    return None
