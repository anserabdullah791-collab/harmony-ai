"""
Map tiles.

Harmony serves every tile herself rather than letting the browser reach out.
That is deliberate:

  * the dashboard's security policy only allows images from Harmony, so a
    direct tile URL would be blocked anyway
  * one polite User-Agent reaches the tile servers instead of a browser's
  * repeated views come off disk instead of the network

Base maps and satellite imagery both live here.
"""

from __future__ import annotations

import datetime as dt
from typing import Any, Dict, List, Optional

from . import cache

MAX_ZOOM = 18

# NASA and RainViewer answer 404 where a tile has no data rather than sending a
# blank image. A transparent pixel is the honest equivalent of "nothing here".
BLANK_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000a49444154789c63000100000500010d0a2db40000000049454e44ae426082"
)


def _tile_bytes(url: str, kind: str) -> tuple[bytes, str]:
    """Fetch a tile, turning "no data here" into a transparent pixel."""
    try:
        body, ctype, _ = cache.fetch_bytes(url, kind)
        return body, ctype
    except cache.AtlasError as exc:
        if "404" in str(exc):
            return BLANK_PNG, "image/png"
        raise

# ---------------------------------------------------------------------------
# Base layers
# ---------------------------------------------------------------------------

BASE_LAYERS: List[Dict[str, Any]] = [
    {
        "id": "osm",
        "name": "Standard",
        "group": "base",
        "kind": "tile",
        "url": "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
        "attribution": "© OpenStreetMap contributors",
        "max_zoom": 19,
        "ttl": "tile",
    },
    {
        "id": "osm-humanitarian",
        "name": "Humanitarian",
        "group": "base",
        "kind": "tile",
        "url": "https://a.tile.openstreetmap.fr/hot/{z}/{x}/{y}.png",
        "attribution": "© OpenStreetMap contributors, HOT",
        "max_zoom": 19,
        "ttl": "tile",
    },
    {
        "id": "carto-dark",
        "name": "Dark",
        "group": "base",
        "kind": "tile",
        "url": "https://basemaps.cartocdn.com/dark_all/{z}/{x}/{y}.png",
        "attribution": "© OpenStreetMap contributors, © CARTO",
        "max_zoom": 19,
        "ttl": "tile",
    },
    {
        "id": "carto-light",
        "name": "Light",
        "group": "base",
        "kind": "tile",
        "url": "https://basemaps.cartocdn.com/light_all/{z}/{x}/{y}.png",
        "attribution": "© OpenStreetMap contributors, © CARTO",
        "max_zoom": 19,
        "ttl": "tile",
    },
    {
        "id": "carto-voyager",
        "name": "Voyager",
        "group": "base",
        "kind": "tile",
        "url": "https://basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}.png",
        "attribution": "© OpenStreetMap contributors, © CARTO",
        "max_zoom": 19,
        "ttl": "tile",
    },
    {
        "id": "esri-satellite",
        "name": "Satellite",
        "group": "base",
        "kind": "tile",
        "url": "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        "attribution": "Imagery © Esri, Maxar, Earthstar Geographics",
        "max_zoom": 18,
        "ttl": "tile_satellite",
    },
    {
        "id": "esri-terrain",
        "name": "Terrain",
        "group": "base",
        "kind": "tile",
        "url": "https://server.arcgisonline.com/ArcGIS/rest/services/World_Terrain_Base/MapServer/tile/{z}/{y}/{x}",
        "attribution": "© Esri",
        "max_zoom": 13,
        "ttl": "tile",
    },
    {
        "id": "opentopomap",
        "name": "Topographic",
        "group": "base",
        "kind": "tile",
        "url": "https://a.tile.opentopomap.org/{z}/{x}/{y}.png",
        "attribution": "© OpenStreetMap contributors, SRTM, © OpenTopoMap (CC-BY-SA)",
        "max_zoom": 17,
        "ttl": "tile",
    },
]

# ---------------------------------------------------------------------------
# Satellite and weather imagery
# ---------------------------------------------------------------------------

# NASA GIBS serves daily global imagery. Every layer takes a date; the newest
# usable one is yesterday, because the archive lands a day behind.
GIBS_LAYERS: List[Dict[str, Any]] = [
    {
        "id": "gibs-viirs",
        "name": "Satellite true colour (VIIRS)",
        "group": "satellite",
        "layer": "VIIRS_SNPP_CorrectedReflectance_TrueColor",
        "ext": "jpg",
        "level": 9,
        "attribution": "NASA GIBS / VIIRS Suomi NPP",
        "description": "Yesterday's cloud-free surface imagery, 250 m per pixel.",
    },
    {
        "id": "gibs-modis",
        "name": "Satellite true colour (MODIS)",
        "group": "satellite",
        "layer": "MODIS_Terra_CorrectedReflectance_TrueColor",
        "ext": "jpg",
        "level": 9,
        "attribution": "NASA GIBS / MODIS Terra",
        "description": "Terra's daily true-colour pass.",
    },
    {
        "id": "gibs-black-marble",
        "name": "Night lights",
        "group": "satellite",
        "layer": "VIIRS_Black_Marble",
        "ext": "png",
        "level": 8,
        "fixed_date": "2016-01-01",
        "attribution": "NASA Black Marble",
        "description": "City lights from orbit, the classic night view.",
    },
    {
        "id": "gibs-goes",
        "name": "Weather satellite (GOES-East)",
        "group": "satellite",
        "layer": "GOES-East_ABI_GeoColor",
        "ext": "jpg",
        "level": 7,
        "attribution": "NOAA GOES-East / NASA GIBS",
        "description": "Geostationary weather satellite, updated continuously.",
        "fresh": True,
    },
]

RADAR_LAYERS: List[Dict[str, Any]] = [
    {
        "id": "radar-global",
        "name": "Rain radar",
        "group": "weather",
        "provider": "rainviewer",
        "attribution": "RainViewer",
        "description": "Global precipitation radar with a short nowcast.",
    },
    {
        "id": "radar-nexrad",
        "name": "US weather radar",
        "group": "weather",
        "provider": "nexrad",
        "url": "https://mesonet.agron.iastate.edu/cache/tile.py/1.0.0/nexrad-n0q-900913/{z}/{x}/{y}.png",
        "attribution": "NOAA NEXRAD via Iowa State Mesonet",
        "description": "Raw base reflectivity for the United States.",
    },
]


def _gibs_date(layer: Dict[str, Any]) -> str:
    """
    Which day of imagery to ask NASA for.

    For the daily archive layers Harmony asks for "default", which is how GIBS
    names the newest date it holds. That is deliberately better than guessing
    yesterday: NASA publishes a day or more behind, so a hard-coded date shows
    a blank map whenever the archive lags. Letting GIBS choose always gives the
    most recent picture that exists.

    Black Marble is the exception — it is a fixed annual mosaic, not a daily
    product, so it keeps its own date.
    """
    return layer.get("fixed_date", "default")


def _gibs_tile_url(layer: Dict[str, Any], z: int, x: int, y: int) -> str:
    date = _gibs_date(layer)
    return (
        f"https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/{layer['layer']}/default/"
        f"{date}/GoogleMapsCompatible_Level{layer['level']}/{z}/{y}/{x}.{layer['ext']}"
    )


def catalog() -> Dict[str, Any]:
    """Everything the map can draw as a tile layer."""
    return {
        "base": BASE_LAYERS,
        "satellite": [
            {k: v for k, v in layer.items() if k not in {"layer", "ext", "level", "fixed_date"}}
            | {"date": _gibs_date(layer)}
            for layer in GIBS_LAYERS
        ],
        "weather": RADAR_LAYERS,
    }


def tile(layer_id: str, z: int, x: int, y: int) -> tuple[bytes, str]:
    """Resolve one tile from any known layer."""
    if not (0 <= z <= MAX_ZOOM):
        raise cache.AtlasError("That zoom level is out of range.")
    if not (0 <= x < 2 ** z) or not (0 <= y < 2 ** z):
        raise cache.AtlasError("That tile does not exist.")

    for layer in BASE_LAYERS:
        if layer["id"] == layer_id:
            url = layer["url"].format(z=z, x=x, y=y)
            body, ctype, _ = cache.fetch_bytes(url, layer["ttl"])
            return body, ctype

    for layer in GIBS_LAYERS:
        if layer["id"] == layer_id:
            return _tile_bytes(_gibs_tile_url(layer, z, x, y), "gibs")

    for layer in RADAR_LAYERS:
        if layer["id"] == layer_id and layer.get("url"):
            return _tile_bytes(layer["url"].format(z=z, x=x, y=y), "tile_radar")

    raise cache.AtlasError(f"I don't have a layer called {layer_id}.")


def rainviewer_frames() -> Dict[str, Any]:
    """
    RainViewer's radar frame list: past observations plus nowcast.

    The list changes every few minutes, so it is cached briefly.
    """
    data = cache.fetch_json("https://api.rainviewer.com/public/weather-maps.json", "tile_radar")
    host = data.get("host", "https://tilecache.rainviewer.com")
    radar = data.get("radar") or {}

    past = [
        {"time": f.get("time"), "path": f.get("path"), "kind": "past"}
        for f in radar.get("past", [])
    ]
    nowcast = [
        {"time": f.get("time"), "path": f.get("path"), "kind": "nowcast"}
        for f in radar.get("nowcast", [])
    ]

    return {
        "host": host,
        "generated": data.get("generated"),
        "frames": past + nowcast,
        "latest": (past[-1] if past else None),
    }


def rainviewer_tile(path: str, z: int, x: int, y: int, color: int = 4, smooth: int = 1) -> tuple[bytes, str]:
    """Proxy one RainViewer radar tile."""
    if not path or ".." in path:
        raise cache.AtlasError("Bad radar frame.")
    url = (
        f"https://tilecache.rainviewer.com{path}/256/{z}/{x}/{y}/"
        f"{color}/1_{smooth}.png"
    )
    body, ctype, _ = cache.fetch_bytes(url, "tile_radar")
    return body, ctype
