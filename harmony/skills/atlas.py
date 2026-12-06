"""
Atlas skill — the map, answered out loud.

Harmony is voice-first, so the map has to be usable without looking at it.
This skill turns "where is the space station" or "what's the weather" into a
spoken answer, using the same Atlas providers the dashboard draws from.

Location handling is deliberately honest: a MacBook has no GPS. Harmony uses
the last position one of the boss's own devices reported to Atlas, and falls
back to his configured home coordinates. If neither exists she says so rather
than guessing a city.
"""

from __future__ import annotations

import datetime as dt
from typing import Any, Dict, Optional, Tuple

from .. import config
from ..atlas import cache as atlas_cache
from ..atlas import events, geo, satellite, tracking, weather
from .base import Risk, Skill, SkillResult, SkillSpec

ALLOWED_ACTIONS = {
    "iss", "passes", "weather", "air", "incidents", "overhead", "track", "where",
    "sun", "route",
}


class AtlasSkill(Skill):
    spec = SkillSpec(
        name="atlas",
        description="Live map answers: space station, weather, satellites, incidents, people.",
        risk=Risk.LOW,
        examples=[
            "where is the space station",
            "what's the weather",
            "when does the ISS pass over me",
            "what's happening in the world",
        ],
    )

    # ------------------------------------------------------------------
    # Location
    # ------------------------------------------------------------------

    def _home(self) -> Optional[Tuple[float, float, str]]:
        """
        Where "here" is.

        First choice: the newest position any of the boss's own devices sent to
        Atlas. Second: the home coordinates in settings. If neither is set,
        Harmony says she does not know instead of assuming a city.
        """
        freshest: Optional[Dict[str, Any]] = None

        for device in tracking.devices():
            if device.get("lat") is None:
                continue
            if freshest is None or (device.get("updated") or 0) > (freshest.get("updated") or 0):
                freshest = device

        if freshest:
            return freshest["lat"], freshest["lon"], "your location"

        lat = config.get("home_lat")
        lon = config.get("home_lon")
        if lat is not None and lon is not None:
            return float(lat), float(lon), config.get("home_name") or "home"

        return None

    def _require_home(self) -> Tuple[Optional[Tuple[float, float, str]], Optional[SkillResult]]:
        home = self._home()
        if home:
            return home, None
        return None, SkillResult(
            ok=False,
            message=(
                "I don't know where you are yet. Open Atlas once and press the "
                "location button, or set home coordinates in settings."
            ),
        )

    # ------------------------------------------------------------------
    # Run
    # ------------------------------------------------------------------

    def run(self, **kwargs: Any) -> SkillResult:
        action = str(kwargs.get("action", "")).strip().lower()
        if action not in ALLOWED_ACTIONS:
            return SkillResult(ok=False, message=f"I don't have a map action called {action}.")

        try:
            handler = getattr(self, f"_do_{action}")
        except AttributeError:
            return SkillResult(ok=False, message=f"{action} is not available yet.")

        try:
            return handler(kwargs)
        except atlas_cache.AtlasError as exc:
            return SkillResult(ok=False, message=str(exc))

    # ------------------------------------------------------------------
    # Handlers
    # ------------------------------------------------------------------

    def _do_iss(self, kwargs: Dict[str, Any]) -> SkillResult:
        station = satellite.iss()

        lat, lon = station["lat"], station["lon"]
        where = cache_optional(lambda: geo.reverse(lat, lon))
        over = where.get("name", "").split(",")[0] if where else ""

        heading = f"over {over}" if over else f"at {lat:.1f}, {lon:.1f}"
        speed = f"{round(station['speed_km_s'] * 3600):,}"
        spoken = (
            f"The space station is {heading}, {round(station['altitude_km'])} kilometres up, "
            f"moving at {speed} kilometres an hour."
        )

        return SkillResult(
            ok=True,
            message=spoken,
            spoken=spoken,
            data={
                "lat": lat, "lon": lon,
                "altitude_km": station["altitude_km"],
                "speed_km_s": station["speed_km_s"],
                "track": station["track"][:60],
            },
        )

    def _do_passes(self, kwargs: Dict[str, Any]) -> SkillResult:
        home, failure = self._require_home()
        if failure:
            return failure

        lat, lon, label = home
        found = satellite.passes(lat, lon, days=5, min_elevation=10)

        if not found["passes"]:
            return SkillResult(
                ok=True,
                message=f"No good passes over {label} in the next five days.",
            )

        best = found["passes"][0]
        start = dt.datetime.fromisoformat(best["start"])
        when = start.strftime("%A at %H:%M")
        spoken = (
            f"The station passes over {label} {when}, peaking at "
            f"{round(best['max_elevation'])} degrees above the horizon for "
            f"{round(best['duration_minutes'])} minutes."
        )

        return SkillResult(
            ok=True,
            message=spoken,
            spoken=spoken,
            data={"passes": found["passes"][:6], "location": label},
        )

    def _do_weather(self, kwargs: Dict[str, Any]) -> SkillResult:
        place = str(kwargs.get("place", "")).strip()

        if place:
            found = geo.search(place, limit=1)
            if not found:
                return SkillResult(ok=False, message=f"I could not find {place}.")
            lat, lon, label = found[0]["lat"], found[0]["lon"], found[0]["short_name"] or place
        else:
            home, failure = self._require_home()
            if failure:
                return failure
            lat, lon, label = home

        report = weather.point(lat, lon)
        current = report["current"]
        units = current.get("units", {})
        degree = units.get("temperature", "°C")

        spoken = (
            f"It is {round(current['temperature'])} degrees in {label}, "
            f"{current['summary'].lower()}, feels like {round(current['feels_like'])}. "
            f"Wind {round(current['wind_speed'] or 0)} kilometres an hour."
        )

        if report["daily"]:
            today = report["daily"][0]
            spoken += (
                f" Today tops out at {round(today['high'])} and drops to {round(today['low'])}."
            )
            if today.get("rain_chance"):
                spoken += f" {today['rain_chance']} percent chance of rain."

        return SkillResult(
            ok=True,
            message=spoken,
            spoken=spoken,
            data={
                "location": label,
                "lat": lat, "lon": lon,
                "current": current,
                "daily": report["daily"][:5],
            },
        )

    def _do_air(self, kwargs: Dict[str, Any]) -> SkillResult:
        home, failure = self._require_home()
        if failure:
            return failure

        lat, lon, label = home
        report = weather.air_quality(lat, lon)
        current = report["current"]

        spoken = (
            f"Air quality in {label} is {report['band']}. "
            f"PM2.5 is {round(current.get('pm2_5') or 0)} micrograms per cubic metre."
        )

        return SkillResult(ok=True, message=spoken, spoken=spoken, data=report)

    def _do_incidents(self, kwargs: Dict[str, Any]) -> SkillResult:
        home, failure = self._require_home()
        if failure:
            return failure

        lat, lon, label = home
        bundle = events.incidents(include=["earthquakes", "gdacs"], hours=48)

        nearby = []
        for event in bundle["events"]:
            distance = geo.haversine((lat, lon), (event["lat"], event["lon"]))
            if distance <= 2500:
                nearby.append({**event, "distance_km": round(distance)})

        nearby.sort(key=lambda e: e["distance_km"])

        if not nearby:
            spoken = (
                f"Nothing significant within 2,500 kilometres of {label} in the last "
                f"two days. Worldwide there are {bundle['count']} events on the map."
            )
        else:
            closest = nearby[0]
            spoken = (
                f"The closest event to {label} is {closest['title']}, "
                f"{closest['distance_km']} kilometres away. "
                f"There are {len(nearby)} events within 2,500 kilometres."
            )

        return SkillResult(
            ok=True,
            message=spoken,
            spoken=spoken,
            data={"nearby": nearby[:8], "total": bundle["count"]},
        )

    def _do_overhead(self, kwargs: Dict[str, Any]) -> SkillResult:
        home, failure = self._require_home()
        if failure:
            return failure

        lat, lon, label = home
        report = satellite.overhead(lat, lon)

        if not report["satellites"]:
            spoken = f"Nothing tracked is above {label} right now."
        else:
            top = report["satellites"][0]
            spoken = (
                f"{report['count']} satellites are above {label}. "
                f"The highest is {top['name']} at {round(top['elevation'])} degrees."
            )

        return SkillResult(ok=True, message=spoken, spoken=spoken, data=report)

    def _do_track(self, kwargs: Dict[str, Any]) -> SkillResult:
        everyone = tracking.everyone()

        if not everyone:
            return SkillResult(
                ok=True,
                message="Nobody is on the map yet. Open Atlas to add yourself or send someone a link.",
            )

        parts = []
        for person in everyone:
            if person["lat"] is None:
                parts.append(f"{person['name']} has not shared a position")
            else:
                parts.append(f"{person['name']} is {person['status']}")

        spoken = "On the map: " + "; ".join(parts) + "."
        return SkillResult(ok=True, message=spoken, spoken=spoken, data={"everyone": everyone})

    def _do_where(self, kwargs: Dict[str, Any]) -> SkillResult:
        home, failure = self._require_home()
        if failure:
            return failure

        lat, lon, label = home
        place = cache_optional(lambda: geo.reverse(lat, lon))
        name = place.get("name", "somewhere") if place else "somewhere"

        spoken = f"Your last position is {name}."
        return SkillResult(
            ok=True, message=spoken, spoken=spoken,
            data={"lat": lat, "lon": lon, "place": place, "source": label},
        )

    def _do_sun(self, kwargs: Dict[str, Any]) -> SkillResult:
        home, failure = self._require_home()
        if failure:
            return failure

        lat, lon, label = home
        report = weather.sun(lat, lon)

        if not report.get("sunrise"):
            return SkillResult(ok=False, message="I could not read the sun times.")

        sunrise = dt.datetime.fromisoformat(report["sunrise"]).strftime("%H:%M")
        sunset = dt.datetime.fromisoformat(report["sunset"]).strftime("%H:%M")
        length = round((report.get("day_length_seconds") or 0) / 3600, 1)

        spoken = (
            f"In {label} the sun rises at {sunrise} and sets at {sunset}, "
            f"{length} hours of daylight."
        )
        return SkillResult(ok=True, message=spoken, spoken=spoken, data=report)

    def _do_route(self, kwargs: Dict[str, Any]) -> SkillResult:
        destination = str(kwargs.get("destination", "")).strip()
        if not destination:
            return SkillResult(ok=False, message="Where do you want to go?")

        home, failure = self._require_home()
        if failure:
            return failure

        found = geo.search(destination, limit=1)
        if not found:
            return SkillResult(ok=False, message=f"I could not find {destination}.")

        lat, lon, _label = home
        target = found[0]
        journey = geo.route((lat, lon), (target["lat"], target["lon"]))

        if not journey.get("ok"):
            return SkillResult(ok=False, message=journey.get("reason", "No route found."))

        spoken = (
            f"{target['short_name'] or destination} is {journey['distance_km']} kilometres away, "
            f"about {_duration(journey['duration_minutes'])} by car."
        )
        return SkillResult(ok=True, message=spoken, spoken=spoken, data=journey)


def _duration(minutes: float) -> str:
    """Say a drive time the way a person would."""
    total = int(round(minutes))
    if total < 60:
        return f"{total} minutes"
    hours, remainder = divmod(total, 60)
    if remainder == 0:
        return f"{hours} hour" + ("s" if hours > 1 else "")
    return f"{hours} hour" + ("s" if hours > 1 else "") + f" {remainder} minutes"


def cache_optional(fn) -> Optional[Dict[str, Any]]:
    """Best-effort lookup that never raises into the skill."""
    try:
        return fn()
    except atlas_cache.AtlasError:
        return None
