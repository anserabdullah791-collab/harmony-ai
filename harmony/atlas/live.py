"""
Things that are moving right now.

Aircraft positions come from community ADS-B receivers — people with an
antenna feeding a public network. That is the same data every flight tracker
uses; there is nothing proprietary about it and no key required.

Ships are deliberately absent. Real AIS needs a paid feed or a coastal
receiver, and Harmony will not draw a boat she cannot actually see.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

from . import cache, geo

ADSB_LOL = "https://api.adsb.lol/v2"
OPENSKY = "https://opensky-network.org/api/states/all"

# Common ADS-B emitter categories, in plain language.
CATEGORIES = {
    "A1": "Light aircraft", "A2": "Small aircraft", "A3": "Large aircraft",
    "A4": "High-vortex large aircraft", "A5": "Heavy aircraft",
    "A6": "High-performance aircraft", "A7": "Rotorcraft",
    "B1": "Glider", "B2": "Lighter than air", "B4": "Ultralight",
    "C1": "Emergency vehicle", "C2": "Service vehicle",
}


def _radius_nm(bounds: Dict[str, float]) -> int:
    """Convert a bounding box into a search radius, capped for politeness."""
    centre_lat = (bounds["north"] + bounds["south"]) / 2
    centre_lon = (bounds["east"] + bounds["west"]) / 2
    corner = geo.haversine((centre_lat, centre_lon), (bounds["north"], bounds["east"]))
    return int(max(10, min(250, corner / 1.852)))


def _normalise_adsb(aircraft: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    lat = aircraft.get("lat")
    lon = aircraft.get("lon")
    if lat is None or lon is None:
        return None

    callsign = (aircraft.get("flight") or "").strip()
    altitude = aircraft.get("alt_baro")
    if isinstance(altitude, str):  # "ground"
        altitude = 0

    return {
        "id": aircraft.get("hex", ""),
        "callsign": callsign or aircraft.get("hex", "unknown"),
        "lat": float(lat),
        "lon": float(lon),
        "altitude_ft": altitude,
        "speed_knots": aircraft.get("gs"),
        "heading": aircraft.get("track"),
        "vertical_rate": aircraft.get("baro_rate") or aircraft.get("geom_rate"),
        "squawk": aircraft.get("squawk"),
        "category": CATEGORIES.get(aircraft.get("category", ""), aircraft.get("category", "")),
        "registration": aircraft.get("r", ""),
        "type": aircraft.get("t", ""),
        "on_ground": altitude == 0,
    }


def _normalise_opensky(state: List[Any]) -> Optional[Dict[str, Any]]:
    if not state or len(state) < 11:
        return None
    lat, lon = state[6], state[5]
    if lat is None or lon is None:
        return None

    return {
        "id": state[0],
        "callsign": (state[1] or "").strip() or state[0],
        "lat": float(lat),
        "lon": float(lon),
        "altitude_ft": round(state[7] * 3.28084) if state[7] is not None else None,
        "speed_knots": round(state[9] * 1.94384) if state[9] is not None else None,
        "heading": state[10],
        "vertical_rate": state[11],
        "squawk": state[14] if len(state) > 14 else None,
        "category": "",
        "registration": "",
        "type": "",
        "on_ground": bool(state[8]),
    }


def flights(bounds: Dict[str, float], limit: int = 400) -> Dict[str, Any]:
    """
    Live aircraft over a bounding box.

    adsb.lol first because it is generous and keyless. OpenSky second, because
    it is the better known name and may work where the other does not. If both
    refuse, Harmony says so instead of showing an empty sky she cannot explain.
    """
    centre_lat = (bounds["north"] + bounds["south"]) / 2
    centre_lon = (bounds["east"] + bounds["west"]) / 2
    radius = _radius_nm(bounds)

    errors: List[str] = []

    try:
        url = f"{ADSB_LOL}/point/{centre_lat:.3f}/{centre_lon:.3f}/{radius}"
        data = cache.fetch_json(url, "flights", extra=f"{centre_lat:.1f},{centre_lon:.1f},{radius}")
        aircraft = [a for a in (_normalise_adsb(x) for x in data.get("ac", [])) if a]
        return {
            "ok": True,
            "aircraft": aircraft[:limit],
            "count": min(len(aircraft), limit),
            "total_seen": len(aircraft),
            "source": "adsb.lol",
            "radius_nm": radius,
        }
    except cache.AtlasError as exc:
        errors.append(f"adsb.lol: {exc}")

    try:
        url = (
            f"{OPENSKY}?lamin={bounds['south']:.3f}&lomin={bounds['west']:.3f}"
            f"&lamax={bounds['north']:.3f}&lomax={bounds['east']:.3f}"
        )
        data = cache.fetch_json(url, "flights")
        states = data.get("states") or []
        aircraft = [a for a in (_normalise_opensky(s) for s in states) if a]
        return {
            "ok": True,
            "aircraft": aircraft[:limit],
            "count": min(len(aircraft), limit),
            "total_seen": len(aircraft),
            "source": "OpenSky Network",
            "radius_nm": radius,
        }
    except cache.AtlasError as exc:
        errors.append(f"OpenSky: {exc}")

    return {
        "ok": False,
        "aircraft": [],
        "count": 0,
        "source": "none",
        "reason": "No aircraft feed answered. " + " ".join(errors),
    }


def aircraft(hex_id: str) -> Dict[str, Any]:
    """Look up one aircraft by its transponder address."""
    if not hex_id or not all(c in "0123456789abcdefABCDEF" for c in hex_id):
        raise cache.AtlasError("That is not a valid transponder address.")

    data = cache.fetch_json(f"{ADSB_LOL}/hex/{hex_id.lower()}", "flights", extra=hex_id.lower())
    found = [a for a in (_normalise_adsb(x) for x in data.get("ac", [])) if a]
    if not found:
        raise cache.AtlasError("That aircraft is not broadcasting right now.")

    return {"ok": True, "aircraft": found[0]}


def capability_note() -> Dict[str, Any]:
    return {
        "aircraft": {
            "available": True,
            "source": "Community ADS-B receivers via adsb.lol and OpenSky",
            "refresh_seconds": 20,
            "coverage": "Worldwide where volunteers run receivers; densest over Europe and North America.",
        },
        "ships": {
            "available": False,
            "reason": "Real AIS tracking needs a paid feed or a coastal receiver. Harmony will not invent vessels.",
        },
        "trains": {
            "available": False,
            "reason": "No free global live feed exists. Some national operators publish APIs; none cover Pakistan.",
        },
    }
