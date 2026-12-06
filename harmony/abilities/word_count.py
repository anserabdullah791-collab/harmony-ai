"""
Count the words in something.

A real, working ability, kept small on purpose: it is the reference example that
proves the contract works end to end, and the thing to copy when writing another
one. Everything it needs is in this one file.
"""

from __future__ import annotations

import re
from typing import Any, Dict

SPEC = {
    "name": "word_count",
    "description": "Counts the words and characters in a piece of text",
    "triggers": [
        r"\bcount\s+(the\s+)?words?\b",
        r"\bhow\s+many\s+words\b",
        r"\bword\s+count\b",
    ],
    "risk": "low",
    "network": False,
    "shell": False,
    "version": "1.0",
    "examples": ["count the words in this sentence"],
}

# Words that are part of the request rather than the thing being counted.
_LEAD = re.compile(
    r"^(?:.*?\b(?:count\s+(?:the\s+)?words?|how\s+many\s+words)\b"
    r"(?:\s+(?:in|of|are\s+in))?\s*)",
    re.I,
)


def run(text: str = "", **kwargs: Any) -> Dict[str, Any]:
    """Strip the request off the front, then count what is left."""
    body = _LEAD.sub("", text or "").strip().strip("\"'")
    if not body:
        return {
            "ok": False,
            "message": "Tell me what to count.",
            "spoken": "Tell me what to count and I'll count it.",
        }

    words = len(re.findall(r"\b[\w'-]+\b", body))
    characters = len(body)
    sentences = max(1, len(re.findall(r"[.!?]+", body)) or 1)

    return {
        "ok": True,
        "message": f"{words} words, {characters} characters, {sentences} sentences.",
        "spoken": f"{words} words, {characters} characters.",
        "data": {"words": words, "characters": characters, "sentences": sentences},
    }
