"""
Places, addresses and routes.

Nominatim answers "where is this?" and OSRM answers "how do I get there?".
Both are free and both ask for restraint, so results are cached for a month
and requests are serialised with a small gap between them.

Nominatim's usage policy requires an identifying User-Agent and no more than
one request a second. Harmony respects both.
"""

from __future__ import annotations

import math
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from . import cache

NOMINATIM = "https://nominatim.openstreetmap.org"
OSRM = "https://router.project-osrm.org"

_last_call = 0.0
_lock = threading.Lock()
MIN_GAP = 1.1  # seconds between Nominatim requests

EARTH_RADIUS_KM = 6371.0088


def _throttle() -> None:
    """Keep Nominatim calls at or below one per second."""
    global _last_call
    with _lock:
        gap = time.time() - _last_call
        if gap < MIN_GAP:
            time.sleep(MIN_GAP - gap)
        _last_call = time.time()


def search(query: str, limit: int = 6) -> List[Dict[str, Any]]:
    """Find places by name."""
    if not query.strip():
        return []

    _throttle()
    url = (
        f"{NOMINATIM}/search?q={query.strip()}&format=jsonv2"
        f"&limit={limit}&addressdetails=1&extratags=1&accept-language=en"
    )
    data = cache.fetch_json(url, "geocode", extra=query.strip().lower())

    out: List[Dict[str, Any]] = []
    for item in data:
        try:
            out.append(
                {
                    "name": item.get("display_name", ""),
                    "short_name": item.get("name", ""),
                    "lat": float(item["lat"]),
                    "lon": float(item["lon"]),
                    "type": item.get("type", ""),
                    "category": item.get("category", ""),
                    "importance": item.get("importance", 0),
                    "bounding_box": item.get("boundingbox"),
                    "address": item.get("address", {}),
                }
            )
        except (KeyError, ValueError, TypeError):
            continue

    return out


def reverse(lat: float, lon: float) -> Dict[str, Any]:
    """What is at these coordinates."""
    _throttle()
    url = (
        f"{NOMINATIM}/reverse?lat={lat}&lon={lon}&format=jsonv2"
        f"&addressdetails=1&zoom=14&accept-language=en"
    )
    data = cache.fetch_json(url, "reverse", extra=f"{round(lat, 4)},{round(lon, 4)}")

    return {
        "name": data.get("display_name", ""),
        "lat": lat,
        "lon": lon,
        "type": data.get("type", ""),
        "category": data.get("category", ""),
        "address": data.get("address", {}),
    }


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

PROFILES = {"car": "driving", "bike": "cycling", "foot": "walking"}


def route(
    start: Tuple[float, float],
    end: Tuple[float, float],
    profile: str = "car",
    steps: bool = True,
) -> Dict[str, Any]:
    """
    A route between two points, with turn-by-turn steps.

    OSRM expects longitude first, which is the classic way to get this wrong.
    """
    mode = PROFILES.get(profile, "driving")
    coords = f"{start[1]},{start[0]};{end[1]},{end[0]}"
    url = (
        f"{OSRM}/route/v1/{mode}/{coords}"
        "?overview=full&geometries=geojson&steps=true&annotations=false"
    )
    data = cache.fetch_json(url, "route", extra=f"{coords}-{mode}")

    routes = data.get("routes") or []
    if not routes:
        return {"ok": False, "reason": data.get("message", "No route found.")}

    best = routes[0]
    legs = best.get("legs") or []

    directions: List[Dict[str, Any]] = []
    if steps and legs:
        for step in legs[0].get("steps", []):
            manoeuvre = step.get("maneuver") or {}
            directions.append(
                {
                    "instruction": _instruction(manoeuvre, step),
                    "distance_m": step.get("distance"),
                    "duration_s": step.get("duration"),
                    "type": manoeuvre.get("type", ""),
                    "modifier": manoeuvre.get("modifier", ""),
                    "location": {
                        "lat": (manoeuvre.get("location") or [0, 0])[1],
                        "lon": (manoeuvre.get("location") or [0, 0])[0],
                    },
                }
            )

    return {
        "ok": True,
        "profile": profile,
        "distance_km": round(best.get("distance", 0) / 1000.0, 2),
        "duration_minutes": round(best.get("duration", 0) / 60.0, 1),
        "geometry": (best.get("geometry") or {}).get("coordinates", []),
        "steps": directions,
        "source": "OSRM",
    }


def _instruction(manoeuvre: Dict[str, Any], step: Dict[str, Any]) -> str:
    """Turn OSRM's machine manoeuvres into something readable."""
    kind = manoeuvre.get("type", "")
    modifier = manoeuvre.get("modifier", "")
    named = step.get("name") or ""

    if kind == "depart":
        return f"Start on {named}" if named else "Start here"
    if kind == "arrive":
        return "Arrive at your destination"

    road = named or "the road"

    simple = {
        "turn": f"Turn {modifier} onto {road}",
        "continue": f"Continue on {road}",
        "merge": f"Merge {modifier} onto {road}",
        "fork": f"Keep {modifier} onto {road}",
        "roundabout": f"Take the roundabout onto {road}",
        "rotary": f"Take the roundabout onto {road}",
        "exit roundabout": f"Leave the roundabout onto {road}",
        "end of road": f"At the end of the road, turn {modifier} onto {road}",
        "new name": f"Continue onto {road}",
        "on ramp": f"Take the ramp onto {road}",
        "off ramp": f"Take the exit onto {road}",
    }

    if kind in simple:
        return simple[kind].replace("  ", " ").strip()

    if kind:
        return f"{kind.replace('_', ' ').title()} {modifier} onto {road}".replace("  ", " ").strip()

    return f"Continue on {road}"


# ---------------------------------------------------------------------------
# Distance helpers
# ---------------------------------------------------------------------------

def haversine(a: Tuple[float, float], b: Tuple[float, float]) -> float:
    """Great-circle distance in kilometres between two lat/lon points."""
    lat1, lon1 = math.radians(a[0]), math.radians(a[1])
    lat2, lon2 = math.radians(b[0]), math.radians(b[1])

    dlat = lat2 - lat1
    dlon = lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(h))


def bearing(a: Tuple[float, float], b: Tuple[float, float]) -> float:
    """Initial compass bearing from a to b, in degrees."""
    lat1, lon1 = math.radians(a[0]), math.radians(a[1])
    lat2, lon2 = math.radians(b[0]), math.radians(b[1])
    dlon = lon2 - lon1

    x = math.sin(dlon) * math.cos(lat2)
    y = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlon)
    return (math.degrees(math.atan2(x, y)) + 360.0) % 360.0


def compass(degrees: float) -> str:
    """Turn a bearing into a direction name."""
    points = ["north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"]
    return points[int((degrees % 360) / 45.0 + 0.5) % 8]


def bounds_around(lat: float, lon: float, radius_km: float) -> Dict[str, float]:
    """A bounding box of a given radius, corrected for latitude."""
    lat_delta = radius_km / 111.0
    lon_delta = radius_km / (111.0 * max(0.15, math.cos(math.radians(lat))))
    return {
        "south": max(-90.0, lat - lat_delta),
        "north": min(90.0, lat + lat_delta),
        "west": lon - lon_delta,
        "east": lon + lon_delta,
    }
