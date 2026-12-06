"""
The one place the rest of Harmony talks to about apps.

Everything above this line (routes, dashboard, voice skill) uses these functions
and never touches tokens directly.
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from .. import config
from . import actions, oauth, providers, store


def list_apps() -> Dict[str, Any]:
    """The catalog, each entry carrying its real connection state."""
    connected = store.all_connected()
    credentials = store.credential_summary()

    apps: List[Dict[str, Any]] = []

    for provider in providers.all_providers():
        entry = dict(provider)
        group = provider.get("group", provider["id"])

        status = connected.get(provider["id"]) or {"connected": False}
        entry["connected"] = bool(status.get("connected"))
        entry["expired"] = bool(status.get("expired"))
        entry["account"] = status.get("account")
        entry["connected_at"] = status.get("connected_at")

        entry["needs_credentials"] = (
            provider["auth"] == "oauth2" and group not in credentials
        )
        entry["credentials_saved"] = group in credentials
        entry["wired"] = bool(provider.get("wired")) and actions.supported(provider["id"])

        apps.append(entry)

    return {
        "ok": True,
        "apps": apps,
        "summary": providers.summary(),
        "token_storage": store.backend(),
        "redirect_uri": oauth.redirect_uri(),
        "credentials": credentials,
    }


def start_oauth(provider_id: str) -> Dict[str, Any]:
    """Begin a login. Returns the URL the browser should open."""
    return oauth.authorize_url(provider_id)


def finish_oauth(code: str, state: str) -> Dict[str, Any]:
    return oauth.exchange_code(code, state)


def disconnect(provider_id: str) -> Dict[str, Any]:
    if not providers.exists(provider_id):
        raise oauth.ConnectionError_("That app is not in the catalog.")
    oauth.revoke(provider_id)
    return {"ok": True, "provider": provider_id, "disconnected": True}


def save_credentials(group: str, client_id: str, client_secret: str) -> Dict[str, Any]:
    if not (client_id or "").strip():
        raise oauth.ConnectionError_("A client ID is required.")
    store.set_credentials(group, client_id, client_secret)
    return {"ok": True, "group": group, "saved": True}


def save_token(provider_id: str, token: str) -> Dict[str, Any]:
    """For providers that use a pasted token rather than an OAuth login."""
    provider = providers.get(provider_id)
    if not provider:
        raise oauth.ConnectionError_("That app is not in the catalog.")
    if provider["auth"] != "token":
        raise oauth.ConnectionError_(
            f"{provider['name']} uses an OAuth login, not a pasted token."
        )
    if not (token or "").strip():
        raise oauth.ConnectionError_("The token is empty.")

    store.set_token(provider_id, {
        "access_token": token.strip(),
        "token_type": provider.get("token_field", "token"),
        "connected_at": int(time.time()),
        "account": provider["name"],
    })
    return {"ok": True, "provider": provider_id, "saved": True,
            "backend": store.backend()}


def test(provider_id: str) -> Dict[str, Any]:
    """A harmless read, to prove the connection actually works."""
    provider = providers.get(provider_id)
    if not provider:
        return {"ok": False, "reason": "That app is not in the catalog."}

    if not store.token_status(provider_id).get("connected"):
        return {"ok": False, "reason": f"{provider['name']} is not connected."}

    probes = {
        "gmail": ("unread_count", {}),
        "outlook": ("unread_count", {}),
        "gcal": ("today", {"limit": 1}),
        "mscal": ("today", {"limit": 1}),
        "gdrive": ("list", {"limit": 1}),
        "gtasks": ("list", {"limit": 1}),
        "youtube": ("channel", {}),
        "slack": ("channels", {}),
        "discord": ("me", {}),
        "telegram": ("me", {}),
        "instagram": ("profile", {}),
        "x": ("me", {}),
        "linkedin": ("me", {}),
        "reddit": ("me", {}),
        "github": ("me", {}),
        "notion": ("search", {"limit": 1}),
        "linear": ("me", {}),
        "todoist": ("tasks", {}),
        "spotify": ("now_playing", {}),
        "dropbox": ("list", {"limit": 1}),
        "zoom": ("me", {}),
    }

    probe = probes.get(provider_id)
    if not probe:
        return {"ok": False, "reason": f"{provider['name']} has no test action yet."}

    try:
        result = actions.call(provider_id, probe[0], probe[1])
    except actions.ActionError as exc:
        return {"ok": False, "reason": str(exc)}

    return {"ok": True, "provider": provider_id, "action": probe[0],
            "sample": result.get("result")}


def run(provider_id: str, action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return actions.call(provider_id, action, params)


def connected_names() -> List[str]:
    connected = store.all_connected()
    names: List[str] = []
    for provider in providers.all_providers():
        if provider["id"] in connected:
            names.append(provider["name"])
    return names


def brief() -> Dict[str, Any]:
    """A short summary for voice answers."""
    names = connected_names()
    return {
        "count": len(names),
        "connected": names,
        "available": providers.count(),
        "wired": providers.wired_count(),
    }
