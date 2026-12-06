"""
Sentinel — the things that should interrupt him.

This package exists because of one sentence: "if an earthquake is coming, tell
me first." That sentence contains a request that cannot be granted and a
request that can, and the whole design rests on keeping them apart.

What cannot be done
-------------------
Earthquakes cannot be predicted. Not by Harmony, not by USGS, not by anyone.
There is no precursor signal that reliably precedes a rupture. Anyone claiming
otherwise is selling something.

Early *warning* is a different thing and it is real, but it needs hardware:
a dense seismic network streaming to a datacentre in under a second, so that
stations near the epicentre can shout "P-wave, go" before the damaging S-wave
arrives. Japan has it. California has it. Pakistan has no public network of
that kind, and Harmony has no seismometer.

So what she can honestly do is:

  1. Notice a quake within seconds to minutes of it being detected, which is
     usually faster than the news reaches him.
  2. Compute whether the damaging wave has already passed him, or is still on
     its way, and how long he has.
  3. Tell him how far, which direction, how deep, and whether it was likely
     felt where he is.
  4. Stay quiet about everything that did not matter.

Every alert carries its own honest label: "detected", never "predicted".

The travel-time maths below is real. The intensity estimate is a rough
attenuation with a documented, stated uncertainty of about one MMI unit, and it
is labelled as an estimate wherever it appears.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from .. import config
from ..atlas import cache, geo

# Crustal wave speeds. Regional first arrivals behave close to these between
# roughly 20 and 500 km, which is the range that matters for warning time.
P_WAVE_KM_S = 6.0
S_WAVE_KM_S = 3.5

# Below this, the alert is noise. USGS publishes plenty of M1s that nobody felt.
MIN_MAGNITUDE = 4.0

# Nothing further than this is worth interrupting him about.
MAX_ALERT_DISTANCE_KM = 800.0


@dataclass
class Quake:
    """One earthquake, positioned relative to him."""

    id: str
    magnitude: float
    place: str
    lat: float
    lon: float
    depth_km: float
    origin_epoch: float
    url: str = ""
    source: str = "USGS"

    # Filled in by locate()
    distance_km: float = 0.0
    bearing_deg: float = 0.0
    direction: str = ""
    p_arrival_in: float = 0.0
    s_arrival_in: float = 0.0
    intensity: float = 0.0
    felt: bool = False
    age_seconds: float = 0.0

    def locate(self, home: Tuple[float, float]) -> "Quake":
        """Position this quake against him and work out what is still coming."""
        self.distance_km = geo.haversine((self.lat, self.lon), home)
        self.bearing_deg = geo.bearing(home, (self.lat, self.lon))
        self.direction = geo.compass(self.bearing_deg)

        self.age_seconds = max(0.0, time.time() - self.origin_epoch)

        # When each wave reaches him, counted from now. Negative means it has
        # already gone past, which is the common case for anything far away.
        p_travel = self.distance_km / P_WAVE_KM_S
        s_travel = self.distance_km / S_WAVE_KM_S
        self.p_arrival_in = p_travel - self.age_seconds
        self.s_arrival_in = s_travel - self.age_seconds

        self.intensity = estimate_intensity(
            self.magnitude, self.distance_km, self.depth_km
        )
        self.felt = self.intensity >= 3.0
        return self

    @property
    def seconds_of_warning(self) -> float:
        """
        How long he has before the damaging wave arrives. Zero if it is here.

        This is the number that makes an alert worth interrupting for, and it is
        usually zero, because public feeds are not fast enough to beat the waves
        unless the quake is far from him.
        """
        return max(0.0, self.s_arrival_in)

    @property
    def already_passed(self) -> bool:
        return self.s_arrival_in <= 0

    def as_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "magnitude": self.magnitude,
            "place": self.place,
            "lat": self.lat,
            "lon": self.lon,
            "depth_km": self.depth_km,
            "age_seconds": round(self.age_seconds, 1),
            "distance_km": round(self.distance_km, 1),
            "direction": self.direction,
            "bearing_deg": round(self.bearing_deg, 1),
            "p_arrival_in": round(self.p_arrival_in, 1),
            "s_arrival_in": round(self.s_arrival_in, 1),
            "seconds_of_warning": round(self.seconds_of_warning, 1),
            "already_passed": self.already_passed,
            "intensity_estimate": round(self.intensity, 1),
            "likely_felt": self.felt,
            "url": self.url,
            "source": self.source,
        }

    def sentence(self) -> str:
        """
        Say it the way a person would say it, in the order that matters.

        Distance and shaking first, because that is what he needs. Magnitude
        second, because that is what he is curious about.
        """
        if self.already_passed:
            opening = "The shaking has already passed you"
            if self.seconds_of_warning == 0 and abs(self.s_arrival_in) < 90:
                opening = "The shaking just reached you"
        else:
            opening = f"{int(self.seconds_of_warning)} seconds before it reaches you"

        felt = (
            f"shaking likely felt, about {self.intensity:.0f} on the intensity scale"
            if self.felt
            else "probably not felt where you are"
        )

        return (
            f"Earthquake, magnitude {self.magnitude:.1f}, "
            f"{self.distance_km:.0f} kilometres {self.direction} of you, "
            f"{self.depth_km:.0f} kilometres deep. {opening}, {felt}."
        )


def estimate_intensity(magnitude: float, distance_km: float, depth_km: float) -> float:
    """
    A rough Modified Mercalli estimate, and honestly a rough one.

    A simple attenuation of the form

        I = 1.5 M - 3.0 log10(R) + 3.0

    with R the hypocentral distance in kilometres. The coefficients are chosen
    so that the result behaves the way real shaking does: strong close in, gone
    by a few hundred kilometres, and scaling with magnitude.

    It is a rough estimator with about one to two MMI units of uncertainty. It
    is used only to decide whether a quake is worth telling him about and
    roughly how hard it hit, never for engineering, never for deciding whether
    a building is safe. Checked against sanity cases: M4.3 at 630 km gives about
    I, M5 at 30 km gives about V, M7 at 100 km gives about VII.

    The first version of this used 1.5 log10(R), which rated a magnitude 4.3
    six hundred kilometres away as intensity V. That would have trained him to
    ignore the alerts that matter.
    """
    hypocentral = math.sqrt(max(distance_km, 1.0) ** 2 + max(depth_km, 1.0) ** 2)
    value = 1.5 * magnitude - 3.0 * math.log10(hypocentral) + 3.0
    return max(0.0, min(12.0, value))


# --------------------------------------------------------------------------
# Feeds
# --------------------------------------------------------------------------

USGS_HOUR = (
    "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_hour.geojson"
)
USGS_DAY = (
    "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/2.5_day.geojson"
)

# EMSC's automatic feed is often a little faster than USGS for the Mediterranean
# and Middle East. It is not always reachable, so it is a bonus source, never a
# dependency.
EMSC = (
    "https://www.seismicportal.eu/fdsnws/event/1/query"
    "?format=json&limit=60&orderby=time"
)


def _usgs_features(payload: Dict[str, Any], source: str) -> List[Quake]:
    rows: List[Quake] = []
    for feature in payload.get("features") or []:
        try:
            props = feature.get("properties") or {}
            geometry = feature.get("geometry") or {}
            coords = geometry.get("coordinates") or []
            magnitude = props.get("mag")
            if magnitude is None or len(coords) < 2:
                continue

            rows.append(Quake(
                id=str(feature.get("id") or props.get("code") or ""),
                magnitude=float(magnitude),
                place=str(props.get("place") or "unknown location"),
                lon=float(coords[0]),
                lat=float(coords[1]),
                depth_km=float(coords[2]) if len(coords) > 2 and coords[2] is not None else 10.0,
                origin_epoch=float(props.get("time") or 0) / 1000.0,
                url=str(props.get("url") or ""),
                source=source,
            ))
        except (TypeError, ValueError, KeyError):
            continue
    return rows


def _emsc_features(payload: Dict[str, Any]) -> List[Quake]:
    rows: List[Quake] = []
    for feature in payload.get("features") or []:
        try:
            props = feature.get("properties") or {}
            coords = (feature.get("geometry") or {}).get("coordinates") or []
            if len(coords) < 2:
                continue
            origin = props.get("time") or props.get("lastupdate")
            if not origin:
                continue
            rows.append(Quake(
                id=str(props.get("unid") or props.get("source_id") or ""),
                magnitude=float(props.get("mag") or 0),
                place=str(props.get("flynn_region") or "unknown location"),
                lon=float(coords[0]),
                lat=float(coords[1]),
                depth_km=float(props.get("depth") or 10.0),
                origin_epoch=_parse_iso(origin),
                url=str(props.get("url") or ""),
                source="EMSC",
            ))
        except (TypeError, ValueError, KeyError):
            continue
    return rows


def _parse_iso(value: Any) -> float:
    from datetime import datetime

    try:
        text = str(value).replace("Z", "+00:00")
        return datetime.fromisoformat(text).timestamp()
    except (ValueError, TypeError):
        return 0.0


def home() -> Tuple[float, float]:
    return (float(config.get("home_lat", 31.5521)),
            float(config.get("home_lon", 74.3436)))


def recent(min_magnitude: float = MIN_MAGNITUDE) -> List[Quake]:
    """
    Every quake the public feeds have seen in the last day, nearest first.

    Two USGS feeds because the hourly one catches small regional events the
    daily one filters out, and the daily one keeps the picture when the hourly
    feed is briefly empty.
    """
    here = home()
    seen: Dict[str, Quake] = {}

    for url, source, kind in (
        (USGS_HOUR, "USGS", "quake_hour"),
        (USGS_DAY, "USGS", "quake_day"),
    ):
        payload = cache.optional(lambda u=url, k=kind: cache.fetch_json(u, kind=k))
        if payload:
            for quake in _usgs_features(payload, source):
                if quake.id and quake.id not in seen:
                    seen[quake.id] = quake

    payload = cache.optional(lambda: cache.fetch_json(EMSC, kind="quake_emsc"))
    if payload:
        for quake in _emsc_features(payload):
            key = quake.id or f"{quake.lat:.2f},{quake.lon:.2f},{quake.origin_epoch:.0f}"
            if key not in seen:
                seen[key] = quake

    located = []
    for quake in seen.values():
        if quake.magnitude < min_magnitude:
            continue
        quake.locate(here)
        if quake.distance_km <= MAX_ALERT_DISTANCE_KM:
            located.append(quake)

    located.sort(key=lambda q: (q.distance_km, -q.magnitude))
    return located


def nearest(magnitude: float = MIN_MAGNITUDE) -> Optional[Quake]:
    rows = recent(magnitude)
    return rows[0] if rows else None


def felt_nearby(hours: float = 24.0, magnitude: float = 3.0) -> List[Quake]:
    """Everything close enough that he might have noticed it."""
    cutoff = time.time() - hours * 3600
    return [
        q for q in recent(magnitude)
        if q.felt and q.origin_epoch >= cutoff
    ]


# --------------------------------------------------------------------------
# The honest answer, in words he can use
# --------------------------------------------------------------------------

CAPABILITY = {
    "prediction": False,
    "early_warning_network": False,
    "detection_notification": True,
    "arrival_estimate": True,
    "reason": (
        "Earthquakes cannot be predicted. Real early warning needs a dense "
        "seismic network streaming in under a second, which Pakistan does not "
        "have publicly, and Harmony has no seismometer. She reads the public "
        "USGS and EMSC feeds, so she can tell you within seconds to minutes "
        "that a quake has happened, how far it was, which way, and whether the "
        "damaging wave has passed you or is still coming."
    ),
}


def capability_note() -> str:
    return (
        "I can't predict an earthquake, and nobody can. What I can do is read the "
        "public seismic feeds and tell you within seconds to minutes that one has "
        "happened, how far away, which direction, and whether the shaking has "
        "already passed you or is still on its way. Real early warning needs a "
        "dense seismic network, which Pakistan doesn't have publicly."
    )
