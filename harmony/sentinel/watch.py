"""
Area watch — what is moving and happening around him.

The request was the hardest one in the whole message: warn me if a missile is
coming, within 500 km, tell me which missile it is, and tell me where to go to be
safe.

Three parts, and only two of them are real.

**Real.** Aircraft around him, from public ADS-B. Disasters and alerts from
GDACS, which is the UN's own aggregator. News events placed on a map. These are
observable facts and she reports them as such.

**Real but incomplete.** Ships, if he supplies an AIS key. The free feeds are
either gone or rate-limited to uselessness, so without a key this stays dark
rather than guessing.

**Not real, and dangerous to fake.** Missile launch detection. Launch warning is
classified military capability. No public feed announces a launch. A civilian
assistant claiming to see an inbound missile would be inventing the most
alarming thing a person can hear.

So what she does instead, honestly:

  * Monitors official and newswire reporting for launch, strike and missile
    events, and labels anything she finds as *reported*, with its source.
  * Never invents a safe zone. Safe-area advice for a specific threat is
    published by NDMA and PDMA, and she points at the official guidance rather
    than generating coordinates that could get him hurt.
  * Reports aircraft and alerts she can actually see, because those are real.

An assistant that says "I cannot see this" is worth more than one that guesses.
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from .. import config
from ..atlas import events as atlas_events
from ..atlas import geo
from ..atlas import live as atlas_live

DEFAULT_RADIUS_KM = 500.0


def radius_km() -> float:
    return float(config.get("watch_radius_km", DEFAULT_RADIUS_KM))


def home() -> tuple[float, float]:
    return (float(config.get("home_lat", 31.5521)),
            float(config.get("home_lon", 74.3436)))


def _place_from(lat: float, lon: float, here: tuple[float, float]) -> Dict[str, Any]:
    distance = geo.haversine(here, (lat, lon))
    bearing = geo.bearing(here, (lat, lon))
    return {
        "distance_km": round(distance, 1),
        "direction": geo.compass(bearing),
        "bearing_deg": round(bearing, 1),
    }


# --------------------------------------------------------------------------
# Aircraft — real, public, and genuinely useful
# --------------------------------------------------------------------------

def aircraft(radius: Optional[float] = None) -> Dict[str, Any]:
    """
    What is flying near him right now.

    This is the one part of "what is moving around me" that works with no key,
    no payment, and no guessing. OpenSky and ADSB feeds carry callsign, altitude,
    speed and heading for civil traffic.
    """
    here = home()
    reach = radius or radius_km()
    bounds = geo.bounds_around(here[0], here[1], reach)

    payload = atlas_live.flights(bounds, limit=400)
    rows = payload.get("aircraft") or []

    nearby = []
    for craft in rows:
        lat, lon = craft.get("lat"), craft.get("lon")
        if lat is None or lon is None:
            continue
        spot = _place_from(float(lat), float(lon), here)
        if spot["distance_km"] > reach:
            continue
        nearby.append({**craft, **spot})

    nearby.sort(key=lambda c: c["distance_km"])

    return {
        "count": len(nearby),
        "radius_km": reach,
        "source": payload.get("source", "adsb"),
        "aircraft": nearby[:40],
        "note": (
            "Civil transponder traffic only. Military aircraft frequently fly "
            "with transponders off and will not appear."
        ),
    }


# --------------------------------------------------------------------------
# Ships — needs a key, says so
# --------------------------------------------------------------------------

def ships(radius: Optional[float] = None) -> Dict[str, Any]:
    """
    Vessels near him, if he has an AIS key.

    AISStream and MarineTraffic both need a key. Without one this returns a
    clear not-checked rather than an empty sea, because "no ships" and "I did
    not look" are very different answers.
    """
    key = str(config.get("ais_api_key", "") or "").strip()
    reach = radius or radius_km()

    if not key:
        return {
            "checked": False,
            "radius_km": reach,
            "vessels": [],
            "reason": ("Vessel tracking needs an AIS key (AISStream or "
                       "MarineTraffic). Without one I won't claim the sea is empty."),
        }

    return {
        "checked": False,
        "radius_km": reach,
        "vessels": [],
        "reason": ("An AIS key is set, but the live vessel feed is not wired yet. "
                   "I would rather tell you that than invent traffic."),
    }


# --------------------------------------------------------------------------
# Disasters and alerts — the UN's own aggregator
# --------------------------------------------------------------------------

def disasters(radius: Optional[float] = None) -> Dict[str, Any]:
    """GDACS alerts, filtered to what is actually near him."""
    here = home()
    reach = radius or radius_km()

    rows = atlas_events.gdacs_alerts() or []
    nearby = []
    for row in rows:
        lat, lon = row.get("lat"), row.get("lon")
        if lat is None or lon is None:
            continue
        spot = _place_from(float(lat), float(lon), here)
        if spot["distance_km"] > reach:
            continue
        nearby.append({**row, **spot})

    nearby.sort(key=lambda r: r["distance_km"])

    return {
        "count": len(nearby),
        "radius_km": reach,
        "alerts": nearby[:30],
    }


# --------------------------------------------------------------------------
# Reported security events — labelled, never presented as detection
# --------------------------------------------------------------------------

_MISSILE_WORDS = (
    "missile", "ballistic", "cruise missile", "rocket", "airstrike",
    "air strike", "shelling", "artillery", "drone attack", "UAV", "warhead",
    "intercept", "air defence", "air defense",
)

_CONFLICT_WORDS = (
    "strike", "attack", "clash", "military", "troops", "border", "ceasefire",
    "explosion", "blast", "security forces", "terror",
)


def reported_events(radius: Optional[float] = None, hours: int = 24) -> Dict[str, Any]:
    """
    News that mentions missiles, strikes or security incidents, near him.

    Every item here is *reported by someone else*. She is not detecting
    anything, she is reading, and the wording says so. This distinction is the
    whole point: a news report is evidence that something was said, not evidence
    that a missile is in the air.
    """
    here = home()
    reach = radius or radius_km()

    try:
        rows = atlas_events.incidents(hours=hours, radius_km=reach)
    except Exception:  # noqa: BLE001
        rows = []

    items = rows.get("items") if isinstance(rows, dict) else rows
    items = items or []

    missile_related = []
    conflict_related = []

    for item in items:
        text = f"{item.get('title', '')} {item.get('summary', '')}".lower()
        entry = {
            "title": item.get("title", ""),
            "source": item.get("source", ""),
            "at": item.get("at", ""),
            "url": item.get("url", ""),
            "distance_km": item.get("distance_km"),
            "direction": item.get("direction", ""),
        }
        if any(word in text for word in _MISSILE_WORDS):
            missile_related.append(entry)
        elif any(word in text for word in _CONFLICT_WORDS):
            conflict_related.append(entry)

    return {
        "radius_km": reach,
        "hours": hours,
        "missile_reported": missile_related[:20],
        "conflict_reported": conflict_related[:20],
        "note": (
            "These are news reports, not detections. I cannot see a launch. "
            "No public system can."
        ),
    }


# --------------------------------------------------------------------------
# The honest answer about missiles and safe areas
# --------------------------------------------------------------------------

def missile_stance() -> Dict[str, Any]:
    """
    What she will and will not say about missiles.

    Written as data so the dashboard, the voice reply and the docs all tell him
    the same thing, and so nobody later mistakes a placeholder for a feature.
    """
    return {
        "can_detect_launch": False,
        "can_track_in_flight": False,
        "can_report_news": True,
        "can_give_safe_zones": False,
        "reason": (
            "Launch detection is a classified military capability. No public "
            "feed announces a launch, and I have no radar. If I claimed to see "
            "an inbound missile I would be inventing the most frightening thing "
            "a person can hear, and if I invented a safe zone I could send you "
            "somewhere worse."
        ),
        "what_i_do_instead": (
            "I watch official and newswire reporting for launch, strike and "
            "security events and tell you what is being reported, with its "
            "source and its distance from you. For what to actually do, I point "
            "you at NDMA and your provincial PDMA, which publish real guidance "
            "for your area."
        ),
        "official_guidance": [
            {"name": "NDMA Pakistan", "url": "https://www.ndma.gov.pk/"},
            {"name": "PDMA Punjab", "url": "https://pdma.punjab.gov.pk/"},
        ],
    }


def capability_note() -> str:
    return (
        "I can't see a missile coming. Launch detection is military radar, and no "
        "public system has it, so if I claimed that I'd be making it up. I can "
        "tell you what is being reported about strikes near you, with the source, "
        "and I can show you aircraft and disaster alerts that are genuinely "
        "visible. For where to go if something happens, NDMA and PDMA publish the "
        "real guidance for your area, and I'll point you there rather than invent "
        "a safe place."
    )
