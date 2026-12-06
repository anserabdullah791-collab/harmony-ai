"""
The engine — one thread, one tick, no cleverness.

A scheduler that tries to be clever about sleeping, catch-up and clock changes
ends up missing the one alarm that mattered. This one wakes every twenty
seconds, asks the store what is due, and hands anything due to a callback. It
does not hold state of its own beyond "am I running", so a crash costs at most
one tick.
"""

from __future__ import annotations

import threading
import time
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from . import Automation, due_now, describe_capability, list_all

TICK_SECONDS = 20

_thread: Optional[threading.Thread] = None
_stop = threading.Event()
_lock = threading.Lock()
_listeners: List[Callable[[Automation], None]] = []
_stats: Dict[str, Any] = {
    "running": False,
    "started_at": "",
    "ticks": 0,
    "fired": 0,
    "last_tick": "",
    "last_fired": "",
}


def subscribe(callback: Callable[[Automation], None]) -> None:
    """Register a sink for fired automations. The server and the agent both do."""
    if callback not in _listeners:
        _listeners.append(callback)


def _emit(automation: Automation) -> None:
    for listener in list(_listeners):
        try:
            listener(automation)
        except Exception:  # noqa: BLE001
            # One bad listener must never stop the alarm for everyone else.
            continue


def _loop() -> None:
    from ..security.audit import audit

    while not _stop.is_set():
        try:
            fired = due_now()
            _stats["ticks"] += 1
            _stats["last_tick"] = datetime.now().astimezone().isoformat(timespec="seconds")

            for automation in fired:
                _stats["fired"] += 1
                _stats["last_fired"] = automation.label
                audit.record("automation_fired", detail=automation.label, ok=True)
                _emit(automation)

        except Exception:  # noqa: BLE001
            # A scheduler that dies on one bad row stops every future alarm, so
            # the loop survives its own errors and tries again in twenty seconds.
            pass

        _stop.wait(TICK_SECONDS)


def start() -> Dict[str, Any]:
    global _thread

    with _lock:
        if _thread and _thread.is_alive():
            return {"ok": True, "message": "Already running.", "status": status()}

        _stop.clear()
        _thread = threading.Thread(target=_loop, name="harmony-automations", daemon=True)
        _thread.start()
        _stats["running"] = True
        _stats["started_at"] = datetime.now().astimezone().isoformat(timespec="seconds")

    return {"ok": True, "message": "Watching the clock.", "status": status()}


def stop() -> Dict[str, Any]:
    with _lock:
        _stop.set()
        _stats["running"] = False
    return {"ok": True, "message": "Stopped watching the clock.", "status": status()}


def status() -> Dict[str, Any]:
    items = list_all()
    return {
        **_stats,
        "count": len(items),
        "enabled": sum(1 for a in items if a.get("enabled")),
        "next": items[0].get("next_fire") if items else "",
        "next_label": items[0].get("label") if items else "",
        "capability": describe_capability(),
    }
