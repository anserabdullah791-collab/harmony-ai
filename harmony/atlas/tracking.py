"""
Tracking people on the map.

The rules here are not decoration, they are the design:

  * Every tracked person opts in themselves. Harmony cannot place someone on a
    map without them opening their own share link and pressing Allow.
  * A share link carries a random token and nothing else. No account, no
    password, no way to track anyone who did not accept.
  * Positions are stored on this MacBook, in a file only the owner can read.
    Nothing is uploaded anywhere.
  * Browser location only updates while the page is open and the person has
    granted permission. There is no background tracking, and Harmony will not
    pretend there is.

That makes Atlas a family-and-team map, which is what it is meant to be, and
not a surveillance tool, which it will not become.
"""

from __future__ import annotations

import json
import secrets
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from .. import config
from . import geo

STORE = Path(config.get("data_dir", Path.home() / ".harmony")) / "atlas_tracking.json"

MAX_TRAIL = 500          # points kept per person
STALE_SECONDS = 300      # after this, a position is "last seen", not "live"


class TrackingError(Exception):
    """A tracking request Harmony will not honour."""


# ---------------------------------------------------------------------------
# Storage
# ---------------------------------------------------------------------------

def _load() -> Dict[str, Any]:
    if not STORE.exists():
        return {"devices": {}, "people": {}, "trails": {}}
    try:
        data = json.loads(STORE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {"devices": {}, "people": {}, "trails": {}}

    for key in ("devices", "people", "trails"):
        data.setdefault(key, {})
    return data


def _save(data: Dict[str, Any]) -> None:
    STORE.parent.mkdir(parents=True, exist_ok=True)
    STORE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    try:
        STORE.chmod(0o600)
    except OSError:
        pass


# ---------------------------------------------------------------------------
# Devices — the owner's own phone and laptop
# ---------------------------------------------------------------------------

def report_device(
    name: str,
    lat: float,
    lon: float,
    accuracy: Optional[float] = None,
    source: str = "browser",
    device_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Record where one of the owner's own devices is."""
    _validate(lat, lon)

    data = _load()
    key = device_id or _match_device(data, name) or uuid.uuid4().hex[:12]

    previous = data["devices"].get(key, {})
    now = time.time()

    entry = {
        "id": key,
        "name": name or previous.get("name", "My device"),
        "lat": lat,
        "lon": lon,
        "accuracy_m": accuracy,
        "source": source,
        "updated": now,
        "first_seen": previous.get("first_seen", now),
    }
    data["devices"][key] = entry
    _append_trail(data, key, lat, lon, now)
    _save(data)

    return {"ok": True, "device": _decorate(entry)}


def _match_device(data: Dict[str, Any], name: str) -> Optional[str]:
    for key, device in data["devices"].items():
        if device.get("name", "").lower() == (name or "").lower():
            return key
    return None


def devices() -> List[Dict[str, Any]]:
    data = _load()
    return [_decorate(d) for d in data["devices"].values()]


def remove_device(device_id: str) -> Dict[str, Any]:
    data = _load()
    if device_id not in data["devices"]:
        raise TrackingError("No device with that id.")
    del data["devices"][device_id]
    data["trails"].pop(device_id, None)
    _save(data)
    return {"ok": True}


# ---------------------------------------------------------------------------
# People — anyone who accepts a share link
# ---------------------------------------------------------------------------

def invite(name: str, note: str = "") -> Dict[str, Any]:
    """
    Create a share link for someone else.

    The link is the consent mechanism. Until they open it and allow location,
    their entry stays empty and nothing about them is known.
    """
    if not name.strip():
        raise TrackingError("Give the person a name so you know who is who.")

    data = _load()
    key = uuid.uuid4().hex[:12]
    token = secrets.token_urlsafe(18)

    data["people"][key] = {
        "id": key,
        "name": name.strip(),
        "note": note.strip(),
        "token": token,
        "created": time.time(),
        "consented": False,
        "lat": None,
        "lon": None,
        "accuracy_m": None,
        "updated": None,
    }
    _save(data)

    return {
        "ok": True,
        "person": _decorate(data["people"][key]),
        "share_path": f"/track/{token}",
    }


def people() -> List[Dict[str, Any]]:
    data = _load()
    return [_decorate(p) for p in data["people"].values()]


def report_shared(token: str, lat: float, lon: float, accuracy: Optional[float] = None) -> Dict[str, Any]:
    """
    A tracked person reporting their own position.

    Authorised by the token alone, which is why the token is long and random
    and never leaves the link they were given.
    """
    _validate(lat, lon)

    data = _load()
    person = next((p for p in data["people"].values() if p.get("token") == token), None)
    if not person:
        raise TrackingError("This share link is not valid any more.")

    now = time.time()
    person["lat"] = lat
    person["lon"] = lon
    person["accuracy_m"] = accuracy
    person["updated"] = now
    person["consented"] = True

    _append_trail(data, person["id"], lat, lon, now)
    _save(data)

    return {"ok": True, "person": _decorate(person)}


def revoke(person_id: str) -> Dict[str, Any]:
    """Stop tracking someone and invalidate their link."""
    data = _load()
    if person_id not in data["people"]:
        raise TrackingError("No person with that id.")
    del data["people"][person_id]
    data["trails"].pop(person_id, None)
    _save(data)
    return {"ok": True}


def person_by_token(token: str) -> Optional[Dict[str, Any]]:
    data = _load()
    person = next((p for p in data["people"].values() if p.get("token") == token), None)
    return _decorate(person) if person else None


# ---------------------------------------------------------------------------
# Trails
# ---------------------------------------------------------------------------

def _append_trail(data: Dict[str, Any], key: str, lat: float, lon: float, when: float) -> None:
    trail = data["trails"].setdefault(key, [])
    trail.append({"lat": lat, "lon": lon, "t": when})
    if len(trail) > MAX_TRAIL:
        data["trails"][key] = trail[-MAX_TRAIL:]


def trail(key: str) -> Dict[str, Any]:
    """Someone's recent path, with how far they have moved."""
    data = _load()
    points = data["trails"].get(key, [])

    if not points:
        return {"id": key, "points": [], "distance_km": 0.0}

    distance = 0.0
    for first, second in zip(points, points[1:]):
        distance += geo.haversine((first["lat"], first["lon"]), (second["lat"], second["lon"]))

    return {
        "id": key,
        "points": points,
        "distance_km": round(distance, 2),
        "first": points[0]["t"],
        "last": points[-1]["t"],
    }


# ---------------------------------------------------------------------------
# Pairing and presentation
# ---------------------------------------------------------------------------

def everyone() -> List[Dict[str, Any]]:
    """Owner devices and tracked people in one list, for the map."""
    out = devices() + people()
    out.sort(key=lambda p: p.get("updated") or 0, reverse=True)
    return out


def between(first_id: str, second_id: str) -> Dict[str, Any]:
    """Distance and bearing between two tracked people."""
    lookup = {p["id"]: p for p in everyone()}
    first = lookup.get(first_id)
    second = lookup.get(second_id)

    if not first or not second:
        raise TrackingError("I need two tracked people to measure between.")
    if first["lat"] is None or second["lat"] is None:
        raise TrackingError("One of them has not shared a position yet.")

    a = (first["lat"], first["lon"])
    b = (second["lat"], second["lon"])
    distance = geo.haversine(a, b)
    direction = geo.bearing(a, b)

    return {
        "from": {"id": first["id"], "name": first["name"]},
        "to": {"id": second["id"], "name": second["name"]},
        "distance_km": round(distance, 2),
        "bearing": round(direction),
        "direction": geo.compass(direction),
        "straight_line": True,
    }


def _decorate(entry: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not entry:
        return {}
    updated = entry.get("updated")
    age = (time.time() - updated) if updated else None

    decorated = dict(entry)
    decorated["age_seconds"] = round(age) if age is not None else None
    decorated["live"] = bool(age is not None and age < STALE_SECONDS)
    decorated["status"] = (
        "live" if decorated["live"]
        else "recent" if age is not None and age < 3600
        else "offline" if age is not None
        else "waiting"
    )
    return decorated


def _validate(lat: float, lon: float) -> None:
    try:
        lat_f, lon_f = float(lat), float(lon)
    except (TypeError, ValueError):
        raise TrackingError("Those coordinates are not numbers.") from None

    if not (-90.0 <= lat_f <= 90.0):
        raise TrackingError("Latitude must be between -90 and 90.")
    if not (-180.0 <= lon_f <= 180.0):
        raise TrackingError("Longitude must be between -180 and 180.")
    if abs(lat_f) < 0.0001 and abs(lon_f) < 0.0001:
        raise TrackingError("0,0 is the Atlantic Ocean. That is probably a failed location read.")


def privacy_note() -> Dict[str, Any]:
    return {
        "opt_in_only": True,
        "storage": "Local file on this MacBook, readable only by your user account.",
        "uploaded": False,
        "background_tracking": False,
        "explanation": (
            "Everyone on this map accepted a share link themselves. Location only "
            "updates while their page is open. Nothing leaves this machine."
        ),
    }
