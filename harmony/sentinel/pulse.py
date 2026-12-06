"""
Pulse — the part that watches without being asked.

A background thread that wakes on a slow timer, checks the real feeds, and only
raises something when it clears the bar. It is deliberately boring: no model
calls, no cleverness, no chance of a loop that costs money at three in the
morning.

Interval is a minute by default. Feeds are cached upstream, so a pulse usually
costs nothing at all. Every check records its own outcome so the dashboard can
prove it is alive rather than merely claiming to be.
"""

from __future__ import annotations

import threading
import time
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from .. import config
from . import alerts as alert_store
from . import cyber, quake, watch

_state_lock = threading.Lock()
_state: Dict[str, Any] = {
    "running": False,
    "started_at": None,
    "last_check": None,
    "last_duration": 0.0,
    "checks": 0,
    "raised": 0,
    "errors": [],
    "last_alerts": [],
}

_thread: Optional[threading.Thread] = None
_stop = threading.Event()


def status() -> Dict[str, Any]:
    with _state_lock:
        snapshot = dict(_state)
    snapshot["interval_seconds"] = int(config.get("sentinel_interval", 60))
    snapshot["enabled"] = bool(config.get("sentinel_enabled", True))
    return snapshot


def _note_error(message: str) -> None:
    with _state_lock:
        errors = _state.get("errors") or []
        errors.insert(0, {
            "at": datetime.now().isoformat(timespec="seconds"),
            "message": str(message)[:200],
        })
        _state["errors"] = errors[:5]


# --------------------------------------------------------------------------
# Turning feeds into alerts
# --------------------------------------------------------------------------

def quake_alerts(rows: Optional[List[quake.Quake]] = None) -> List[alert_store.Alert]:
    """
    Earthquakes worth waking him for, each one labelled as detected not predicted.
    """
    rows = rows if rows is not None else quake.recent()
    raised: List[alert_store.Alert] = []

    for row in rows:
        if row.magnitude < quake.MIN_MAGNITUDE:
            continue

        # Severity is about what it does to him, not what it did to the Richter
        # scale. A big quake across the country is news. A moderate one under his
        # feet is an emergency.
        if row.distance_km <= 60 and row.intensity >= 4.0:
            severity = "critical"
        elif row.distance_km <= 150 and row.intensity >= 3.0:
            severity = "high"
        elif row.felt:
            severity = "medium"
        else:
            continue

        # If it is old and far, the moment has passed and it is no longer news.
        if row.already_passed and row.age_seconds > 6 * 3600:
            continue

        alert_id = f"quake:{row.id or f'{row.lat:.2f},{row.lon:.2f}'}"

        raised.append(alert_store.Alert(
            id=alert_id,
            kind="quake",
            severity=severity,
            title=f"Earthquake M{row.magnitude:.1f} — {row.distance_km:.0f} km {row.direction}",
            spoken=row.sentence(),
            detail=row.place,
            evidence=row.source,
            url=row.url,
            data=row.as_dict(),
        ))

    return raised


def cyber_alerts() -> List[alert_store.Alert]:
    """Only the exploited-in-the-wild entries that touch software he runs."""
    raised: List[alert_store.Alert] = []

    for row in cyber.matches_his_stack():
        alert_id = f"cisa:{row['cve']}:{row['matched']}"
        raised.append(alert_store.Alert(
            id=alert_id,
            kind="cyber",
            severity="high" if row.get("ransomware") else "medium",
            title=f"{row['cve']} exploited in {row['product']}",
            spoken=(
                f"Security: {row['cve']} in {row['vendor']} {row['product']} is being "
                f"exploited in the wild right now"
                + (", and it is being used in ransomware." if row.get("ransomware") else ".")
            ),
            detail=row.get("name", ""),
            evidence="CISA known exploited vulnerabilities",
            url=f"https://nvd.nist.gov/vuln/detail/{row['cve']}",
            data=row,
        ))

    return raised


def area_alerts() -> List[alert_store.Alert]:
    """
    Big disasters near him. Aircraft are deliberately excluded: there is always
    an aeroplane within 500 km of Lahore, and alerting on that is noise.
    """
    raised: List[alert_store.Alert] = []

    try:
        found = watch.disasters()
    except Exception as exc:  # noqa: BLE001
        _note_error(f"disasters: {exc}")
        return raised

    for row in found.get("alerts", []):
        severity_raw = str(row.get("severity") or "").lower()
        if severity_raw in {"green", "low"}:
            continue

        alert_id = f"gdacs:{row.get('id') or row.get('title', '')[:40]}"
        raised.append(alert_store.Alert(
            id=alert_id,
            kind="area",
            severity="high" if severity_raw in {"red", "orange"} else "medium",
            title=f"{row.get('type', 'Alert').title()} — {row['distance_km']:.0f} km {row['direction']}",
            spoken=(
                f"{row.get('type', 'An alert')} about {row['distance_km']:.0f} kilometres "
                f"{row['direction']} of you. {row.get('title', '')}"
            ),
            detail=row.get("title", ""),
            evidence="GDACS",
            url=row.get("url", ""),
            data=row,
        ))

    return raised


# --------------------------------------------------------------------------
# One pass
# --------------------------------------------------------------------------

def check(deliver: bool = True) -> Dict[str, Any]:
    """
    Look at everything once and raise whatever clears the bar.

    Anything already seen is dropped silently, which is what makes a one minute
    pulse safe: the second pass over the same earthquake says nothing.
    """
    started = time.time()
    raised: List[alert_store.Alert] = []

    for collector, name in (
        (quake_alerts, "quake"),
        (cyber_alerts, "cyber"),
        (area_alerts, "area"),
    ):
        try:
            raised.extend(collector())
        except Exception as exc:  # noqa: BLE001
            _note_error(f"{name}: {exc}")

    fresh = [a for a in raised if not alert_store.already_seen(a.id)]
    fresh = alert_store.sort_alerts(fresh)

    delivered = []
    if deliver:
        for alert in fresh:
            try:
                alert_store.deliver(
                    alert,
                    notify=True,
                    speak=alert.severity == "critical"
                    and bool(config.get("sentinel_speak_critical", True)),
                )
                delivered.append(alert.as_dict())
            except Exception as exc:  # noqa: BLE001
                _note_error(f"deliver: {exc}")
    else:
        for alert in fresh:
            alert_store.mark_seen(alert.id)

    duration = round(time.time() - started, 2)

    with _state_lock:
        _state["last_check"] = datetime.now().isoformat(timespec="seconds")
        _state["last_duration"] = duration
        _state["checks"] = int(_state.get("checks", 0)) + 1
        _state["raised"] = int(_state.get("raised", 0)) + len(delivered)
        _state["last_alerts"] = [a.as_dict() for a in fresh[:6]]

    return {
        "ok": True,
        "checked_at": _state["last_check"],
        "duration": duration,
        "found": len(raised),
        "raised": [a.as_dict() for a in fresh],
        "delivered": len(delivered),
    }


# --------------------------------------------------------------------------
# The loop
# --------------------------------------------------------------------------

def _loop() -> None:
    while not _stop.is_set():
        try:
            if bool(config.get("sentinel_enabled", True)):
                check(deliver=True)
        except Exception as exc:  # noqa: BLE001
            _note_error(f"loop: {exc}")

        interval = max(30, int(config.get("sentinel_interval", 60)))
        _stop.wait(interval)


def start() -> Dict[str, Any]:
    global _thread

    if _thread and _thread.is_alive():
        return {"ok": True, "already": True, "status": status()}

    _stop.clear()
    _thread = threading.Thread(target=_loop, name="sentinel-pulse", daemon=True)
    _thread.start()

    with _state_lock:
        _state["running"] = True
        _state["started_at"] = datetime.now().isoformat(timespec="seconds")

    return {"ok": True, "started": True, "status": status()}


def stop() -> Dict[str, Any]:
    global _thread

    _stop.set()
    if _thread and _thread.is_alive():
        _thread.join(timeout=5)
    _thread = None

    with _state_lock:
        _state["running"] = False

    return {"ok": True, "stopped": True, "status": status()}


def capability_note() -> str:
    return (
        "I check every minute for earthquakes near you, vulnerabilities being "
        "exploited in software you run, and big disasters in your region. "
        "Anything already reported stays quiet the second time."
    )
