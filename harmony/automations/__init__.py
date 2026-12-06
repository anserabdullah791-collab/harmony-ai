"""
Automations — alarms, reminders and routines she actually keeps.

He asked for "a 6am alarm". The honest shape of that request has three parts,
and only two of them are hers to give:

  * On the MacBook she can ring, speak, and show it, and she can do it while the
    machine is asleep only if the disk is awake, because a sleeping Mac runs
    nothing. That is a real limit and `install.sh` sets `pmset` wake so it holds.
  * In the dashboard and on the phone as a PWA she can ring, but only while the
    page is open, because a web page is not a background service.
  * The iQOO phone's own clock app cannot be programmed by her. Android does not
    let an outside app create a system alarm without a privileged API, and a
    sideloaded assistant has no such thing. She says that rather than claiming an
    alarm she cannot set.

So this module is the scheduler she genuinely owns: it parses what he says, keeps
the schedule across restarts, fires on time, and tells him plainly where each
alarm will actually sound.

Time handling is local wall-clock, because "six in the morning" means six where
he is standing, not six UTC. Daylight saving is handled by recomputing from the
wall clock on every tick rather than storing absolute instants.
"""

from __future__ import annotations

import json
import re
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .. import config

DATA = Path(config.get("data_dir", Path.home() / ".harmony")) / "automations.json"

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
DAY_SHORT = {d[:3]: i for i, d in enumerate(DAYS)}

_LOCK = threading.RLock()


# --------------------------------------------------------------------------
# The thing itself
# --------------------------------------------------------------------------

@dataclass
class Automation:
    """
    One alarm, reminder or routine.

    `kind` is what it is for, not what it does. What it does is `action`, and the
    action is deliberately limited to things she can actually perform: speak,
    show in the dashboard, and send a message through a connected channel.
    """

    id: str
    label: str
    kind: str = "alarm"          # alarm | reminder | routine
    at: str = "06:00"            # HH:MM, local wall clock
    days: List[int] = field(default_factory=list)   # 0=Monday, empty = one-shot
    date: str = ""               # YYYY-MM-DD for a one-shot
    enabled: bool = True
    action: str = "speak"        # speak | notify | message
    message: str = ""
    lead_minutes: int = 0        # say something this long before
    created_at: str = ""
    last_fired: str = ""
    fire_count: int = 0

    def as_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["days_label"] = ", ".join(DAYS[i].capitalize() for i in self.days) or "once"
        d["next_fire"] = next_fire_time(self)
        return d

    def describe(self) -> str:
        when = f"{self.at}"
        if self.days:
            when = f"{when} on {', '.join(DAYS[i][:3] for i in self.days)}"
        elif self.date:
            when = f"{when} on {self.date}"
        return f"{self.label} at {when}"


def _now_local() -> datetime:
    return datetime.now().astimezone()


def parse_clock(text: str) -> Optional[Tuple[int, int]]:
    """
    Read a time out of a sentence.

    Handles "6", "6am", "6:30 pm", "18:45", "six thirty", and the South Asian
    "6 baje" form, because that is how he actually talks. Returns None rather
    than guessing, so an unclear time asks instead of waking him at the wrong
    hour.
    """
    t = (text or "").lower().strip()

    # 24-hour with colon
    m = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", t)
    if m:
        return int(m.group(1)), int(m.group(2))

    # "6:30pm" without a space
    m = re.search(r"\b([01]?\d):([0-5]\d)\s*(am|pm|a\.m\.|p\.m\.)\b", t)
    if m:
        hour, minute = int(m.group(1)), int(m.group(2))
        return _apply_meridiem(hour, minute, m.group(3))

    # "6 am", "6 baje", "six thirty"
    m = re.search(r"\b(\d{1,2})\s*(am|pm|a\.m\.|p\.m\.)\b", t)
    if m:
        return _apply_meridiem(int(m.group(1)), 0, m.group(2))

    m = re.search(r"\b(\d{1,2})\s*(?::|\.)\s*([0-5]\d)\s*(?:baje|bje)\b", t)
    if m:
        return int(m.group(1)), int(m.group(2))

    m = re.search(r"\b(\d{1,2})\s*(?:baje|bje|o'clock|oclock)\b", t)
    if m:
        hour = int(m.group(1))
        # "6 baje" is ambiguous by design; in his usage the morning is meant for
        # wake-ups and the evening for reminders, which the caller decides.
        return hour % 24, 0

    words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
             "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
             "twelve": 12}
    m = re.search(r"\b(" + "|".join(words) + r")\s*(?:thirty|:30)?\s*(am|pm)?\b", t)
    if m:
        hour = words[m.group(1)]
        minute = 30 if "thirty" in t else 0
        if m.group(2):
            return _apply_meridiem(hour, minute, m.group(2))
        return hour, minute

    m = re.search(r"\b(?:at|for)\s+(\d{1,2})\b", t)
    if m:
        return int(m.group(1)) % 24, 0

    return None


def _apply_meridiem(hour: int, minute: int, marker: str) -> Tuple[int, int]:
    marker = marker.replace(".", "")
    if marker == "pm" and hour != 12:
        hour += 12
    if marker == "am" and hour == 12:
        hour = 0
    return hour % 24, minute


def parse_days(text: str) -> List[int]:
    """Which weekdays a routine repeats on. Empty means a one-shot."""
    t = (text or "").lower()
    found: List[int] = []

    if re.search(r"\b(every\s*day|daily|har\s*roz|roz)\b", t):
        return list(range(7))
    if re.search(r"\b(weekdays?|mon(day)?\s*(to|-)\s*fri(day)?)\b", t):
        return [0, 1, 2, 3, 4]
    if re.search(r"\bweekends?\b", t):
        return [5, 6]

    for i, day in enumerate(DAYS):
        if re.search(rf"\b{day}\b", t) or re.search(rf"\b{day[:3]}\b", t):
            found.append(i)

    return sorted(set(found))


def parse_relative(text: str) -> Optional[datetime]:
    """'in 20 minutes', '20 minute baad'."""
    t = (text or "").lower()
    m = re.search(r"\bin\s+(\d{1,3})\s*(minute|min|hour|hr|second|sec)s?\b", t) \
        or re.search(r"\b(\d{1,3})\s*(minute|min|hour|hr|second|sec)s?\s*(?:baad|later|mein)\b", t)
    if not m:
        return None
    amount = int(m.group(1))
    unit = m.group(2)
    if unit.startswith("hour") or unit == "hr":
        delta = timedelta(hours=amount)
    elif unit.startswith("sec"):
        delta = timedelta(seconds=amount)
    else:
        delta = timedelta(minutes=amount)
    return _now_local() + delta


def next_fire_time(automation: Automation, after: Optional[datetime] = None) -> str:
    """
    When this next sounds, as local ISO time.

    Recurring entries are computed from the wall clock every time rather than
    stored as an instant, so a clock change does not silently move his alarm by
    an hour.
    """
    if not automation.enabled:
        return ""

    now = after or _now_local()

    try:
        hour, minute = (int(x) for x in automation.at.split(":"))
    except (ValueError, AttributeError):
        return ""

    if automation.date:
        try:
            target = datetime.strptime(automation.date, "%Y-%m-%d").replace(
                hour=hour, minute=minute).astimezone()
        except ValueError:
            return ""
        return target.isoformat() if target > now else ""

    if not automation.days:
        candidate = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if candidate <= now:
            candidate += timedelta(days=1)
        return candidate.isoformat()

    for offset in range(0, 8):
        day = now + timedelta(days=offset)
        if day.weekday() not in automation.days:
            continue
        candidate = day.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if candidate > now:
            return candidate.isoformat()
    return ""


# --------------------------------------------------------------------------
# Storage
# --------------------------------------------------------------------------

def _read() -> List[Automation]:
    if not DATA.exists():
        return []
    try:
        raw = json.loads(DATA.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []

    items = []
    for row in raw.get("automations", []):
        if not isinstance(row, dict):
            continue
        known = {f for f in Automation.__dataclass_fields__}
        items.append(Automation(**{k: v for k, v in row.items() if k in known}))
    return items


def _write(items: List[Automation]) -> None:
    DATA.parent.mkdir(parents=True, exist_ok=True)
    payload = {"automations": [asdict(a) for a in items]}
    tmp = DATA.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    tmp.replace(DATA)
    try:
        DATA.chmod(0o600)
    except OSError:
        pass


# --------------------------------------------------------------------------
# Public operations
# --------------------------------------------------------------------------

def add(label: str, at: str, kind: str = "alarm", days: Optional[List[int]] = None,
        date: str = "", action: str = "speak", message: str = "",
        lead_minutes: int = 0) -> Automation:
    """Create one automation. Validates the clock before storing it."""
    try:
        hour, minute = (int(x) for x in str(at).split(":"))
    except (ValueError, AttributeError):
        raise ValueError(f"{at!r} is not a time I can keep.")

    if not 0 <= hour <= 23 or not 0 <= minute <= 59:
        raise ValueError(f"{at!r} is not a time I can keep.")

    automation = Automation(
        id=uuid.uuid4().hex[:12],
        label=(label or "Alarm").strip()[:80],
        kind=kind if kind in {"alarm", "reminder", "routine"} else "alarm",
        at=f"{hour:02d}:{minute:02d}",
        days=sorted(days or []),
        date=date,
        action=action if action in {"speak", "notify", "message"} else "speak",
        message=(message or "")[:400],
        lead_minutes=max(0, min(120, int(lead_minutes or 0))),
        created_at=_now_local().isoformat(timespec="seconds"),
    )

    with _LOCK:
        items = _read()
        items.append(automation)
        _write(items)

    return automation


def remove(identifier: str) -> Dict[str, Any]:
    """Delete by id or by label, because he will say the label."""
    with _LOCK:
        items = _read()
        target = _find(items, identifier)
        if not target:
            return {"ok": False, "message": f"I have no automation called {identifier}."}
        items = [a for a in items if a.id != target.id]
        _write(items)
        return {"ok": True, "message": f"Deleted {target.label}.", "id": target.id}


def set_enabled(identifier: str, enabled: bool) -> Dict[str, Any]:
    with _LOCK:
        items = _read()
        target = _find(items, identifier)
        if not target:
            return {"ok": False, "message": f"I have no automation called {identifier}."}
        target.enabled = enabled
        _write(items)
        return {"ok": True, "message": f"{target.label} is now "
                                       f"{'on' if enabled else 'off'}."}


def _find(items: List[Automation], identifier: str) -> Optional[Automation]:
    """Resolve by id, then exact label, then the closest label match."""
    key = (identifier or "").strip().lower()
    if not key:
        return None

    for a in items:
        if a.id == key:
            return a
    for a in items:
        if a.label.lower() == key:
            return a
    for a in items:
        if key in a.label.lower():
            return a
    return None


def list_all() -> List[Dict[str, Any]]:
    items = _read()
    items.sort(key=lambda a: (next_fire_time(a) or "9999"))
    return [a.as_dict() for a in items]


def due_now(now: Optional[datetime] = None) -> List[Automation]:
    """
    Everything that should sound at this moment.

    A two-minute grace window means a tick that was late because the machine was
    asleep still fires instead of being skipped, but a machine that was off all
    night does not wake him with six alarms at once.
    """
    now = now or _now_local()
    fired: List[Automation] = []

    with _LOCK:
        items = _read()
        changed = False

        for a in items:
            if not a.enabled:
                continue

            nxt = next_fire_time(a, after=now - timedelta(minutes=2))
            if not nxt:
                continue

            try:
                when = datetime.fromisoformat(nxt)
            except ValueError:
                continue

            if not (now - timedelta(minutes=2) <= when <= now):
                continue

            if a.last_fired and a.last_fired[:16] == when.isoformat()[:16]:
                continue

            fired.append(a)
            a.last_fired = now.isoformat(timespec="seconds")
            a.fire_count += 1
            changed = True

            # A one-shot has done its job.
            if not a.days and a.date:
                a.enabled = False

        if changed:
            _write(items)

    return fired


def describe_capability() -> str:
    """The honest answer to 'will it actually wake me'."""
    return (
        "On the MacBook I can ring and speak, and I stay awake if the disk does. "
        "In the dashboard and on your phone I can ring while the page is open. "
        "I cannot set your phone's own clock alarm, because Android does not let "
        "an outside app do that."
    )
