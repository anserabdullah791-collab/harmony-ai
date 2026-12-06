"""
The OAuth 2.0 authorisation-code flow, with PKCE.

Harmony runs on the boss's own machine, so the redirect comes back to her own
HTTPS server rather than to a cloud endpoint we control. That is what makes a
local assistant able to hold real tokens without shipping a shared secret.

Security properties, stated plainly:

* **PKCE everywhere.** A random verifier is generated per attempt and its SHA-256
  challenge is sent instead. An intercepted authorisation code is useless
  without the verifier, which never leaves this process.
* **State is single-use and expires.** Ten minutes, then it is discarded, so a
  replayed callback cannot connect an account.
* **Nothing is trusted from the callback** except the code and the state, and
  the state must match one this process issued.
"""

from __future__ import annotations

import base64
import hashlib
import secrets
import time
import urllib.parse
from typing import Any, Dict, Optional, Tuple

import httpx

from .. import config
from . import providers as provider_catalog
from . import store

_PENDING: Dict[str, Dict[str, Any]] = {}
_STATE_TTL = 600  # ten minutes


class ConnectionError_(Exception):
    """Raised with a sentence that can be shown to the boss."""


# ─────────────────────────────────────────────────────────────────────────────
# Redirect address
# ─────────────────────────────────────────────────────────────────────────────

def redirect_uri() -> str:
    """
    Where the provider sends the browser back.

    localhost is already covered by Harmony's certificate, so this works without
    any extra setup. It can be overridden for a custom domain.
    """
    override = config.get("oauth_redirect_uri")
    if override:
        return str(override)

    port = int(config.get("port", 8420))
    scheme = "https" if config.get("https", True) else "http"
    return f"{scheme}://localhost:{port}/api/connections/callback"


# ─────────────────────────────────────────────────────────────────────────────
# PKCE
# ─────────────────────────────────────────────────────────────────────────────

def _pkce_pair() -> Tuple[str, str]:
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(48)).decode("ascii").rstrip("=")
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return verifier, challenge


def _prune() -> None:
    now = time.time()
    for state in [key for key, value in _PENDING.items() if value["at"] < now - _STATE_TTL]:
        _PENDING.pop(state, None)


# ─────────────────────────────────────────────────────────────────────────────
# Step one: the URL the boss opens
# ─────────────────────────────────────────────────────────────────────────────

def authorize_url(provider_id: str) -> Dict[str, Any]:
    provider = provider_catalog.get(provider_id)
    if not provider:
        raise ConnectionError_("That app is not in the catalog.")

    if provider["auth"] != "oauth2":
        raise ConnectionError_(
            f"{provider['name']} uses a token, not an OAuth login. Paste it in the app card instead."
        )

    group = provider.get("group", provider["id"])
    credentials = store.get_credentials(group)

    if not credentials:
        raise ConnectionError_(
            f"{provider['name']} needs your own app registration first. "
            f"Open {provider.get('console', 'the provider console')} and save the client ID."
        )

    _prune()

    state = secrets.token_urlsafe(32)
    verifier, challenge = _pkce_pair()

    params = {
        "client_id": credentials["client_id"],
        "redirect_uri": redirect_uri(),
        "response_type": "code",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }

    if provider.get("scopes"):
        params["scope"] = " ".join(provider["scopes"])

    params.update(provider.get("extra_authorize") or {})

    _PENDING[state] = {
        "provider": provider_id,
        "group": group,
        "verifier": verifier,
        "at": time.time(),
    }

    url = f"{provider['authorize_url']}?{urllib.parse.urlencode(params)}"

    return {
        "provider": provider_id,
        "url": url,
        "state": state,
        "redirect_uri": redirect_uri(),
        "expires_in": _STATE_TTL,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Step two: the callback
# ─────────────────────────────────────────────────────────────────────────────

def _token_request(provider: Dict[str, Any], payload: Dict[str, str]) -> Dict[str, Any]:
    group = provider.get("group", provider["id"])
    credentials = store.get_credentials(group) or {"client_id": "", "client_secret": ""}

    headers = {"Accept": "application/json"}
    data = dict(payload)
    data["client_id"] = credentials["client_id"]

    auth = None
    if provider.get("basic_auth_token"):
        # Reddit, Notion and Spotify want HTTP Basic rather than body credentials.
        auth = (credentials["client_id"], credentials["client_secret"])
    elif credentials.get("client_secret"):
        data["client_secret"] = credentials["client_secret"]

    if provider.get("notion_version"):
        headers["Notion-Version"] = provider["notion_version"]

    try:
        with httpx.Client(timeout=30, follow_redirects=True) as client:
            response = client.post(provider["token_url"], data=data, headers=headers, auth=auth)
    except httpx.HTTPError as exc:
        raise ConnectionError_(f"Could not reach {provider['name']}: {type(exc).__name__}") from None

    if response.status_code >= 400:
        detail = response.text[:200]
        raise ConnectionError_(
            f"{provider['name']} refused the token request ({response.status_code}). {detail}"
        )

    try:
        body = response.json()
    except ValueError:
        parsed = urllib.parse.parse_qs(response.text)
        body = {key: values[0] for key, values in parsed.items()}

    if body.get("ok") is False:
        raise ConnectionError_(f"{provider['name']} refused: {body.get('error', 'unknown')}")

    return body


def exchange_code(code: str, state: str) -> Dict[str, Any]:
    """Turn an authorisation code into a stored token."""
    _prune()

    pending = _PENDING.pop(state, None)
    if not pending:
        raise ConnectionError_("That login link expired or was already used. Start again.")

    provider = provider_catalog.get(pending["provider"])
    if not provider:
        raise ConnectionError_("That app is no longer in the catalog.")

    body = _token_request(provider, {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri(),
        "code_verifier": pending["verifier"],
    })

    # Slack wraps the real token inside a nested object.
    if provider["id"] == "slack" and isinstance(body.get("access_token"), str):
        token = {
            "access_token": body["access_token"],
            "token_type": body.get("token_type", "Bearer"),
            "scope": body.get("scope", ""),
            "refresh_token": (body.get("refresh_token") or None),
            "team": (body.get("team") or {}).get("name"),
            "account": (body.get("team") or {}).get("name"),
        }
    else:
        expires_in = body.get("expires_in")
        token = {
            "access_token": body.get("access_token"),
            "token_type": body.get("token_type", "Bearer"),
            "scope": body.get("scope", ""),
            "refresh_token": body.get("refresh_token"),
            "expires_at": (time.time() + float(expires_in)) if expires_in else None,
            "account": body.get("account") or body.get("workspace_name"),
        }

    if not token["access_token"]:
        raise ConnectionError_(f"{provider['name']} did not return an access token.")

    token["connected_at"] = int(time.time())
    store.set_token(provider["id"], token)

    return {
        "ok": True,
        "provider": provider["id"],
        "name": provider["name"],
        "account": token.get("account"),
        "scope": token.get("scope"),
    }


# ─────────────────────────────────────────────────────────────────────────────
# Refresh
# ─────────────────────────────────────────────────────────────────────────────

def refresh(provider_id: str) -> Optional[str]:
    provider = provider_catalog.get(provider_id)
    if not provider:
        return None

    token = store.get_token(provider_id)
    if not token:
        return None

    refresh_token = token.get("refresh_token")
    if not refresh_token:
        return None

    try:
        body = _token_request(provider, {
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
        })
    except ConnectionError_:
        return None

    new_token = dict(token)
    new_token["access_token"] = body.get("access_token") or token.get("access_token")
    new_token["refresh_token"] = body.get("refresh_token") or refresh_token

    expires_in = body.get("expires_in")
    new_token["expires_at"] = (time.time() + float(expires_in)) if expires_in else None

    if body.get("scope"):
        new_token["scope"] = body["scope"]

    store.set_token(provider_id, new_token)
    return new_token["access_token"]


def access_token(provider_id: str) -> Optional[str]:
    """A usable token, refreshed automatically when it is close to expiring."""
    token = store.get_token(provider_id)
    if not token:
        return None

    expires_at = token.get("expires_at")
    if expires_at and time.time() > float(expires_at) - 60:
        refreshed = refresh(provider_id)
        if refreshed:
            return refreshed

    return token.get("access_token")


def revoke(provider_id: str) -> None:
    store.remove_token(provider_id)
