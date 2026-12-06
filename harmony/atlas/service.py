"""
Atlas — the facade.

One module the rest of Harmony talks to. It answers two questions: what can
the map draw, and what is happening right now.

The `catalog` is the important one. It lets the dashboard build itself from
data instead of hard-coded lists, and it carries Harmony's honest notes about
what each source really is.
"""

from __future__ import annotations

import datetime as dt
from typing import Any, Dict, List, Optional

from . import cache, events, geo, live, satellite, tiles, tracking, weather

VERSION = "1.3"


def catalog() -> Dict[str, Any]:
    """Everything the map knows how to draw, and where it comes from."""
    return {
        "version": VERSION,
        "tile_layers": tiles.catalog(),
        "event_sources": [
            {
                "id": "earthquakes",
                "name": "Earthquakes",
                "source": "USGS",
                "refresh": "every 2 minutes",
                "detail": "Worldwide seismic events, magnitude 2.5 and above.",
            },
            {
                "id": "eonet",
                "name": "Natural events",
                "source": "NASA EONET",
                "refresh": "every 5 minutes",
                "detail": "Fires, storms, volcanoes, icebergs and dust seen from orbit.",
            },
            {
                "id": "gdacs",
                "name": "Disaster alerts",
                "source": "GDACS",
                "refresh": "every 15 minutes",
                "detail": "Official green, orange and red alerts from the UN and EU.",
            },
            {
                "id": "news",
                "name": "News incidents",
                "source": "BBC, Al Jazeera, Geo, Google News",
                "refresh": "every 5 minutes",
                "detail": "Headlines placed on the map only when the place is named in them.",
            },
            {
                "id": "gdelt",
                "name": "Global news index",
                "source": "GDELT",
                "refresh": "every 5 minutes",
                "detail": "Geocoded world news. Rate limited, so it may not always answer.",
            },
        ],
        "live_layers": [
            {
                "id": "flights",
                "name": "Live aircraft",
                "source": "adsb.lol / OpenSky",
                "refresh": "every 20 seconds",
                "detail": "Community ADS-B receivers. Callsign, altitude, speed, heading.",
            },
            {
                "id": "iss",
                "name": "Space station",
                "source": "Celestrak elements, propagated locally",
                "refresh": "every 5 seconds",
                "detail": "The ISS position and its full orbit, computed on this machine.",
            },
            {
                "id": "satellites",
                "name": "Satellite constellation",
                "source": "Celestrak",
                "refresh": "every 10 minutes",
                "detail": "Stations, weather satellites, GPS and the brightest objects.",
            },
        ],
        "weather_layers": [
            {
                "id": "radar-global",
                "name": "Rain radar",
                "source": "RainViewer",
                "refresh": "every 2 minutes",
                "detail": "Global precipitation with a short forecast.",
            },
            {
                "id": "radar-nexrad",
                "name": "US weather radar",
                "source": "NOAA via Iowa Mesonet",
                "refresh": "every 2 minutes",
                "detail": "Raw base reflectivity for the United States.",
            },
            {
                "id": "wind",
                "name": "Wind field",
                "source": "Open-Meteo",
                "refresh": "every 10 minutes",
                "detail": "Animated particles showing wind speed and direction.",
            },
            {
                "id": "weather-points",
                "name": "Weather at a point",
                "source": "Open-Meteo",
                "refresh": "every 10 minutes",
                "detail": "Temperature, rain, wind, air quality and sun times on click.",
            },
        ],
        "tools": [
            {"id": "search", "name": "Search places", "detail": "Any address, city or landmark."},
            {"id": "route", "name": "Directions", "detail": "Car, bike or on foot, with turn-by-turn steps."},
            {"id": "measure", "name": "Measure", "detail": "Distance and bearing between two points."},
            {"id": "tracking", "name": "People", "detail": "Your devices, and anyone who accepts a share link."},
        ],
        "capabilities": {
            "satellites": satellite.capability_note(),
            "live": live.capability_note(),
            "tracking": tracking.privacy_note(),
        },
        "generated": dt.datetime.now(dt.timezone.utc).timestamp(),
    }


def overview(lat: float, lon: float) -> Dict[str, Any]:
    """
    The answer to "what is happening around me right now".

    Used by the dashboard's first paint and by Harmony when asked in voice.
    """
    return {
        "weather": cache.optional(lambda: weather.point(lat, lon), default=None),
        "air": cache.optional(lambda: weather.air_quality(lat, lon), default=None),
        "sun": cache.optional(lambda: weather.sun(lat, lon), default=None),
        "earthquakes": cache.optional(lambda: events.earthquakes("m4.5"), default=[]),
        "nearby": _nearby(lat, lon),
        "iss": cache.optional(satellite.iss, default=None),
        "place": cache.optional(lambda: geo.reverse(lat, lon), default=None),
    }


def _nearby(lat: float, lon: float, radius_km: float = 1500.0, limit: int = 8) -> List[Dict[str, Any]]:
    """The closest live incidents to a point."""
    found: List[Dict[str, Any]] = []
    found.extend(cache.optional(lambda: events.earthquakes("m4.5"), default=[]))
    found.extend(cache.optional(lambda: events.eonet_events(), default=[]))

    for item in found:
        item["distance_km"] = round(
            geo.haversine((lat, lon), (item["lat"], item["lon"])), 1
        )

    near = [i for i in found if i["distance_km"] <= radius_km]
    near.sort(key=lambda i: i["distance_km"])
    return near[:limit]


def stats() -> Dict[str, Any]:
    return {
        "version": VERSION,
        "cache": cache.cache_stats(),
        "tracked_people": len(tracking.everyone()),
        "sgp4": satellite.SGP4_AVAILABLE,
    }
