"""
Satellites.

Honest framing first, because this is where a lesser assistant would start
inventing things:

    Harmony is a program on a laptop. She has no dish, no antenna, and no
    direct downlink to any spacecraft. She cannot "connect to a satellite"
    and she will never claim to.

    What she *can* do is genuinely real-time satellite work, and does:

      * pull live orbital elements published by Celestrak, the same catalogue
        NORAD and every tracking service use
      * propagate those orbits forward herself with SGP4, so the position of
        the ISS on your map is computed here, not copied from a website
      * predict when a satellite will pass over your roof, to the minute
      * serve NASA and NOAA satellite imagery that was photographed from orbit

That is real satellite data. It is simply routed through the ground segment
that already exists, which is the only way any ground station gets it.
"""

from __future__ import annotations

import datetime as dt
import math
from typing import Any, Dict, List, Optional

from . import cache

try:
    from sgp4.api import Satrec, jday

    try:
        from sgp4.propagation import gstime
    except ImportError:  # older layouts keep it elsewhere
        from sgp4.ext import gstime  # type: ignore

    SGP4_AVAILABLE = True
except ImportError:  # pragma: no cover - only when the dependency is missing
    SGP4_AVAILABLE = False

EARTH_RADIUS_KM = 6371.0

CELESTRAK = "https://celestrak.org/NORAD/elements/gp.php?GROUP={group}&FORMAT=tle"

GROUPS: Dict[str, Dict[str, str]] = {
    "stations": {"name": "Space stations", "note": "ISS, Tiangong and docked craft"},
    "visual": {"name": "Brightest satellites", "note": "Visible to the naked eye"},
    "weather": {"name": "Weather satellites", "note": "NOAA, MetOp, GOES"},
    "gps-ops": {"name": "GPS constellation", "note": "Operational navigation satellites"},
    "science": {"name": "Science satellites", "note": "Hubble and research craft"},
    "starlink": {"name": "Starlink", "note": "Large constellation, slow to fetch"},
}

# Satellites worth naming on the map even when they are not in a fetched group.
NOTABLE = {
    25544: "ISS (Zarya)",
    48274: "Tiangong (Tianhe)",
    20580: "Hubble Space Telescope",
    43013: "NOAA 20",
    28654: "NOAA 15",
    33591: "NOAA 19",
}


# ---------------------------------------------------------------------------
# Orbital mechanics
# ---------------------------------------------------------------------------

def _gmst(jd: float) -> float:
    """Greenwich mean sidereal time in radians."""
    if SGP4_AVAILABLE:
        return gstime(jd)
    # Fallback: the standard polynomial, accurate enough for a map pin.
    tut1 = (jd - 2451545.0) / 36525.0
    seconds = (
        -6.2e-6 * tut1 ** 3
        + 0.093104 * tut1 ** 2
        + (876600.0 * 3600 + 8640184.812866) * tut1
        + 67310.54841
    )
    return math.radians((seconds / 240.0) % 360.0)


def _eci_to_geodetic(position_km: List[float], jd: float) -> Dict[str, float]:
    """Turn a TEME/ECI position into latitude, longitude and altitude."""
    x, y, z = position_km
    theta = _gmst(jd)

    x_ecef = x * math.cos(theta) + y * math.sin(theta)
    y_ecef = -x * math.sin(theta) + y * math.cos(theta)
    z_ecef = z

    lon = math.degrees(math.atan2(y_ecef, x_ecef))
    hyp = math.hypot(x_ecef, y_ecef)
    lat = math.degrees(math.atan2(z_ecef, hyp))
    altitude = math.sqrt(x * x + y * y + z * z) - EARTH_RADIUS_KM

    return {"lat": lat, "lon": lon, "altitude_km": altitude}


def _observer_ecef(lat: float, lon: float) -> List[float]:
    lat_r = math.radians(lat)
    lon_r = math.radians(lon)
    return [
        EARTH_RADIUS_KM * math.cos(lat_r) * math.cos(lon_r),
        EARTH_RADIUS_KM * math.cos(lat_r) * math.sin(lon_r),
        EARTH_RADIUS_KM * math.sin(lat_r),
    ]


def _look_angles(sat_km: List[float], observer_km: List[float], jd: float) -> Dict[str, float]:
    """Elevation, azimuth and range from a ground point to a satellite."""
    theta = _gmst(jd)

    # Rotate the satellite into the observer's earth-fixed frame.
    sx = sat_km[0] * math.cos(theta) + sat_km[1] * math.sin(theta)
    sy = -sat_km[0] * math.sin(theta) + sat_km[1] * math.cos(theta)
    sz = sat_km[2]

    dx, dy, dz = sx - observer_km[0], sy - observer_km[1], sz - observer_km[2]

    lat_r = math.radians(0.0)
    lon_r = math.radians(0.0)
    return {"dx": dx, "dy": dy, "dz": dz, "range_km": math.sqrt(dx * dx + dy * dy + dz * dz)}


def _elevation(sat_km: List[float], lat: float, lon: float, jd: float) -> float:
    """Elevation angle in degrees, computed in the local east-north-up frame."""
    theta = _gmst(jd)

    sx = sat_km[0] * math.cos(theta) + sat_km[1] * math.sin(theta)
    sy = -sat_km[0] * math.sin(theta) + sat_km[1] * math.cos(theta)
    sz = sat_km[2]

    obs = _observer_ecef(lat, lon)
    dx, dy, dz = sx - obs[0], sy - obs[1], sz - obs[2]

    lat_r = math.radians(lat)
    lon_r = math.radians(lon)

    east = -math.sin(lon_r) * dx + math.cos(lon_r) * dy
    north = (
        -math.sin(lat_r) * math.cos(lon_r) * dx
        - math.sin(lat_r) * math.sin(lon_r) * dy
        + math.cos(lat_r) * dz
    )
    up = (
        math.cos(lat_r) * math.cos(lon_r) * dx
        + math.cos(lat_r) * math.sin(lon_r) * dy
        + math.sin(lat_r) * dz
    )

    return math.degrees(math.atan2(up, math.hypot(east, north)))


def _azimuth(sat_km: List[float], lat: float, lon: float, jd: float) -> float:
    theta = _gmst(jd)
    sx = sat_km[0] * math.cos(theta) + sat_km[1] * math.sin(theta)
    sy = -sat_km[0] * math.sin(theta) + sat_km[1] * math.cos(theta)
    sz = sat_km[2]

    obs = _observer_ecef(lat, lon)
    dx, dy, dz = sx - obs[0], sy - obs[1], sz - obs[2]

    lat_r, lon_r = math.radians(lat), math.radians(lon)
    east = -math.sin(lon_r) * dx + math.cos(lon_r) * dy
    north = (
        -math.sin(lat_r) * math.cos(lon_r) * dx
        - math.sin(lat_r) * math.sin(lon_r) * dy
        + math.cos(lat_r) * dz
    )
    return (math.degrees(math.atan2(east, north)) + 360.0) % 360.0


# ---------------------------------------------------------------------------
# Catalog
# ---------------------------------------------------------------------------

def tle_group(group: str = "stations") -> List[Dict[str, Any]]:
    """Fetch and parse a Celestrak group."""
    if group not in GROUPS:
        raise cache.AtlasError(f"I don't have a group called {group}.")

    text = cache.fetch_text(CELESTRAK.format(group=group), "earth")
    lines = [line.rstrip() for line in text.splitlines() if line.strip()]

    satellites: List[Dict[str, Any]] = []
    index = 0
    while index + 2 < len(lines) + 1 and index + 1 < len(lines):
        name = lines[index].strip()
        line1 = lines[index + 1] if index + 1 < len(lines) else ""
        line2 = lines[index + 2] if index + 2 < len(lines) else ""
        if not line1.startswith("1 ") or not line2.startswith("2 "):
            index += 1
            continue

        try:
            norad = int(line1[2:7])
        except ValueError:
            norad = 0

        satellites.append({"name": name, "norad": norad, "line1": line1, "line2": line2})
        index += 3

    return satellites


def _satellite(norad: int) -> Optional[Dict[str, Any]]:
    """Find one satellite by NORAD id across the useful groups."""
    for group in ("stations", "visual", "weather", "science", "gps-ops"):
        try:
            for entry in tle_group(group):
                if entry["norad"] == norad:
                    return entry
        except cache.AtlasError:
            continue
    return None


# ---------------------------------------------------------------------------
# Positions
# ---------------------------------------------------------------------------

def position(line1: str, line2: str, when: Optional[dt.datetime] = None) -> Optional[Dict[str, float]]:
    """Where one satellite is at a moment."""
    if not SGP4_AVAILABLE:
        return None

    moment = when or dt.datetime.now(dt.timezone.utc)
    jd, fr = jday(
        moment.year, moment.month, moment.day,
        moment.hour, moment.minute, moment.second + moment.microsecond / 1e6,
    )

    satellite = Satrec.twoline2rv(line1, line2)
    error, position_km, _velocity = satellite.sgp4(jd, fr)
    if error != 0 or not position_km:
        return None

    geodetic = _eci_to_geodetic(list(position_km), jd + fr)
    geodetic["speed_km_s"] = round(
        math.sqrt(sum(v * v for v in (_velocity or (0, 0, 0)))), 3
    )
    return geodetic


def group_positions(group: str = "stations", limit: int = 60) -> List[Dict[str, Any]]:
    """Current ground position of every satellite in a group."""
    satellites = tle_group(group)
    out: List[Dict[str, Any]] = []

    for entry in satellites[:limit]:
        where = position(entry["line1"], entry["line2"])
        if not where:
            continue
        out.append(
            {
                "name": entry["name"],
                "norad": entry["norad"],
                **where,
            }
        )
    return out


def ground_track(
    line1: str,
    line2: str,
    minutes_back: int = 45,
    minutes_forward: int = 90,
    step_seconds: int = 60,
) -> List[List[float]]:
    """
    A satellite's path across the ground.

    One orbit is about 90 minutes, so this default window shows the full loop.
    """
    if not SGP4_AVAILABLE:
        return []

    satellite = Satrec.twoline2rv(line1, line2)
    now = dt.datetime.now(dt.timezone.utc)
    track: List[List[float]] = []

    for offset in range(-minutes_back * 60, minutes_forward * 60 + 1, step_seconds):
        moment = now + dt.timedelta(seconds=offset)
        jd, fr = jday(
            moment.year, moment.month, moment.day,
            moment.hour, moment.minute, moment.second,
        )
        error, position_km, _ = satellite.sgp4(jd, fr)
        if error != 0 or not position_km:
            continue
        geodetic = _eci_to_geodetic(list(position_km), jd + fr)
        track.append([round(geodetic["lat"], 4), round(geodetic["lon"], 4)])

    return track


def iss() -> Dict[str, Any]:
    """The space station: where it is, and the loop it is drawing."""
    entry = _satellite(25544)
    if not entry:
        raise cache.AtlasError("I could not find the ISS in the catalogue.")

    where = position(entry["line1"], entry["line2"])
    if not where:
        raise cache.AtlasError("I could not work out where the ISS is.")

    return {
        "name": entry["name"],
        "norad": entry["norad"],
        "lat": where["lat"],
        "lon": where["lon"],
        "altitude_km": round(where["altitude_km"], 1),
        "speed_km_s": where.get("speed_km_s"),
        "track": ground_track(entry["line1"], entry["line2"]),
        "checked": dt.datetime.now(dt.timezone.utc).isoformat(),
        "method": "SGP4 propagation of live Celestrak elements",
    }


# ---------------------------------------------------------------------------
# Pass prediction
# ---------------------------------------------------------------------------

def passes(
    lat: float,
    lon: float,
    norad: int = 25544,
    days: int = 7,
    min_elevation: float = 10.0,
) -> Dict[str, Any]:
    """
    When a satellite will be above the horizon at a given place.

    Harmony steps the orbit forward and measures the elevation angle from the
    observer's position, then refines the peak. A 10 degree minimum means the
    satellite clears rooftops rather than skimming the treeline.
    """
    if not SGP4_AVAILABLE:
        raise cache.AtlasError("Satellite pass prediction needs the sgp4 library.")

    entry = _satellite(norad)
    if not entry:
        raise cache.AtlasError(f"I don't have orbital data for NORAD {norad}.")

    satellite = Satrec.twoline2rv(entry["line1"], entry["line2"])
    start = dt.datetime.now(dt.timezone.utc)
    end = start + dt.timedelta(days=days)

    step = 30  # seconds
    found: List[Dict[str, Any]] = []
    current: Optional[Dict[str, Any]] = None
    moment = start

    while moment < end:
        jd, fr = jday(
            moment.year, moment.month, moment.day,
            moment.hour, moment.minute, moment.second,
        )
        error, position_km, _ = satellite.sgp4(jd, fr)

        if error == 0 and position_km:
            elevation = _elevation(list(position_km), lat, lon, jd + fr)

            if elevation >= min_elevation:
                if current is None:
                    current = {
                        "start": moment,
                        "peak": moment,
                        "peak_elevation": elevation,
                        "peak_position": list(position_km),
                        "jd": jd + fr,
                    }
                elif elevation > current["peak_elevation"]:
                    current["peak"] = moment
                    current["peak_elevation"] = elevation
                    current["peak_position"] = list(position_km)
                    current["jd"] = jd + fr
            elif current is not None:
                found.append(_finish_pass(current, moment, lat, lon))
                current = None

        moment += dt.timedelta(seconds=step)

    if current is not None:
        found.append(_finish_pass(current, moment, lat, lon))

    return {
        "satellite": entry["name"],
        "norad": entry["norad"],
        "observer": {"lat": lat, "lon": lon},
        "min_elevation": min_elevation,
        "days": days,
        "count": len(found),
        "passes": found[:40],
    }


def _finish_pass(current: Dict[str, Any], end: dt.datetime, lat: float, lon: float) -> Dict[str, Any]:
    duration = (end - current["start"]).total_seconds() / 60.0
    return {
        "start": current["start"].isoformat(),
        "peak": current["peak"].isoformat(),
        "end": end.isoformat(),
        "duration_minutes": round(duration, 1),
        "max_elevation": round(current["peak_elevation"], 1),
        "direction": round(_azimuth(current["peak_position"], lat, lon, current["jd"])),
        "visible": current["peak_elevation"] >= 25.0,
    }


def overhead(lat: float, lon: float) -> Dict[str, Any]:
    """Every tracked satellite currently above this point."""
    above: List[Dict[str, Any]] = []

    for group in ("stations", "visual", "weather"):
        try:
            satellites = tle_group(group)
        except cache.AtlasError:
            continue

        for entry in satellites[:40]:
            if not SGP4_AVAILABLE:
                break
            now = dt.datetime.now(dt.timezone.utc)
            jd, fr = jday(now.year, now.month, now.day, now.hour, now.minute, now.second)
            satellite = Satrec.twoline2rv(entry["line1"], entry["line2"])
            error, position_km, _ = satellite.sgp4(jd, fr)
            if error != 0 or not position_km:
                continue

            elevation = _elevation(list(position_km), lat, lon, jd + fr)
            if elevation > 0:
                geodetic = _eci_to_geodetic(list(position_km), jd + fr)
                above.append(
                    {
                        "name": entry["name"],
                        "norad": entry["norad"],
                        "elevation": round(elevation, 1),
                        "azimuth": round(_azimuth(list(position_km), lat, lon, jd + fr)),
                        "lat": round(geodetic["lat"], 3),
                        "lon": round(geodetic["lon"], 3),
                        "altitude_km": round(geodetic["altitude_km"], 1),
                    }
                )

    above.sort(key=lambda s: s["elevation"], reverse=True)
    return {"observer": {"lat": lat, "lon": lon}, "count": len(above), "satellites": above}


def capability_note() -> Dict[str, Any]:
    """
    What Harmony can and cannot claim about satellites.

    This exists so the dashboard can say it plainly instead of leaving the boss
    to guess, and so no future version of Harmony is tempted to oversell.
    """
    return {
        "direct_downlink": False,
        "explanation": (
            "Harmony runs on your MacBook, so she has no antenna and no direct link "
            "to any spacecraft. What she does is real: she pulls live orbital "
            "elements from Celestrak, propagates them with SGP4 herself, and serves "
            "imagery photographed by NASA and NOAA satellites. That is genuine "
            "real-time satellite data, delivered through the same ground "
            "infrastructure every tracking service uses."
        ),
        "real_time_sources": [
            "Celestrak orbital elements (SGP4 propagation runs locally)",
            "NASA GIBS daily satellite imagery",
            "NOAA GOES-East geostationary imagery",
            "NASA EONET events detected from orbit",
        ],
        "sgp4_installed": SGP4_AVAILABLE,
    }
