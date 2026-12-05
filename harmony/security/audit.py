"""
Append-only audit log.

Every command Harmony receives, every action she takes and every refusal is
written here. The boss can read it from the dashboard at any time.
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any, Dict, List

from .. import config

_lock = threading.RLock()


class AuditLog:
    def __init__(self, path: str | None = None) -> None:
        self.path = Path(path or config.get("audit_log_path"))
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def record(
        self,
        event: str,
        channel: str = "voice",
        detail: str = "",
        payload: Dict[str, Any] | None = None,
        ok: bool = True,
    ) -> None:
        entry = {
            "ts": time.time(),
            "iso": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime()),
            "event": event,
            "channel": channel,
            "ok": ok,
            "detail": detail[:2000],
            "payload": payload or {},
        }
        with _lock:
            try:
                with open(self.path, "a", encoding="utf-8") as handle:
                    handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
            except OSError:
                pass

    def tail(self, limit: int = 200) -> List[Dict[str, Any]]:
        if not self.path.exists():
            return []
        with _lock:
            try:
                lines = self.path.read_text(encoding="utf-8").splitlines()
            except OSError:
                return []
        out: List[Dict[str, Any]] = []
        for line in lines[-limit:]:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return list(reversed(out))

    def clear(self) -> None:
        with _lock:
            try:
                self.path.write_text("", encoding="utf-8")
            except OSError:
                pass


audit = AuditLog()
