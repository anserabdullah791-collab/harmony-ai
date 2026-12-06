"""
Weather.

Open-Meteo does the heavy lifting: it is free, needs no key, and accepts many
coordinates in a single request. That last part is what makes the animated wind
layer possible — one call fills a whole grid of vectors instead of one call per
pixel.

Air quality comes from Open-Meteo's companion endpoint, which carries CAMS
model output: PM2.5, PM10, ozone, and a European AQI.
"""

from __future__ import annotations

import datetime as dt
import math
from typing import Any, Dict, List, Optional, Tuple

from . import cache

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
AIR_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
SUN_URL = "https://api.sunrise-sunset.org/json"

CURRENT_FIELDS = (
    "temperature_2m,relative_humidity_2m,apparent_temperature,"
    "precipitation,rain,showers,snowfall,weather_code,cloud_cover,"
    "pressure_msl,wind_speed_10m,wind_direction_10m,wind_gusts_10m,is_day"
)

HOURLY_FIELDS = (
    "temperature_2m,precipitation_probability,precipitation,"
    "wind_speed_10m,wind_direction_10m,cloud_cover,weather_code"
)

DAILY_FIELDS = (
    "weather_code,temperature_2m_max,temperature_2m_min,"
    "precipitation_sum,precipitation_probability_max,"
    "wind_speed_10m_max,sunrise,sunset,uv_index_max"
)

# WMO weather interpretation codes, in Harmony's own words.
WEATHER_CODES: Dict[int, str] = {
    0: "Clear sky",
    1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Freezing fog",
    51: "Light drizzle", 53: "Drizzle", 55: "Heavy drizzle",
    56: "Freezing drizzle", 57: "Heavy freezing drizzle",
    61: "Light rain", 63: "Rain", 65: "Heavy rain",
    66: "Freezing rain", 67: "Heavy freezing rain",
    71: "Light snow", 73: "Snow", 75: "Heavy snow", 77: "Snow grains",
    80: "Light showers", 81: "Showers", 82: "Violent showers",
    85: "Light snow showers", 86: "Heavy snow showers",
    95: "Thunderstorm", 96: "Thunderstorm with hail", 99: "Severe thunderstorm with hail",
}


def describe(code: Any) -> str:
    try:
        return WEATHER_CODES.get(int(code), "Unknown conditions")
    except (TypeError, ValueError):
        return "Unknown conditions"


def _clamp_lat(lat: float) -> float:
    return max(-90.0, min(90.0, lat))


def _wrap_lon(lon: float) -> float:
    return ((lon + 180.0) % 360.0) - 180.0


# ---------------------------------------------------------------------------
# Point forecast
# ---------------------------------------------------------------------------

def point(lat: float, lon: float, timezone: str = "auto") -> Dict[str, Any]:
    """Everything Harmony knows about the weather at one place."""
    url = (
        f"{FORECAST_URL}?latitude={lat}&longitude={lon}"
        f"&current={CURRENT_FIELDS}&hourly={HOURLY_FIELDS}&daily={DAILY_FIELDS}"
        f"&timezone={timezone}&forecast_days=7"
    )
    data = cache.fetch_json(url, "weather")

    current = data.get("current") or {}
    daily = data.get("daily") or {}
    hourly = data.get("hourly") or {}

    forecast: List[Dict[str, Any]] = []
    times = daily.get("time") or []
    for index, day in enumerate(times):
        forecast.append(
            {
                "date": day,
                "code": _at(daily.get("weather_code"), index),
                "summary": describe(_at(daily.get("weather_code"), index)),
                "high": _at(daily.get("temperature_2m_max"), index),
                "low": _at(daily.get("temperature_2m_min"), index),
                "rain_mm": _at(daily.get("precipitation_sum"), index),
                "rain_chance": _at(daily.get("precipitation_probability_max"), index),
                "wind_max": _at(daily.get("wind_speed_10m_max"), index),
                "uv": _at(daily.get("uv_index_max"), index),
                "sunrise": _at(daily.get("sunrise"), index),
                "sunset": _at(daily.get("sunset"), index),
            }
        )

    next_hours: List[Dict[str, Any]] = []
    hour_times = hourly.get("time") or []
    for index, stamp in enumerate(hour_times[:24]):
        next_hours.append(
            {
                "time": stamp,
                "temperature": _at(hourly.get("temperature_2m"), index),
                "rain_chance": _at(hourly.get("precipitation_probability"), index),
                "rain_mm": _at(hourly.get("precipitation"), index),
                "wind": _at(hourly.get("wind_speed_10m"), index),
                "code": _at(hourly.get("weather_code"), index),
            }
        )

    return {
        "location": {
            "lat": data.get("latitude", lat),
            "lon": data.get("longitude", lon),
            "elevation": data.get("elevation"),
            "timezone": data.get("timezone"),
        },
        "current": {
            "temperature": current.get("temperature_2m"),
            "feels_like": current.get("apparent_temperature"),
            "humidity": current.get("relative_humidity_2m"),
            "precipitation": current.get("precipitation"),
            "cloud_cover": current.get("cloud_cover"),
            "pressure": current.get("pressure_msl"),
            "wind_speed": current.get("wind_speed_10m"),
            "wind_direction": current.get("wind_direction_10m"),
            "wind_gusts": current.get("wind_gusts_10m"),
            "is_day": current.get("is_day"),
            "code": current.get("weather_code"),
            "summary": describe(current.get("weather_code")),
            "observed": current.get("time"),
            "units": {
                "temperature": data.get("current_units", {}).get("temperature_2m", "°C"),
                "wind_speed": data.get("current_units", {}).get("wind_speed_10m", "km/h"),
                "precipitation": data.get("current_units", {}).get("precipitation", "mm"),
            },
        },
        "hourly": next_hours,
        "daily": forecast,
        "source": "Open-Meteo",
    }


def _at(values: Any, index: int) -> Any:
    if isinstance(values, list) and index < len(values):
        return values[index]
    return None


# ---------------------------------------------------------------------------
# Air quality
# ---------------------------------------------------------------------------

def air_quality(lat: float, lon: float) -> Dict[str, Any]:
    """Particulates and AQI. Useful where the air genuinely matters."""
    url = (
        f"{AIR_URL}?latitude={lat}&longitude={lon}"
        "&current=pm2_5,pm10,carbon_monoxide,nitrogen_dioxide,ozone,"
        "sulphur_dioxide,european_aqi,us_aqi,dust"
    )
    data = cache.fetch_json(url, "airquality")
    current = data.get("current") or {}

    aqi = current.get("european_aqi")
    return {
        "current": current,
        "band": _aqi_band(aqi),
        "source": "Open-Meteo / CAMS",
    }


def _aqi_band(aqi: Any) -> str:
    try:
        value = float(aqi)
    except (TypeError, ValueError):
        return "unknown"
    if value <= 20:
        return "good"
    if value <= 40:
        return "fair"
    if value <= 60:
        return "moderate"
    if value <= 80:
        return "poor"
    if value <= 100:
        return "very poor"
    return "extremely poor"


# ---------------------------------------------------------------------------
# Wind field — the animated layer
# ---------------------------------------------------------------------------

def wind_field(
    north: float,
    south: float,
    east: float,
    west: float,
    cols: int = 14,
    rows: int = 9,
) -> Dict[str, Any]:
    """
    A grid of wind vectors across the visible map.

    Open-Meteo accepts comma-separated coordinates, so the whole grid costs one
    request. Vectors are returned as u (eastward) and v (northward) components,
    which is what a particle animation needs.
    """
    cols = max(2, min(cols, 30))
    rows = max(2, min(rows, 20))

    lats: List[float] = []
    lons: List[float] = []

    for row in range(rows):
        for col in range(cols):
            lat = south + (north - south) * (row / (rows - 1))
            lon = west + (east - west) * (col / (cols - 1))
            lats.append(round(_clamp_lat(lat), 3))
            lons.append(round(_wrap_lon(lon), 3))

    lat_param = ",".join(str(v) for v in lats)
    lon_param = ",".join(str(v) for v in lons)

    url = (
        f"{FORECAST_URL}?latitude={lat_param}&longitude={lon_param}"
        "&current=wind_speed_10m,wind_direction_10m,temperature_2m"
        "&wind_speed_unit=ms&timezone=UTC"
    )
    data = cache.fetch_json(url, "weather", extra=f"{rows}x{cols}")

    # A single location answers with a flat object, many with a list.
    blocks = data if isinstance(data, list) else [data]

    vectors: List[Dict[str, Any]] = []
    for index, block in enumerate(blocks):
        if index >= len(lats):
            break
        current = block.get("current") or {}
        speed = current.get("wind_speed_10m")
        direction = current.get("wind_direction_10m")
        if speed is None or direction is None:
            continue

        # Meteorological direction is where the wind comes FROM.
        radians = math.radians(float(direction))
        u = -float(speed) * math.sin(radians)
        v = -float(speed) * math.cos(radians)

        vectors.append(
            {
                "lat": lats[index],
                "lon": lons[index],
                "u": round(u, 2),
                "v": round(v, 2),
                "speed": round(float(speed), 2),
                "temperature": current.get("temperature_2m"),
            }
        )

    return {
        "grid": {"rows": rows, "cols": cols},
        "bounds": {"north": north, "south": south, "east": east, "west": west},
        "vectors": vectors,
        "count": len(vectors),
        "units": "m/s",
        "source": "Open-Meteo",
        "generated": dt.datetime.now(dt.timezone.utc).timestamp(),
    }


# ---------------------------------------------------------------------------
# Sun
# ---------------------------------------------------------------------------

def sun(lat: float, lon: float, date: Optional[str] = None) -> Dict[str, Any]:
    """Sunrise, sunset, solar noon and day length."""
    day = date or dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    url = f"{SUN_URL}?lat={lat}&lng={lon}&date={day}&formatted=0"
    data = cache.fetch_json(url, "sun", extra=day)

    results = data.get("results") or {}
    return {
        "date": day,
        "sunrise": results.get("sunrise"),
        "sunset": results.get("sunset"),
        "solar_noon": results.get("solar_noon"),
        "day_length_seconds": results.get("day_length"),
        "civil_twilight_begin": results.get("civil_twilight_begin"),
        "civil_twilight_end": results.get("civil_twilight_end"),
        "status": data.get("status"),
    }


# ---------------------------------------------------------------------------
# Composite
# ---------------------------------------------------------------------------

def bundle(lat: float, lon: float) -> Dict[str, Any]:
    """Weather, air and sun in one call for a map click."""
    return {
        "weather": cache.optional(lambda: point(lat, lon), default=None),
        "air": cache.optional(lambda: air_quality(lat, lon), default=None),
        "sun": cache.optional(lambda: sun(lat, lon), default=None),
    }
