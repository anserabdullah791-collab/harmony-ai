"""
Alerts — what gets raised, what gets remembered, and what stays quiet.

The hard part of an alerting system is not raising alerts. It is not raising the
wrong ones. A warning that fires for a magnitude 4 quake 700 kilometres away
teaches him to ignore the one that matters, so every alert here has to earn its
interruption.

Three rules:

1. **Deduplicate by identity, not by time.** The same quake appears in the hourly
   feed, the daily feed and EMSC. He gets told once.
2. **Rank by what it means for him**, not by how dramatic the headline is.
3. **Persist**, so a restart does not re-announce yesterday's earthquake.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

ALERT_FILE = Path("harmony/data/sentinel_alerts.jsonl")
SEEN_FILE = Path("harmony/data/sentinel_seen.json")

# How long an id stays "already told him about". Long enough to cover a feed
# window, short enough that the file cannot grow forever.
SEEN_TTL = 3 * 24 * 3600
MAX_SEEN = 3000


@dataclass
class Alert:
    """One thing worth telling him, with its own honest label."""

    id: str
    kind: str                  # quake | cyber | area | watch
    severity: str              # critical | high | medium | low
    title: str
    spoken: str
    detail: str = ""
    evidence: str = ""
    url: str = ""
    data: Dict[str, Any] = field(default_factory=dict)
    raised_at: float = field(default_factory=time.time)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "severity": self.severity,
            "title": self.title,
            "spoken": self.spoken,
            "detail": self.detail,
            "evidence": self.evidence,
            "url": self.url,
            "data": self.data,
            "at": datetime.fromtimestamp(self.raised_at).isoformat(timespec="seconds"),
        }


SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}


def _ensure(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


# --------------------------------------------------------------------------
# The seen store
# --------------------------------------------------------------------------

def _load_seen() -> Dict[str, float]:
    if not SEEN_FILE.exists():
        return {}
    try:
        raw = json.loads(SEEN_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    cutoff = time.time() - SEEN_TTL
    return {k: v for k, v in raw.items() if isinstance(v, (int, float)) and v >= cutoff}


def _save_seen(seen: Dict[str, float]) -> None:
    _ensure(SEEN_FILE)
    if len(seen) > MAX_SEEN:
        newest = sorted(seen.items(), key=lambda kv: kv[1], reverse=True)[:MAX_SEEN]
        seen = dict(newest)
    tmp = SEEN_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(seen, indent=2), encoding="utf-8")
    os.replace(tmp, SEEN_FILE)
    try:
        os.chmod(SEEN_FILE, 0o600)
    except OSError:
        pass


def already_seen(alert_id: str) -> bool:
    return alert_id in _load_seen()


def mark_seen(alert_id: str) -> None:
    seen = _load_seen()
    seen[alert_id] = time.time()
    _save_seen(seen)


# --------------------------------------------------------------------------
# The alert log
# --------------------------------------------------------------------------

def record(alert: Alert) -> None:
    _ensure(ALERT_FILE)
    try:
        with ALERT_FILE.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(alert.as_dict()) + "\n")
        os.chmod(ALERT_FILE, 0o600)
    except OSError:
        pass


def history(limit: int = 40) -> List[Dict[str, Any]]:
    if not ALERT_FILE.exists():
        return []
    try:
        lines = ALERT_FILE.read_text(encoding="utf-8").splitlines()[-limit:]
    except OSError:
        return []

    rows = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    rows.reverse()
    return rows


def clear() -> Dict[str, Any]:
    removed = 0
    for path in (ALERT_FILE, SEEN_FILE):
        try:
            if path.exists():
                path.unlink()
                removed += 1
        except OSError:
            pass
    return {"ok": True, "removed": removed}


# --------------------------------------------------------------------------
# Delivery
# --------------------------------------------------------------------------

def _mac_notification(title: str, body: str) -> bool:
    """
    A real macOS banner, so a critical alert reaches him even when the dashboard
    is closed. Silently no-ops on anything that is not a Mac.
    """
    import platform
    import shutil
    import subprocess

    if platform.system() != "darwin" or not shutil.which("osascript"):
        return False

    safe_title = title.replace('"', "'")[:80]
    safe_body = body.replace('"', "'")[:200]
    script = f'display notification "{safe_body}" with title "{safe_title}" sound name "Ping"'
    try:
        subprocess.run(["osascript", "-e", script], capture_output=True, timeout=6)
        return True
    except Exception:  # noqa: BLE001
        return False


def _speak(text: str) -> bool:
    try:
        from ..voice import speaker

        speaker.speak(text)
        return True
    except Exception:  # noqa: BLE001
        return False


def deliver(alert: Alert, *, notify: bool = True, speak: bool = False) -> Dict[str, Any]:
    """
    Get this alert to him, by every route that actually works here.

    Critical alerts always get a desktop banner. Speaking is opt-in because
    interrupting his Mac's audio uninvited is its own kind of rude.
    """
    record(alert)
    mark_seen(alert.id)

    delivered = {"banner": False, "spoken": False}

    if notify and alert.severity in {"critical", "high"}:
        delivered["banner"] = _mac_notification(alert.title, alert.spoken)

    if speak:
        delivered["spoken"] = _speak(alert.spoken)

    return {"ok": True, "alert": alert.as_dict(), "delivered": delivered}


def sort_alerts(alerts: Iterable[Alert]) -> List[Alert]:
    return sorted(alerts, key=lambda a: (SEVERITY_ORDER.get(a.severity, 9), -a.raised_at))
