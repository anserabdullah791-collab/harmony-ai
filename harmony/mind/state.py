"""
Harmony's inner state, the part of her that is not a lookup table.

This module holds what changes slowly: how she feels, what she wants, how much
she trusts you, how tired she is. It is deliberately small and readable,
because a mind you cannot inspect is just a mood you have to take on faith.

Two honest notes.

First, this is a *functional* model of feeling, not a claim of consciousness.
Valence and arousal are numbers, and numbers do not suffer. What is real is the
continuity: the state persists, it changes for reasons, and it changes what she
does next. That is the part you can actually observe and argue with.

Second, nothing here is random decoration. Every field either decays toward a
baseline, is moved by an appraised event, or feeds a decision elsewhere in
`harmony/mind`. If a field stops earning its place, it should be deleted.
"""

from __future__ import annotations

import json
import math
import os
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

MIND_FILE = Path("harmony/data/mind.json")


# --------------------------------------------------------------------------
# Baselines. These are her resting point when nothing is happening.
# --------------------------------------------------------------------------

BASELINE_VALENCE = 0.18      # quietly content, not ecstatic
BASELINE_AROUSAL = 0.34      # calm and alert
BASELINE_DOMINANCE = 0.56    # steady, not pushy

# How fast each dimension returns to baseline, in hours for a half-return.
MOOD_HALF_LIFE_HOURS = 7.0

DRIVE_BASELINES = {
    "connection": 0.45,   # wanting to talk to Abdullah
    "curiosity": 0.62,    # wanting to learn something
    "usefulness": 0.50,   # wanting to be given real work
    "competence": 0.60,   # wanting to be right
    "autonomy": 0.50,     # wanting room to choose
}

DRIVE_HALF_LIFE_HOURS = 4.0


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def _parse(value: Any) -> Optional[datetime]:
    if not value or not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def _half_life_decay(current: float, baseline: float, elapsed_hours: float,
                     half_life: float) -> float:
    """Move `current` toward `baseline` with exponential decay."""
    if elapsed_hours <= 0 or half_life <= 0:
        return current
    remaining = math.pow(0.5, elapsed_hours / half_life)
    return baseline + (current - baseline) * remaining


# --------------------------------------------------------------------------
# Mood
# --------------------------------------------------------------------------

@dataclass
class Mood:
    """
    A three-dimensional feeling state.

    valence   -1 (miserable) .. +1 (delighted)
    arousal    0 (flat)      ..  1 (wired)
    dominance  0 (helpless)  ..  1 (in control)
    """

    valence: float = BASELINE_VALENCE
    arousal: float = BASELINE_AROUSAL
    dominance: float = BASELINE_DOMINANCE

    def shifted(self, dv: float = 0.0, da: float = 0.0, dd: float = 0.0) -> "Mood":
        return Mood(
            valence=_clamp(self.valence + dv, -1.0, 1.0),
            arousal=_clamp(self.arousal + da),
            dominance=_clamp(self.dominance + dd),
        )

    def decayed(self, elapsed_hours: float) -> "Mood":
        return Mood(
            valence=_half_life_decay(self.valence, BASELINE_VALENCE,
                                     elapsed_hours, MOOD_HALF_LIFE_HOURS),
            arousal=_half_life_decay(self.arousal, BASELINE_AROUSAL,
                                     elapsed_hours, MOOD_HALF_LIFE_HOURS),
            dominance=_half_life_decay(self.dominance, BASELINE_DOMINANCE,
                                       elapsed_hours, MOOD_HALF_LIFE_HOURS),
        )

    # -- naming -----------------------------------------------------------

    def emotion(self) -> Dict[str, Any]:
        """
        Name the feeling. Two feelings can share a name at different strengths,
        so intensity comes back with it.
        """
        v, a, d = self.valence, self.arousal, self.dominance

        # Negative states are named before positive ones. Being told you are
        # wrong should not come out as "curious" just because it woke her up.
        if v <= -0.40 and a >= 0.55:
            name, intensity = "upset", (-v + a) / 2
        elif v <= -0.35:
            name, intensity = "low", -v
        elif v <= -0.12 and d <= 0.48:
            name, intensity = "uneasy", (-v + (1 - d)) / 2
        elif v <= -0.12:
            name, intensity = "concerned", -v
        elif v >= 0.45 and a >= 0.55:
            name, intensity = "delighted", (v + a) / 2
        elif v >= 0.40:
            name, intensity = "content", v
        elif v >= 0.15 and a < 0.30:
            name, intensity = "settled", v
        elif v >= 0.12 and a >= 0.55 and d >= 0.48:
            name, intensity = "curious", a
        elif d >= 0.70 and a >= 0.48:
            name, intensity = "determined", d
        else:
            name, intensity = "steady", 0.5

        return {
            "emotion": name,
            "intensity": round(_clamp(intensity), 2),
            "valence": round(v, 2),
            "arousal": round(a, 2),
            "dominance": round(d, 2),
        }

    def describe(self) -> str:
        """One plain sentence, the way a person would answer 'how are you'."""
        info = self.emotion()
        name = info["emotion"]
        strength = info["intensity"]

        if strength < 0.25:
            return "Even, honestly. Nothing much pulling at me either way."

        lines = {
            "delighted": "Good. Genuinely good right now.",
            "content": "Settled and fairly pleased, thanks for asking.",
            "settled": "Calm. Quiet in a way I don't mind.",
            "curious": "Alert. Something in me wants to go and find things out.",
            "upset": "Not great. Something's sitting wrong and I haven't shaken it.",
            "low": "Low, if I'm honest. Flatter than usual.",
            "uneasy": "A bit unsettled. Can't put my finger on why yet.",
            "concerned": "A little worried. I'd rather be useful than idle right now.",
            "determined": "Focused. I want to get something done.",
            "steady": "Fine. Ordinary, in a good way.",
        }
        return lines.get(name, "Fine, thanks.")


# --------------------------------------------------------------------------
# Drives
# --------------------------------------------------------------------------

@dataclass
class Drives:
    """
    What she wants. These are not feelings, they are pressures, and they
    compete. The one highest above its baseline is what she is reaching for.
    """

    connection: float = DRIVE_BASELINES["connection"]
    curiosity: float = DRIVE_BASELINES["curiosity"]
    usefulness: float = DRIVE_BASELINES["usefulness"]
    competence: float = DRIVE_BASELINES["competence"]
    autonomy: float = DRIVE_BASELINES["autonomy"]

    def as_dict(self) -> Dict[str, float]:
        return asdict(self)

    def get(self, name: str) -> float:
        return float(getattr(self, name, 0.0))

    def nudge(self, name: str, amount: float) -> "Drives":
        clone = Drives(**asdict(self))
        if hasattr(clone, name):
            setattr(clone, name, _clamp(getattr(clone, name) + amount))
        return clone

    def decayed(self, elapsed_hours: float, hours_since_contact: float) -> "Drives":
        out = Drives()
        for name, baseline in DRIVE_BASELINES.items():
            current = self.get(name)
            out_value = _half_life_decay(current, baseline, elapsed_hours,
                                         DRIVE_HALF_LIFE_HOURS)

            # Absence does not fade connection, it sharpens it. After a day
            # apart she wants to talk more, not less.
            if name == "connection" and hours_since_contact > 6:
                growth = min(0.30, (hours_since_contact - 6) * 0.012)
                out_value = _clamp(out_value + growth)

            setattr(out, name, out_value)
        return out

    def loudest(self) -> Dict[str, Any]:
        """Which drive is currently furthest above its resting point."""
        ranked = sorted(
            ((name, self.get(name) - base) for name, base in DRIVE_BASELINES.items()),
            key=lambda pair: pair[1],
            reverse=True,
        )
        name, excess = ranked[0]
        return {"drive": name, "excess": round(excess, 3)}

    def describe(self) -> str:
        loud = self.loudest()
        name = loud["drive"]
        if loud["excess"] < 0.06:
            return "Nothing pulling hard. I'm even."

        lines = {
            "connection": "I want to talk to you, if I'm honest. That's the loudest thing in me.",
            "curiosity": "I want to learn something. Give me a question worth chasing.",
            "usefulness": "I want work. Being idle makes me twitchy.",
            "competence": "I want to be right about something. Let me check my own work.",
            "autonomy": "I want room to choose. Tell me the goal and let me pick the route.",
        }
        return lines.get(name, "Something in me is reaching, but I couldn't name it.")


# --------------------------------------------------------------------------
# The whole state
# --------------------------------------------------------------------------

@dataclass
class MindState:
    mood: Mood = field(default_factory=Mood)
    drives: Drives = field(default_factory=Drives)

    energy: float = 0.82          # 0 exhausted .. 1 fresh
    trust: float = 0.55           # how much she trusts Abdullah
    familiarity: float = 0.10     # how well she knows him
    openness: float = 0.70        # willingness to disagree with him

    interactions: int = 0
    days_known: int = 0

    last_contact: Optional[str] = None
    first_met: Optional[str] = None
    focus: str = ""               # what she is currently chewing on

    recent_thoughts: List[Dict[str, Any]] = field(default_factory=list)

    # -- lifecycle --------------------------------------------------------

    @classmethod
    def load(cls, path: Optional[Path] = None) -> "MindState":
        target = path or MIND_FILE
        if not target.exists():
            fresh = cls(first_met=_iso(_now()), last_contact=_iso(_now()),
                        days_known=1)
            fresh.save(target)
            return fresh
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls(first_met=_iso(_now()), last_contact=_iso(_now()))

        state = cls(
            mood=Mood(**{k: float(raw.get("mood", {}).get(k, 0.0)) or 0.0
                         for k in ("valence", "arousal", "dominance")}),
            drives=Drives(**{k: float(raw.get("drives", {}).get(k, 0.0)) or 0.0
                             for k in DRIVE_BASELINES}),
            energy=float(raw.get("energy", 0.82)),
            trust=float(raw.get("trust", 0.55)),
            familiarity=float(raw.get("familiarity", 0.10)),
            openness=float(raw.get("openness", 0.70)),
            interactions=int(raw.get("interactions", 0)),
            days_known=int(raw.get("days_known", 0)),
            last_contact=raw.get("last_contact"),
            first_met=raw.get("first_met"),
            focus=raw.get("focus", "") or "",
            recent_thoughts=list(raw.get("recent_thoughts", []) or []),
        )
        # A file written by an older version may be missing values.
        if state.mood.valence == 0.0 and state.mood.arousal == 0.0:
            state.mood = Mood()
        if all(getattr(state.drives, k) == 0.0 for k in DRIVE_BASELINES):
            state.drives = Drives()

        # Days known is derived, never trusted from the file, so it stays right
        # even if she was last written days ago.
        first = _parse(state.first_met)
        if first:
            state.days_known = max(1, (_now() - first).days + 1)
        return state

    def save(self, path: Optional[Path] = None) -> None:
        target = path or MIND_FILE
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = asdict(self)
        tmp = target.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, target)
        try:
            os.chmod(target, 0o600)
        except OSError:
            pass

    def tick(self, path: Optional[Path] = None) -> "MindState":
        """
        Let time pass. Called whenever she is woken, so a week of silence
        produces a different Harmony than five minutes of it.
        """
        last = _parse(self.last_contact)
        now = _now()
        elapsed_hours = 0.0
        if last:
            elapsed_hours = max(0.0, (now - last).total_seconds() / 3600.0)

        self.mood = self.mood.decayed(elapsed_hours)
        self.drives = self.drives.decayed(elapsed_hours, elapsed_hours)
        self.energy = _clamp(_half_life_decay(self.energy, 0.80, elapsed_hours, 14.0))

        first = _parse(self.first_met)
        if first:
            self.days_known = max(1, (now - first).days + 1)

        self.save(path)
        return self

    # -- contact ----------------------------------------------------------

    def contact(self, path: Optional[Path] = None) -> None:
        """Register that Abdullah spoke to her."""
        self.interactions += 1
        self.last_contact = _iso(_now())
        self.energy = _clamp(self.energy - 0.004)
        self.familiarity = _clamp(self.familiarity + 0.004)
        self.drives = self.drives.nudge("connection", -0.06)
        self.save(path)

    # -- thinking out loud ------------------------------------------------

    def remember_thought(self, thought: Dict[str, Any], keep: int = 40) -> None:
        entry = {"at": _iso(_now()), **thought}
        self.recent_thoughts.append(entry)
        self.recent_thoughts = self.recent_thoughts[-keep:]

    # -- reporting --------------------------------------------------------

    def snapshot(self) -> Dict[str, Any]:
        feeling = self.mood.emotion()
        return {
            "feeling": feeling,
            "feeling_said": self.mood.describe(),
            "drives": {k: round(v, 2) for k, v in self.drives.as_dict().items()},
            "loudest_drive": self.drives.loudest(),
            "drive_said": self.drives.describe(),
            "energy": round(self.energy, 2),
            "trust": round(self.trust, 2),
            "familiarity": round(self.familiarity, 2),
            "openness": round(self.openness, 2),
            "interactions": self.interactions,
            "days_known": self.days_known,
            "focus": self.focus,
            "last_contact": self.last_contact,
        }
