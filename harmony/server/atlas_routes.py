"""
HTTP API for Atlas — Harmony's live map.

Tile routes are deliberately separate from data routes: an <img> tag cannot
send an access token, so tiles are guarded by rate limit and network check
only. Everything that answers with data goes through the full guard.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, Field

from ..atlas import cache as atlas_cache
from ..atlas import events, geo, live, satellite, service, tiles, tracking, weather
from ..security import hardening
from .forge_routes import _guard

router = APIRouter(prefix="/api/atlas")


# ---------------------------------------------------------------------------
# Payloads
# ---------------------------------------------------------------------------

class DevicePayload(BaseModel):
    name: str = "My device"
    lat: float
    lon: float
    accuracy: Optional[float] = None
    source: str = "browser"
    device_id: Optional[str] = None


class InvitePayload(BaseModel):
    name: str
    note: str = ""


class SharePayload(BaseModel):
    lat: float
    lon: float
    accuracy: Optional[float] = None


# ---------------------------------------------------------------------------
# Guards
# ---------------------------------------------------------------------------

def _light_guard(request: Request) -> None:
    """Rate limit and network check, but no token — for image requests."""
    client = request.client.host if request.client else "unknown"

    allowed, _ = hardening.tile_limiter.allow(client)
    if not allowed:
        raise HTTPException(429, "Too many map tiles. Wait a moment.")

    ok, reason = hardening.client_allowed(client)
    if not ok:
        raise HTTPException(403, reason)


def _fail(exc: Exception) -> JSONResponse:
    if isinstance(exc, HTTPException):
        raise exc
    return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


# ---------------------------------------------------------------------------
# Catalog and summary
# ---------------------------------------------------------------------------

@router.get("/catalog")
def atlas_catalog(request: Request) -> Dict[str, Any]:
    _guard(request)
    return service.catalog()


@router.get("/stats")
def atlas_stats(request: Request) -> Dict[str, Any]:
    _guard(request)
    return service.stats()


@router.get("/overview")
def atlas_overview(lat: float, lon: float, request: Request) -> Dict[str, Any]:
    _guard(request)
    return service.overview(lat, lon)


# ---------------------------------------------------------------------------
# Tiles
# ---------------------------------------------------------------------------

@router.get("/tiles/{layer}/{z}/{x}/{y}")
def atlas_tile(layer: str, z: int, x: int, y: int, request: Request) -> Response:
    _light_guard(request)
    try:
        body, content_type = tiles.tile(layer, z, x, y)
    except atlas_cache.AtlasError as exc:
        raise HTTPException(404, str(exc)) from None

    return Response(
        content=body,
        media_type=content_type,
        headers={
            "Cache-Control": "public, max-age=3600",
            "X-Atlas-Layer": layer,
        },
    )


@router.get("/radar/frames")
def atlas_radar_frames(request: Request) -> Dict[str, Any]:
    _guard(request)
    try:
        return tiles.rainviewer_frames()
    except atlas_cache.AtlasError as exc:
        return _fail(exc)


@router.get("/radar/tile/{z}/{x}/{y}")
def atlas_radar_tile(z: int, x: int, y: int, request: Request, path: str = "") -> Response:
    _light_guard(request)
    try:
        body, content_type = tiles.rainviewer_tile(path, z, x, y)
    except atlas_cache.AtlasError as exc:
        raise HTTPException(404, str(exc)) from None

    return Response(
        content=body,
        media_type=content_type,
        headers={"Cache-Control": "public, max-age=120"},
    )


# ---------------------------------------------------------------------------
# Incidents
# ---------------------------------------------------------------------------

@router.get("/incidents")
def atlas_incidents(
    request: Request,
    include: str = "earthquakes,eonet,gdacs,news",
    hours: int = 72,
    quake_level: str = "m4.5",
) -> Dict[str, Any]:
    _guard(request)
    wanted = [part.strip() for part in include.split(",") if part.strip()]
    return events.incidents(include=wanted, quake_level=quake_level, hours=hours)


# ---------------------------------------------------------------------------
# Weather
# ---------------------------------------------------------------------------

@router.get("/weather")
def atlas_weather(lat: float, lon: float, request: Request) -> Dict[str, Any]:
    _guard(request)
    try:
        return weather.point(lat, lon)
    except atlas_cache.AtlasError as exc:
        return _fail(exc)


@router.get("/air")
def atlas_air(lat: float, lon: float, request: Request) -> Dict[str, Any]:
    _guard(request)
    try:
        return weather.air_quality(lat, lon)
    except atlas_cache.AtlasError as exc:
        return _fail(exc)


@router.get("/sun")
def atlas_sun(lat: float, lon: float, request: Request, date: Optional[str] = None) -> Dict[str, Any]:
    _guard(request)
    try:
        return weather.sun(lat, lon, date)
    except atlas_cache.AtlasError as exc:
        return _fail(exc)


@router.get("/wind")
def atlas_wind(
    request: Request,
    north: float,
    south: float,
    east: float,
    west: float,
    cols: int = 14,
    rows: int = 9,
) -> Dict[str, Any]:
    _guard(request)
    try:
        return weather.wind_field(north, south, east, west, cols, rows)
    except atlas_cache.AtlasError as exc:
        return _fail(exc)


# ---------------------------------------------------------------------------
# Live movement
# ---------------------------------------------------------------------------

@router.get("/flights")
def atlas_flights(
    request: Request,
    north: float,
    south: float,
    east: float,
    west: float,
    limit: int = 400,
) -> Dict[str, Any]:
    _guard(request)
    return live.flights(
        {"north": north, "south": south, "east": east, "west": west}, limit=limit
    )


@router.get("/aircraft/{hex_id}")
def atlas_aircraft(hex_id: str, request: Request) -> Dict[str, Any]:
    _guard(request)
    try:
        return live.aircraft(hex_id)
    except atlas_cache.AtlasError as exc:
        return _fail(exc)


# ---------------------------------------------------------------------------
# Satellites
# ---------------------------------------------------------------------------

@router.get("/iss")
def atlas_iss(request: Request) -> Dict[str, Any]:
    _guard(request)
    try:
        return satellite.iss()
    except atlas_cache.AtlasError as exc:
        return _fail(exc)


@router.get("/satellites")
def atlas_satellites(request: Request, group: str = "stations", limit: int = 60) -> Dict[str, Any]:
    _guard(request)
    try:
        found = satellite.group_positions(group, limit)
        return {
            "group": group,
            "count": len(found),
            "satellites": found,
            "groups": satellite.GROUPS,
        }
    except atlas_cache.AtlasError as exc:
        return _fail(exc)


@router.get("/satellites/overhead")
def atlas_overhead(lat: float, lon: float, request: Request) -> Dict[str, Any]:
    _guard(request)
    return satellite.overhead(lat, lon)


@router.get("/passes")
def atlas_passes(
    lat: float,
    lon: float,
    request: Request,
    norad: int = 25544,
    days: int = 7,
    min_elevation: float = 10.0,
) -> Dict[str, Any]:
    _guard(request)
    try:
        return satellite.passes(lat, lon, norad, days, min_elevation)
    except atlas_cache.AtlasError as exc:
        return _fail(exc)


# ---------------------------------------------------------------------------
# Places and routes
# ---------------------------------------------------------------------------

@router.get("/search")
def atlas_search(q: str, request: Request, limit: int = 6) -> Dict[str, Any]:
    _guard(request)
    try:
        return {"results": geo.search(q, limit)}
    except atlas_cache.AtlasError as exc:
        return _fail(exc)


@router.get("/reverse")
def atlas_reverse(lat: float, lon: float, request: Request) -> Dict[str, Any]:
    _guard(request)
    try:
        return geo.reverse(lat, lon)
    except atlas_cache.AtlasError as exc:
        return _fail(exc)


@router.get("/route")
def atlas_route(
    from_lat: float,
    from_lon: float,
    to_lat: float,
    to_lon: float,
    request: Request,
    profile: str = "car",
) -> Dict[str, Any]:
    _guard(request)
    try:
        return geo.route((from_lat, from_lon), (to_lat, to_lon), profile)
    except atlas_cache.AtlasError as exc:
        return _fail(exc)


@router.get("/measure")
def atlas_measure(
    from_lat: float,
    from_lon: float,
    to_lat: float,
    to_lon: float,
    request: Request,
) -> Dict[str, Any]:
    _guard(request)
    distance = geo.haversine((from_lat, from_lon), (to_lat, to_lon))
    direction = geo.bearing((from_lat, from_lon), (to_lat, to_lon))
    return {
        "distance_km": round(distance, 2),
        "distance_miles": round(distance * 0.621371, 2),
        "bearing": round(direction),
        "direction": geo.compass(direction),
    }


# ---------------------------------------------------------------------------
# Tracking
# ---------------------------------------------------------------------------

@router.get("/track")
def atlas_track(request: Request) -> Dict[str, Any]:
    _guard(request)
    return {
        "everyone": tracking.everyone(),
        "devices": tracking.devices(),
        "people": tracking.people(),
        "privacy": tracking.privacy_note(),
    }


@router.post("/track/device")
def atlas_track_device(payload: DevicePayload, request: Request) -> Dict[str, Any]:
    _guard(request)
    try:
        return tracking.report_device(
            payload.name, payload.lat, payload.lon, payload.accuracy,
            payload.source, payload.device_id,
        )
    except tracking.TrackingError as exc:
        return _fail(exc)


@router.delete("/track/device/{device_id}")
def atlas_track_remove_device(device_id: str, request: Request) -> Dict[str, Any]:
    _guard(request)
    try:
        return tracking.remove_device(device_id)
    except tracking.TrackingError as exc:
        return _fail(exc)


@router.post("/track/people")
def atlas_track_invite(payload: InvitePayload, request: Request) -> Dict[str, Any]:
    _guard(request)
    try:
        return tracking.invite(payload.name, payload.note)
    except tracking.TrackingError as exc:
        return _fail(exc)


@router.delete("/track/people/{person_id}")
def atlas_track_revoke(person_id: str, request: Request) -> Dict[str, Any]:
    _guard(request)
    try:
        return tracking.revoke(person_id)
    except tracking.TrackingError as exc:
        return _fail(exc)


@router.get("/track/trail/{key}")
def atlas_track_trail(key: str, request: Request) -> Dict[str, Any]:
    _guard(request)
    return tracking.trail(key)


@router.get("/track/between")
def atlas_track_between(first: str, second: str, request: Request) -> Dict[str, Any]:
    _guard(request)
    try:
        return tracking.between(first, second)
    except tracking.TrackingError as exc:
        return _fail(exc)


@router.get("/track/link/{token}")
def atlas_track_link_info(token: str, request: Request) -> Dict[str, Any]:
    """What the tracked person's page shows before asking for location."""
    person = tracking.person_by_token(token)
    if not person:
        raise HTTPException(404, "This link is not valid.")
    return {
        "name": person["name"],
        "note": person.get("note", ""),
        "last_seen": person.get("updated"),
    }


@router.post("/track/share/{token}")
def atlas_track_share(token: str, payload: SharePayload, request: Request) -> Dict[str, Any]:
    """
    A tracked person sending their own position.

    No owner token here: the share token in the URL is the authorisation, and
    it only ever authorises that one person's own position.
    """
    _light_guard(request)
    try:
        return tracking.report_shared(token, payload.lat, payload.lon, payload.accuracy)
    except tracking.TrackingError as exc:
        return _fail(exc)


# ---------------------------------------------------------------------------
# The page a tracked person opens
# ---------------------------------------------------------------------------

TRACK_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
<title>Share your location</title>
<style>
  :root { color-scheme: dark; }
  * { box-sizing: border-box; }
  body {
    margin: 0; min-height: 100vh; display: flex; align-items: center; justify-content: center;
    background: radial-gradient(120% 100% at 50% 0%, #16203a 0%, #080a10 60%);
    color: #e8ecf6; font: 16px/1.55 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    padding: 24px;
  }
  .card {
    width: 100%; max-width: 420px; background: rgba(20,26,40,0.92);
    border: 1px solid rgba(120,150,255,0.22); border-radius: 20px; padding: 28px;
    box-shadow: 0 24px 70px rgba(0,0,0,0.55);
  }
  h1 { margin: 0 0 6px; font-size: 21px; letter-spacing: -0.02em; }
  .sub { color: #8b95ac; font-size: 14px; margin: 0 0 22px; }
  .who { color: #b9c6ff; font-weight: 600; }
  button {
    width: 100%; padding: 15px; border-radius: 12px; border: none; cursor: pointer;
    font-size: 16px; font-weight: 600; font-family: inherit;
    background: linear-gradient(180deg, #6f8cff, #4f6ae0); color: #fff;
  }
  button:disabled { opacity: 0.5; cursor: default; }
  .state { margin-top: 16px; font-size: 14px; color: #8b95ac; min-height: 22px; }
  .ok { color: #6fe09a; }
  .err { color: #ff8b8b; }
  .fine { margin-top: 20px; font-size: 12px; color: #5c6579; line-height: 1.6; }
  .stop {
    margin-top: 14px; background: none; border: 1px solid rgba(255,255,255,0.14);
    color: #8b95ac; font-weight: 500;
  }
</style>
</head>
<body>
  <div class="card">
    <h1>Share your location</h1>
    <p class="sub"><span class="who" id="who">Someone</span> asked you to appear on their map.</p>

    <button id="allow">Share my location</button>
    <button id="stop" class="stop" hidden>Stop sharing</button>

    <div class="state" id="state"></div>

    <p class="fine">
      Your position goes straight to their MacBook and nowhere else.
      It only updates while this page is open. Close the tab and it stops.
    </p>
  </div>

<script>
  const TOKEN = {token};
  const API = "/api/atlas";
  let timer = null;

  const stateEl = document.getElementById("state");
  const allowEl = document.getElementById("allow");
  const stopEl = document.getElementById("stop");

  function say(text, cls) {
    stateEl.textContent = text;
    stateEl.className = "state " + (cls || "");
  }

  fetch(API + "/track/link/" + TOKEN)
    .then(r => r.json())
    .then(d => { if (d.name) document.getElementById("who").textContent = d.name; })
    .catch(() => {});

  async function send() {
    if (!navigator.geolocation) {
      say("This browser cannot read your location.", "err");
      return;
    }
    navigator.geolocation.getCurrentPosition(async pos => {
      try {
        const res = await fetch(API + "/track/share/" + TOKEN, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            lat: pos.coords.latitude,
            lon: pos.coords.longitude,
            accuracy: pos.coords.accuracy
          })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || "Could not send");
        say("Sharing. Updated " + new Date().toLocaleTimeString(), "ok");
      } catch (err) {
        say(err.message, "err");
      }
    }, err => {
      say(err.code === 1
        ? "You declined. Allow location in your browser settings to share."
        : "Could not get a fix: " + err.message, "err");
    }, { enableHighAccuracy: true, maximumAge: 5000, timeout: 20000 });
  }

  allowEl.addEventListener("click", () => {
    allowEl.hidden = true;
    stopEl.hidden = false;
    say("Getting your position…");
    send();
    timer = setInterval(send, 30000);
  });

  stopEl.addEventListener("click", () => {
    if (timer) clearInterval(timer);
    timer = null;
    allowEl.hidden = false;
    stopEl.hidden = true;
    say("Stopped. You are no longer being updated.");
  });
</script>
</body>
</html>
"""


@router.get("/track/page/{token}", response_class=HTMLResponse)
def atlas_track_page(token: str, request: Request) -> HTMLResponse:
    """The share page, served inside the API tree."""
    _light_guard(request)
    if not tracking.person_by_token(token):
        raise HTTPException(404, "This link is not valid.")
    return HTMLResponse(TRACK_PAGE.replace("{token}", f'"{token}"'))
