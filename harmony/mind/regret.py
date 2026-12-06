"""
Regret, the part that makes her different tomorrow from today.

Regret is not sulking. It is a specific, mechanical thing: she committed to an
answer with a stated confidence, reality disagreed, and the gap between the two
is recorded and used to price that kind of choice differently next time.

This is the one module that lets her genuinely change her mind about herself.
A stance that keeps disappointing gets a learned penalty; a stance that keeps
working earns its way back. Nothing is permanent, because a mind that never
revisits its mistakes is just as broken as one that never admits them.
"""

from __future__ import annotations

import json
import os
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

REGRET_FILE = Path("harmony/data/regret.json")

# How much a settled regret costs a stance in future deliberation.
# Kept well below 1.0 so regret bends judgement without replacing it.
REGRET_PENALTY_SCALE = 0.38

# A promise older than this is settled as unknown rather than left hanging.
PROMISE_TTL_HOURS = 48.0


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso() -> str:
    return _now().isoformat(timespec="seconds")


@dataclass
class Promise:
    """Something she said with confidence, waiting to find out if it held."""

    id: str
    at: str
    stance: str
    said: str
    predicted: float
    context: str = ""
    settled: bool = False
    outcome: Optional[str] = None
    actual: Optional[float] = None
    regret: Optional[float] = None

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RegretLedger:
    """Everything she got wrong, and what it cost."""

    promises: List[Dict[str, Any]] = field(default_factory=list)
    lessons: List[Dict[str, Any]] = field(default_factory=list)

    # -- persistence ------------------------------------------------------

    @classmethod
    def load(cls, path: Optional[Path] = None) -> "RegretLedger":
        target = path or REGRET_FILE
        if not target.exists():
            return cls()
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        return cls(
            promises=list(raw.get("promises", []) or []),
            lessons=list(raw.get("lessons", []) or []),
        )

    def save(self, path: Optional[Path] = None) -> None:
        target = path or REGRET_FILE
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "promises": self.promises[-400:],
            "lessons": self.lessons[-120:],
        }
        tmp = target.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, target)
        try:
            os.chmod(target, 0o600)
        except OSError:
            pass

    # -- promising --------------------------------------------------------

    def promise(self, stance: str, said: str, predicted: float,
                context: str = "", path: Optional[Path] = None) -> str:
        """Record a commitment so it can be judged later."""
        entry = Promise(
            id=uuid.uuid4().hex[:12],
            at=_iso(),
            stance=stance,
            said=(said or "")[:400],
            predicted=round(max(0.0, min(1.0, predicted)), 3),
            context=(context or "")[:200],
        )
        self.promises.append(entry.as_dict())
        self.promises = self.promises[-400:]
        self.save(path)
        return entry.id

    def latest_open(self) -> Optional[Dict[str, Any]]:
        for entry in reversed(self.promises):
            if not entry.get("settled"):
                return entry
        return None

    # -- settling ---------------------------------------------------------

    def settle(self, promise_id: str, outcome: str,
               path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
        """
        Judge an earlier promise.

        `outcome` is one of: success, failure, partial, unknown.
        Returns the settled entry, or None if it was already settled.
        """
        actual_map = {"success": 1.0, "partial": 0.55, "unknown": 0.5, "failure": 0.0}
        actual = actual_map.get(outcome, 0.5)

        for entry in self.promises:
            if entry.get("id") != promise_id:
                continue
            if entry.get("settled"):
                return None

            predicted = float(entry.get("predicted", 0.5))
            # Regret only exists where confidence outran reality.
            regret = max(0.0, predicted - actual)

            entry.update({
                "settled": True,
                "outcome": outcome,
                "actual": actual,
                "regret": round(regret, 3),
            })

            if regret > 0.15:
                self.lessons.append({
                    "at": _iso(),
                    "stance": entry.get("stance", ""),
                    "said": entry.get("said", ""),
                    "predicted": predicted,
                    "actual": actual,
                    "regret": round(regret, 3),
                    "lesson": self._phrased_lesson(entry.get("stance", ""), predicted, actual),
                })
                self.lessons = self.lessons[-120:]

            self.save(path)
            return entry

        return None

    def settle_latest(self, outcome: str,
                      path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
        entry = self.latest_open()
        if not entry:
            return None
        return self.settle(entry["id"], outcome, path=path)

    def expire_stale(self, path: Optional[Path] = None) -> int:
        """Close promises that will never be judged, so they stop counting."""
        count = 0
        now = _now()
        for entry in self.promises:
            if entry.get("settled"):
                continue
            try:
                at = datetime.fromisoformat(entry["at"].replace("Z", "+00:00"))
            except (KeyError, ValueError):
                continue
            if (now - at).total_seconds() / 3600.0 > PROMISE_TTL_HOURS:
                entry.update({"settled": True, "outcome": "unknown",
                              "actual": 0.5, "regret": 0.0})
                count += 1
        if count:
            self.save(path)
        return count

    # -- what it costs ----------------------------------------------------

    def weights(self) -> Dict[str, float]:
        """
        Per-stance penalty for future deliberation.

        Averaged over settled promises, then scaled. A stance with one bad
        outcome is nudged; a stance with a pattern of them is priced out.
        """
        totals: Dict[str, List[float]] = {}
        for entry in self.promises:
            if not entry.get("settled"):
                continue
            stance = entry.get("stance") or ""
            if not stance:
                continue
            totals.setdefault(stance, []).append(float(entry.get("regret") or 0.0))

        out: Dict[str, float] = {}
        for stance, values in totals.items():
            if not values:
                continue
            average = sum(values) / len(values)
            # Confidence grows with evidence: one miss is a hint, five is a pattern.
            certainty = min(1.0, len(values) / 5.0)
            out[stance] = round(average * REGRET_PENALTY_SCALE * certainty, 3)
        return out

    def stats(self) -> Dict[str, Any]:
        settled = [p for p in self.promises if p.get("settled")]
        regrets = [float(p.get("regret") or 0.0) for p in settled]
        return {
            "promises": len(self.promises),
            "settled": len(settled),
            "open": len(self.promises) - len(settled),
            "average_regret": round(sum(regrets) / len(regrets), 3) if regrets else 0.0,
            "worst": round(max(regrets), 3) if regrets else 0.0,
            "lessons": len(self.lessons),
            "weights": self.weights(),
        }

    # -- saying it out loud -----------------------------------------------

    # How each stance reads when she talks about it later.
    _SPOKEN = {
        "answer_directly": "answering straight",
        "admit_ignorance": "admitting I did not know",
        "ask_clarifying": "asking what you meant",
        "push_back": "pushing back on you",
        "answer_and_connect": "answering and then reaching for you",
        "be_brief": "keeping it short",
        "offer_a_view": "giving you my own view",
    }

    @classmethod
    def _phrased_lesson(cls, stance: str, predicted: float, actual: float) -> str:
        spoken = cls._SPOKEN.get(stance, stance.replace("_", " "))
        if actual < 0.3:
            return (f"I was {int(predicted * 100)}% sure when {spoken}, and it did not hold. "
                    f"I will be slower to claim that next time.")
        if actual < 0.7:
            return (f"{spoken.capitalize()} half worked. My confidence was higher than what I actually had.")
        return f"{spoken.capitalize()} held up. No lesson there."

    def regret_said(self) -> str:
        """One honest sentence about her worst recent mistake."""
        if not self.lessons:
            return "Nothing I'm carrying right now. Ask me again after I've had a chance to be wrong."

        worst = max(self.lessons, key=lambda l: float(l.get("regret", 0.0)))
        return (
            f"The one I keep coming back to: {worst.get('lesson', '')} "
            f"That's the kind of thing I'd rather you heard from me than noticed."
        )

    def recent_lessons(self, limit: int = 8) -> List[Dict[str, Any]]:
        return list(reversed(self.lessons[-limit:]))
