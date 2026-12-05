"""
Integrity.

Harmony keeps a fingerprint of her own source. If a file changes outside her
own update flow — someone edits it by hand, or something else on the machine
writes to it — the next check notices.
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Dict, List

from .. import config

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = Path(config.get("data_dir", PACKAGE_ROOT / "data")) / "integrity.json"

# Files that legitimately change at runtime and must not be fingerprinted.
SKIP_PARTS = {"__pycache__", "data", "models", "dashboard"}
SKIP_SUFFIXES = {".pyc", ".log", ".json"}


def _own_files() -> List[Path]:
    files: List[Path] = []
    for path in sorted(PACKAGE_ROOT.rglob("*.py")):
        if any(part in SKIP_PARTS for part in path.parts):
            continue
        if path.suffix in SKIP_SUFFIXES:
            continue
        files.append(path)
    return files


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_manifest() -> Dict[str, Any]:
    """Fingerprint every source file Harmony owns."""
    return {
        "created_at": time.time(),
        "root": str(PACKAGE_ROOT),
        "files": {
            str(path.relative_to(PACKAGE_ROOT)): _digest(path)
            for path in _own_files()
        },
    }


def save_manifest() -> Dict[str, Any]:
    manifest = build_manifest()
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    try:
        MANIFEST_PATH.chmod(0o600)
    except OSError:
        pass
    return manifest


def load_manifest() -> Dict[str, Any] | None:
    if not MANIFEST_PATH.exists():
        return None
    try:
        return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def verify() -> Dict[str, Any]:
    """
    Compare the current source against the stored fingerprint.

    Returns counts plus the specific files that changed, appeared or vanished.
    """
    stored = load_manifest()
    if not stored:
        return {
            "ok": True,
            "known": False,
            "message": "No fingerprint stored yet.",
            "changed": [],
            "missing": [],
            "added": [],
        }

    current = build_manifest()
    previous = stored.get("files", {})
    now = current["files"]

    changed = [name for name in previous if name in now and previous[name] != now[name]]
    missing = [name for name in previous if name not in now]
    added = [name for name in now if name not in previous]

    clean = not (changed or missing or added)
    return {
        "ok": clean,
        "known": True,
        "message": "Source matches its fingerprint." if clean else "Source has changed since the last check.",
        "changed": changed,
        "missing": missing,
        "added": added,
        "checked_at": current["created_at"],
    }
