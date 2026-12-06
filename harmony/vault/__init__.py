"""
The vault — secret projects, sealed on disk.

He asked for projects that open only with his voice, his iris and his
fingerprint. Two of those three are real, one is not, and pretending otherwise
would be the worst thing this module could do.

What is real, and what this file implements:

  * **AES-256-GCM**, authenticated, so a modified file fails to open rather than
    decrypting into something subtly wrong.
  * **scrypt** key derivation at 2^15 work factor, so a stolen file cannot be
    brute-forced at any speed that matters.
  * **Nothing in plaintext, ever.** The vault key exists only in memory while
    unlocked, and dies on lock, on idle timeout, and on process exit.
  * **A voiceprint gate**, because the agent already refuses commands from other
    voices before this module is reached.

What is not real:

  * **Iris.** A selfie camera has no infrared, so it photographs a colour image
    that a printed photo can reproduce. Calling that iris recognition would be
    security theatre, so it is not offered here.
  * **Fingerprint from inside this process.** macOS Touch ID needs a signed
    native helper using LocalAuthentication. The hook exists (`touch_id_hook`)
    but it is not wired to a signed binary, so it reports unavailable rather
    than faking a green tick.

The gate is therefore: his voice, then his passphrase. That is a genuinely
strong pair, and it is honest about being two factors rather than three.

The trade-off he must accept, stated plainly: if he forgets the passphrase, the
contents are gone. There is no recovery path, because a recovery path is a
second key and a second key is a second way in.
"""

from __future__ import annotations

import base64
import json
import os
import secrets
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from .. import config

try:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.exceptions import InvalidTag
    CRYPTO = True
except Exception:  # noqa: BLE001
    CRYPTO = False

ROOT = Path(config.get("data_dir", Path.home() / ".harmony")) / "vault"
META = ROOT / "vault.json"
PROJECTS = ROOT / "projects"

SCRYPT_N = 2 ** 15
SCRYPT_R = 8
SCRYPT_P = 1
KEY_BYTES = 32
NONCE_BYTES = 12

IDLE_LOCK_SECONDS = 15 * 60

_lock = threading.RLock()
_session: Dict[str, Any] = {
    "key": None,
    "unlocked_at": 0.0,
    "last_used": 0.0,
    "opened": "",
}


# --------------------------------------------------------------------------
# Key handling
# --------------------------------------------------------------------------

def _derive(passphrase: str, salt: bytes) -> bytes:
    """scrypt, deliberately slow, so a stolen file is not a weekend project."""
    from hashlib import scrypt

    # maxmem has to be set explicitly: 128 * n * r is 32 MiB at these settings,
    # which is exactly OpenSSL's default ceiling, so it fails by one byte rather
    # than working. Doubling it leaves headroom without weakening the work factor.
    return scrypt(
        passphrase.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=KEY_BYTES,
        maxmem=128 * SCRYPT_N * SCRYPT_R * 2,
    )


def _meta() -> Dict[str, Any]:
    if not META.exists():
        return {}
    try:
        return json.loads(META.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_meta(data: Dict[str, Any]) -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    tmp = META.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(META)
    try:
        META.chmod(0o600)
    except OSError:
        pass


def is_initialised() -> bool:
    return bool(_meta().get("salt"))


def create(passphrase: str) -> Dict[str, Any]:
    """
    Make the vault for the first time.

    Stores a verifier: a fixed string encrypted under the derived key. Opening
    the vault proves the passphrase by decrypting it, which also proves the file
    has not been tampered with.
    """
    if not CRYPTO:
        return {"ok": False, "message": "The cryptography library is not installed."}
    if is_initialised():
        return {"ok": False, "message": "The vault already exists."}
    if len(passphrase or "") < 8:
        return {"ok": False, "message": "Use at least eight characters. This is the only key."}

    salt = secrets.token_bytes(16)
    key = _derive(passphrase, salt)
    nonce = secrets.token_bytes(NONCE_BYTES)
    verifier = AESGCM(key).encrypt(nonce, b"harmony-vault-v1", None)

    _save_meta({
        "version": 1,
        "salt": base64.b64encode(salt).decode(),
        "verifier": base64.b64encode(nonce + verifier).decode(),
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "scrypt": {"n": SCRYPT_N, "r": SCRYPT_R, "p": SCRYPT_P},
    })

    _session.update({"key": key, "unlocked_at": time.time(),
                     "last_used": time.time(), "opened": ""})

    from ..security.audit import audit

    audit.record("vault_create", detail="vault created", ok=True)
    return {"ok": True, "message": "Vault created and unlocked."}


def unlock(passphrase: str) -> Dict[str, Any]:
    """Open the vault. Fails closed on a wrong passphrase or a tampered file."""
    if not CRYPTO:
        return {"ok": False, "message": "The cryptography library is not installed."}

    meta = _meta()
    if not meta.get("salt"):
        return {"ok": False, "message": "There is no vault yet."}

    salt = base64.b64decode(meta["salt"])
    key = _derive(passphrase, salt)

    try:
        blob = base64.b64decode(meta["verifier"])
        AESGCM(key).decrypt(blob[:NONCE_BYTES], blob[NONCE_BYTES:], None)
    except (InvalidTag, ValueError, KeyError):
        from ..security.audit import audit

        audit.record("vault_unlock", detail="wrong passphrase", ok=False)
        return {"ok": False, "message": "That passphrase does not open it."}

    with _lock:
        _session.update({"key": key, "unlocked_at": time.time(),
                         "last_used": time.time(), "opened": ""})

    from ..security.audit import audit

    audit.record("vault_unlock", detail="unlocked", ok=True)
    return {"ok": True, "message": "Unlocked."}


def lock() -> Dict[str, Any]:
    """Drop the key. The bytes are gone from memory; nothing is written."""
    with _lock:
        _session.update({"key": None, "unlocked_at": 0.0, "last_used": 0.0, "opened": ""})

    from ..security.audit import audit

    audit.record("vault_lock", detail="locked", ok=True)
    return {"ok": True, "message": "Locked."}


def _key_or_none() -> Optional[bytes]:
    """
    The live key, or None.

    Idle timeout is enforced here rather than in a timer, so there is exactly one
    place that can decide the vault is open.
    """
    with _lock:
        key = _session.get("key")
        if not key:
            return None
        if time.time() - _session.get("last_used", 0) > IDLE_LOCK_SECONDS:
            _session.update({"key": None, "unlocked_at": 0.0,
                             "last_used": 0.0, "opened": ""})
            return None
        _session["last_used"] = time.time()
        return key


def is_unlocked() -> bool:
    return _key_or_none() is not None


def status() -> Dict[str, Any]:
    unlocked = is_unlocked()
    return {
        "initialised": is_initialised(),
        "unlocked": unlocked,
        "projects": len(list_projects()) if unlocked else None,
        "idle_lock_seconds": IDLE_LOCK_SECONDS,
        "crypto": CRYPTO,
        "factors": {
            "voice": True,
            "passphrase": True,
            "touch_id": touch_id_hook(),
            "iris": "unavailable: a selfie camera has no infrared and a printed "
                    "photo defeats it, so it is not offered as a lock",
        },
        "recovery": "none, by design: a recovery path would be a second key",
    }


def touch_id_hook() -> str:
    """
    Whether macOS Touch ID can be used from here.

    It needs a signed native helper. Until one exists this reports unavailable
    rather than showing a lock icon that does nothing.
    """
    if os.uname().sysname != "Darwin":
        return "unavailable: not macOS"
    return "unavailable: needs a signed LocalAuthentication helper, not yet built"


# --------------------------------------------------------------------------
# Sealing and opening
# --------------------------------------------------------------------------

def _seal(key: bytes, payload: Dict[str, Any]) -> bytes:
    nonce = secrets.token_bytes(NONCE_BYTES)
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    return nonce + AESGCM(key).encrypt(nonce, body, None)


def _open(key: bytes, blob: bytes) -> Dict[str, Any]:
    plain = AESGCM(key).decrypt(blob[:NONCE_BYTES], blob[NONCE_BYTES:], None)
    return json.loads(plain.decode("utf-8"))


def _project_path(project_id: str) -> Path:
    safe = "".join(c for c in project_id if c.isalnum() or c in "-_")[:40]
    return PROJECTS / f"{safe}.vault"


def _write_project(key: bytes, project_id: str, payload: Dict[str, Any]) -> None:
    PROJECTS.mkdir(parents=True, exist_ok=True)
    path = _project_path(project_id)
    path.write_bytes(_seal(key, payload))
    try:
        path.chmod(0o600)
    except OSError:
        pass


def _read_project(key: bytes, project_id: str) -> Optional[Dict[str, Any]]:
    path = _project_path(project_id)
    if not path.exists():
        return None
    try:
        return _open(key, path.read_bytes())
    except (InvalidTag, ValueError, OSError):
        # A tampered or truncated file. Returning None is the safe answer; the
        # caller reports it rather than guessing at partial contents.
        return None


def list_projects() -> List[Dict[str, Any]]:
    """Titles only. Never contents, so listing works without opening anything."""
    key = _key_or_none()
    if not key:
        return []

    rows: List[Dict[str, Any]] = []
    if not PROJECTS.exists():
        return rows

    for path in sorted(PROJECTS.glob("*.vault")):
        payload = _read_project(key, path.stem)
        if not payload:
            rows.append({"id": path.stem, "title": "(unreadable)", "broken": True})
            continue
        rows.append({
            "id": payload.get("id", path.stem),
            "title": payload.get("title", "Untitled"),
            "entries": len(payload.get("entries", [])),
            "created_at": payload.get("created_at", ""),
            "updated_at": payload.get("updated_at", ""),
            "broken": False,
        })

    rows.sort(key=lambda r: r.get("updated_at") or "", reverse=True)
    return rows


def create_project(title: str, description: str = "") -> Dict[str, Any]:
    key = _key_or_none()
    if not key:
        return {"ok": False, "message": "The vault is locked."}

    title = (title or "").strip()[:80]
    if not title:
        return {"ok": False, "message": "What should I call it?"}

    for row in list_projects():
        if row.get("title", "").lower() == title.lower():
            return {"ok": False, "message": f"There is already a project called {title}."}

    project_id = uuid.uuid4().hex[:12]
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    _write_project(key, project_id, {
        "id": project_id,
        "title": title,
        "description": (description or "")[:400],
        "created_at": now,
        "updated_at": now,
        "entries": [],
    })

    from ..security.audit import audit

    audit.record("vault_project", detail=f"created {title}", ok=True)
    return {"ok": True, "message": f"Created {title}.", "id": project_id}


def add_entry(project: str, name: str, content: str) -> Dict[str, Any]:
    """Append or replace a named entry inside a project."""
    key = _key_or_none()
    if not key:
        return {"ok": False, "message": "The vault is locked."}

    row = _resolve(project)
    if not row:
        return {"ok": False, "message": f"There is no project called {project}."}

    payload = _read_project(key, row["id"])
    if not payload:
        return {"ok": False, "message": "That file is unreadable. I will not guess at it."}

    now = datetime.now().astimezone().isoformat(timespec="seconds")
    entries = [e for e in payload.get("entries", []) if e.get("name") != name]
    entries.append({"name": (name or "note")[:60], "content": content or "",
                    "updated_at": now})

    payload["entries"] = entries
    payload["updated_at"] = now
    _write_project(key, row["id"], payload)

    from ..security.audit import audit

    audit.record("vault_write", detail=f"{row['title']} / {name}", ok=True)
    return {"ok": True, "message": f"Saved {name} in {row['title']}."}


def read_entry(project: str, name: str = "") -> Dict[str, Any]:
    key = _key_or_none()
    if not key:
        return {"ok": False, "message": "The vault is locked."}

    row = _resolve(project)
    if not row:
        return {"ok": False, "message": f"There is no project called {project}."}

    payload = _read_project(key, row["id"])
    if not payload:
        return {"ok": False, "message": "That file is unreadable. I will not guess at it."}

    entries = payload.get("entries", [])
    if not name:
        names = ", ".join(e.get("name", "") for e in entries) or "nothing in it yet"
        return {"ok": True, "message": f"{row['title']} has: {names}.",
                "entries": [e.get("name") for e in entries]}

    for entry in entries:
        if entry.get("name", "").lower() == name.lower():
            from ..security.audit import audit

            audit.record("vault_read", detail=f"{row['title']} / {name}", ok=True)
            return {"ok": True, "message": entry.get("content", ""),
                    "content": entry.get("content", ""), "name": entry.get("name")}

    return {"ok": False, "message": f"{row['title']} has no entry called {name}."}


def delete_project(project: str) -> Dict[str, Any]:
    key = _key_or_none()
    if not key:
        return {"ok": False, "message": "The vault is locked."}

    row = _resolve(project)
    if not row:
        return {"ok": False, "message": f"There is no project called {project}."}

    path = _project_path(row["id"])
    try:
        path.unlink()
    except OSError as exc:
        return {"ok": False, "message": f"Could not delete it: {exc}"}

    from ..security.audit import audit

    audit.record("vault_delete", detail=f"deleted {row['title']}", ok=True)
    return {"ok": True, "message": f"Deleted {row['title']}."}


def _resolve(project: str) -> Optional[Dict[str, Any]]:
    key = (project or "").strip().lower()
    rows = list_projects()
    for row in rows:
        if row.get("id") == key:
            return row
    for row in rows:
        if row.get("title", "").lower() == key:
            return row
    for row in rows:
        if key and key in row.get("title", "").lower():
            return row
    return None
