"""
Where credentials and tokens live.

Two separate things are stored, and they deserve different treatment.

**App credentials** (a client ID and secret the boss created himself) live in
`harmony/data/connections.json`, readable only by his user account. That is the
same protection every command-line tool on a Mac uses for its own secrets.

**Access and refresh tokens** go to the macOS Keychain, through the built-in
`security` command. That is real protection: the Keychain is encrypted at rest
and unlocked with the login password, so a stolen backup of the folder does not
hand over the boss's Gmail.

On a machine without a Keychain, tokens fall back to the same 0600 file, and
`backend` in the status output says so plainly rather than implying protection
it does not have.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional

from .. import config

STORE_PATH = config.DATA_DIR / "connections.json"
KEYCHAIN_SERVICE = "HarmonyAI"

_lock = threading.Lock()
_cache: Dict[str, Any] = {"at": 0.0, "data": None}
_CACHE_SECONDS = 2.0


# ─────────────────────────────────────────────────────────────────────────────
# The file
# ─────────────────────────────────────────────────────────────────────────────

def _empty() -> Dict[str, Any]:
    return {"apps": {}, "tokens": {}}


def _load() -> Dict[str, Any]:
    """Read the store, cached for two seconds so a page load is not ten reads."""
    now = time.time()
    if _cache["data"] is not None and now - float(_cache["at"]) < _CACHE_SECONDS:
        return _cache["data"]  # type: ignore[return-value]

    if not STORE_PATH.exists():
        data = _empty()
    else:
        try:
            data = json.loads(STORE_PATH.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            data = _empty()

    if not isinstance(data, dict):
        data = _empty()
    data.setdefault("apps", {})
    data.setdefault("tokens", {})

    _cache["data"] = data
    _cache["at"] = now
    return data


def _save(data: Dict[str, Any]) -> None:
    STORE_PATH.parent.mkdir(parents=True, exist_ok=True)

    tmp = STORE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(STORE_PATH)

    _cache["data"] = data
    _cache["at"] = time.time()


def backend() -> str:
    """How tokens are actually protected on this machine. Shown in the dashboard."""
    if platform.system() == "Darwin" and shutil.which("security"):
        return "macOS Keychain"
    return "file permissions only"


# ─────────────────────────────────────────────────────────────────────────────
# App credentials
# ─────────────────────────────────────────────────────────────────────────────

def set_credentials(group: str, client_id: str, client_secret: str) -> None:
    with _lock:
        data = _load()
        data["apps"][group] = {
            "client_id": client_id.strip(),
            "client_secret": (client_secret or "").strip(),
            "saved_at": int(time.time()),
        }
        _save(data)


def get_credentials(group: str) -> Optional[Dict[str, str]]:
    entry = _load()["apps"].get(group)
    if not entry or not entry.get("client_id"):
        return None
    return {
        "client_id": entry["client_id"],
        "client_secret": entry.get("client_secret", ""),
    }


def has_credentials(group: str) -> bool:
    return get_credentials(group) is not None


def clear_credentials(group: str) -> None:
    with _lock:
        data = _load()
        data["apps"].pop(group, None)
        _save(data)


def credential_summary() -> Dict[str, Any]:
    """Which app registrations exist, without ever returning a secret."""
    apps = _load()["apps"]
    return {
        group: {
            "client_id": entry.get("client_id", ""),
            "has_secret": bool(entry.get("client_secret")),
            "saved_at": entry.get("saved_at"),
        }
        for group, entry in apps.items()
    }


# ─────────────────────────────────────────────────────────────────────────────
# Tokens
# ─────────────────────────────────────────────────────────────────────────────

def _keychain_write(provider_id: str, payload: str) -> bool:
    try:
        subprocess.run(
            ["security", "add-generic-password",
             "-a", provider_id, "-s", KEYCHAIN_SERVICE, "-w", payload, "-U"],
            check=True, capture_output=True, timeout=15,
        )
        return True
    except (subprocess.SubprocessError, FileNotFoundError, OSError):
        return False


def _keychain_read(provider_id: str) -> Optional[str]:
    try:
        out = subprocess.run(
            ["security", "find-generic-password",
             "-a", provider_id, "-s", KEYCHAIN_SERVICE, "-w"],
            check=True, capture_output=True, text=True, timeout=15,
        )
        return out.stdout.strip() or None
    except (subprocess.SubprocessError, FileNotFoundError, OSError):
        return None


def _keychain_delete(provider_id: str) -> None:
    try:
        subprocess.run(
            ["security", "delete-generic-password",
             "-a", provider_id, "-s", KEYCHAIN_SERVICE],
            capture_output=True, timeout=15,
        )
    except (subprocess.SubprocessError, FileNotFoundError, OSError):
        pass


def set_token(provider_id: str, token: Dict[str, Any]) -> str:
    """Store a token. Returns which backend actually kept it."""
    payload = json.dumps(token, sort_keys=True)

    if platform.system() == "Darwin" and shutil.which("security"):
        if _keychain_write(provider_id, payload):
            # A stale copy in the file would shadow nothing, but leaving it is
            # untidy and confusing to read later.
            with _lock:
                data = _load()
                data["tokens"].pop(provider_id, None)
                _save(data)
            return "keychain"

    with _lock:
        data = _load()
        data["tokens"][provider_id] = token
        _save(data)
    return "file"


def get_token(provider_id: str) -> Optional[Dict[str, Any]]:
    if platform.system() == "Darwin" and shutil.which("security"):
        raw = _keychain_read(provider_id)
        if raw:
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                pass

    entry = _load()["tokens"].get(provider_id)
    return dict(entry) if isinstance(entry, dict) else None


def remove_token(provider_id: str) -> None:
    _keychain_delete(provider_id)
    with _lock:
        data = _load()
        data["tokens"].pop(provider_id, None)
        _save(data)


def token_status(provider_id: str) -> Dict[str, Any]:
    """Enough to show a badge, never enough to leak the token."""
    token = get_token(provider_id)
    if not token:
        return {"connected": False}

    expires_at = token.get("expires_at")
    expired = bool(expires_at and time.time() > float(expires_at) - 30)

    return {
        "connected": True,
        "expired": expired,
        "has_refresh": bool(token.get("refresh_token")),
        "scope": token.get("scope", ""),
        "expires_at": expires_at,
        "account": token.get("account"),
        "connected_at": token.get("connected_at"),
    }


def all_connected() -> Dict[str, Dict[str, Any]]:
    connected: Dict[str, Dict[str, Any]] = {}

    for provider_id in _load()["tokens"]:
        status = token_status(provider_id)
        if status.get("connected"):
            connected[provider_id] = status

    # Keychain-held tokens are not in the file, so ask the catalog directly.
    from . import providers as provider_catalog

    for provider in provider_catalog.all_providers():
        if provider["id"] in connected:
            continue
        status = token_status(provider["id"])
        if status.get("connected"):
            connected[provider["id"]] = status

    return connected
