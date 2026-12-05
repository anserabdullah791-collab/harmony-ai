"""
Harmony's memory.

Two layers:
  - short_term : the rolling conversation window (in RAM)
  - long_term  : facts the boss explicitly asks Harmony to remember (on disk)
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..config import BASE_DIR

MEMORY_PATH = BASE_DIR / "memory.json"
MAX_TURNS = 24

_lock = threading.RLock()


class Memory:
    def __init__(self, path: Path = MEMORY_PATH) -> None:
        self.path = path
        self._turns: List[Dict[str, Any]] = []
        self._facts: List[Dict[str, Any]] = self._load_facts()

    # -- long term ---------------------------------------------------------
    def _load_facts(self) -> List[Dict[str, Any]]:
        if not self.path.exists():
            return []
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data.get("facts", [])
        except (json.JSONDecodeError, OSError):
            return []

    def _persist(self) -> None:
        payload = {"facts": self._facts, "saved_at": time.time()}
        try:
            self.path.write_text(
                json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
            )
        except OSError:
            pass

    def remember(self, fact: str, tag: str = "general") -> Dict[str, Any]:
        """Store a durable fact."""
        with _lock:
            entry = {
                "id": len(self._facts) + 1,
                "fact": fact.strip(),
                "tag": tag,
                "created_at": time.time(),
            }
            self._facts.append(entry)
            self._persist()
            return entry

    def forget(self, fact_id: int) -> bool:
        with _lock:
            before = len(self._facts)
            self._facts = [f for f in self._facts if f["id"] != fact_id]
            changed = len(self._facts) != before
            if changed:
                self._persist()
            return changed

    def recall(self, query: str = "") -> List[Dict[str, Any]]:
        """Return facts, optionally filtered by a case-insensitive substring."""
        with _lock:
            if not query:
                return list(self._facts)
            q = query.lower().strip()
            return [f for f in self._facts if q in f["fact"].lower() or q in f["tag"].lower()]

    def facts_as_text(self, limit: int = 12) -> str:
        facts = self.recall()[-limit:]
        if not facts:
            return ""
        return "Things I know about you: " + "; ".join(f["fact"] for f in facts)

    # -- short term --------------------------------------------------------
    def add_turn(self, role: str, text: str) -> None:
        with _lock:
            self._turns.append(
                {"role": role, "text": text, "at": time.time()}
            )
            if len(self._turns) > MAX_TURNS:
                self._turns = self._turns[-MAX_TURNS:]

    def recent(self, count: int = 6) -> List[Dict[str, Any]]:
        with _lock:
            return list(self._turns[-count:])

    def transcript(self, count: int = 50) -> List[Dict[str, Any]]:
        with _lock:
            return list(self._turns[-count:])

    def clear_turns(self) -> None:
        with _lock:
            self._turns.clear()

    def context_block(self, count: int = 6) -> str:
        """Compact recent history for the language model."""
        lines = []
        for turn in self.recent(count):
            who = "Boss" if turn["role"] == "user" else "Harmony"
            lines.append(f"{who}: {turn['text']}")
        return "\n".join(lines)
