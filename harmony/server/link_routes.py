"""
Link — keeping Harmony reachable on a bad Wi-Fi connection.

The boss's requirement is blunt and correct: she has to work on very slow
Wi-Fi, on any router. Two things are needed for that.

The first is reachability. A LAN address changes when the router hands out a
new lease, and stops working entirely on a different network. Harmony therefore
advertises a Bonjour name (`something.local`) that resolves on the local link
regardless of IP, and reports every address it answers on so the dashboard can
pick one that works.

The second is honesty about the link itself. On a weak connection the useful
thing is not a spinner, it is a number: how long a round trip takes and how
fast bytes arrive. These endpoints give the dashboard exactly that, plus a
diagnosis that says which part is broken instead of "something went wrong".

Nothing here changes the router or the Wi-Fi. Harmony cannot make a weak signal
strong, and will not claim to. She can make herself survive it.
"""

from __future__ import annotations

import os
import platform
import shutil
import socket
import time
from typing import Any, Dict, List

import httpx
from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from .. import __version__, config
from ..security import hardening
from . import network
from .forge_routes import _guard

router = APIRouter(prefix="/api")

STARTED_AT = time.time()

# Tiny, cacheable, and deliberately not compressed: this is the canary the
# dashboard polls to tell "slow" apart from "gone".
_PING_BODY = b'{"ok":true}'


@router.get("/ping")
def ping() -> Response:
    return Response(
        content=_PING_BODY,
        media_type="application/json",
        headers={
            "Cache-Control": "no-store, no-transform",
            "X-Harmony-Uptime": str(int(time.time() - STARTED_AT)),
            # Version travels in a header rather than the body, because the body
            # is eleven bytes on purpose: this endpoint is the one that has to
            # survive a bad router.
            "X-Harmony-Version": __version__,
        },
    )


@router.get("/link/status")
def link_status(request: Request) -> Dict[str, Any]:
    """Where Harmony can be reached, and from where this request came."""
    _guard(request)

    info = network.access_info()
    client = request.client.host if request.client else None

    return {
        "ok": True,
        "addresses": {
            "local": info["local_url"],
            "lan": info["lan_url"],
            "mdns": info.get("mdns_url"),
            "all_ips": info.get("other_ips") or [],
        },
        "port": info["port"],
        "https": info["https"],
        "client": client,
        "uptime_seconds": int(time.time() - STARTED_AT),
        "server_time": time.time(),
        "version": config.get("version", "1.4"),
    }


@router.get("/link/probe")
def link_probe(request: Request, bytes: int = 262144) -> Response:
    """
    Send a known number of bytes so the browser can measure real throughput.

    Capped at 512 KB: enough to separate "slow" from "unusable" without
    spending a large amount of a metered connection.
    """
    size = max(1024, min(524288, int(bytes)))

    chunk = b"HARMONY-LINK-PROBE-0123456789ABCDEF" * 32  # 1 KB
    body = (chunk * (size // len(chunk) + 1))[:size]

    return Response(
        content=body,
        media_type="application/octet-stream",
        headers={
            "Cache-Control": "no-store, no-transform",
            "Content-Length": str(size),
        },
    )


def _reachable(host: str, port: int = 443, timeout: float = 2.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _upstream(name: str, url: str, timeout: float = 4.0) -> Dict[str, Any]:
    """Is one of Harmony's outside sources answering right now?"""
    started = time.time()
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True) as client:
            response = client.get(url)
        return {
            "name": name,
            "ok": response.status_code < 400,
            "status": response.status_code,
            "ms": int((time.time() - started) * 1000),
        }
    except httpx.TimeoutException:
        return {"name": name, "ok": False, "status": None, "error": "timed out"}
    except httpx.HTTPError as exc:
        return {"name": name, "ok": False, "status": None, "error": type(exc).__name__}


@router.get("/link/diagnose")
def link_diagnose(request: Request) -> Dict[str, Any]:
    """
    Work out which part of the chain is failing.

    Ordered from the machine outwards: TLS, addresses, the port itself, the
    internet, then the outside services Harmony depends on. The dashboard turns
    this into plain sentences.
    """
    _guard(request)

    info = network.access_info()
    checks: List[Dict[str, Any]] = []

    # 1. Is TLS available? Phone microphones need it.
    checks.append({
        "name": "secure connection",
        "ok": bool(info["https"]),
        "detail": (
            "HTTPS is on, so phone microphones will work."
            if info["https"]
            else "HTTPS is off. Browsers block the microphone on plain HTTP."
        ),
        "fix": None if info["https"] else "Run ./run.sh --secure to create a certificate.",
    })

    # 2. Is there a LAN address at all?
    checks.append({
        "name": "wi-fi address",
        "ok": bool(info["lan_ip"]),
        "detail": (
            f"This Mac is at {info['lan_ip']}."
            if info["lan_ip"]
            else "No LAN address. This Mac is not on Wi-Fi."
        ),
        "fix": None if info["lan_ip"] else "Join a Wi-Fi network, then restart Harmony.",
    })

    # 3. Does a stable name exist that survives an IP change?
    checks.append({
        "name": "stable name",
        "ok": bool(info.get("mdns_url")),
        "detail": (
            f"Reachable as {info['mdns_name']} on any network."
            if info.get("mdns_url")
            else "No Bonjour name, so the address may change when the router does."
        ),
        "fix": None if info.get("mdns_url") else "Open System Settings, General, Sharing and name this Mac.",
    })

    # 4. Is the port actually listening?
    port = int(info["port"])
    listening = _reachable("127.0.0.1", port, timeout=1.5)
    checks.append({
        "name": "server port",
        "ok": listening,
        "detail": f"Port {port} is listening." if listening else f"Port {port} is not answering.",
        "fix": None if listening else "Restart Harmony with ./run.sh.",
    })

    # 5. Is the internet reachable at all?
    internet = _reachable("1.1.1.1", 443, timeout=2.5)
    checks.append({
        "name": "internet",
        "ok": internet,
        "detail": (
            "The internet is reachable. Weather, news and maps will refresh."
            if internet
            else "No internet. Harmony still works, but live data will be stale."
        ),
        "fix": None if internet else "This is the router or the ISP, not Harmony.",
    })

    # 6. Are the outside sources Harmony uses answering?
    upstream: List[Dict[str, Any]] = []
    if internet:
        upstream = [
            _upstream("weather", "https://api.open-meteo.com/v1/forecast?latitude=0&longitude=0&current=temperature_2m"),
            _upstream("earthquakes", "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/2.5_day.geojson"),
            _upstream("search", "https://nominatim.openstreetmap.org/search?q=lahore&format=json&limit=1"),
        ]

    slow = [item for item in upstream if item.get("ok") and (item.get("ms") or 0) > 3000]

    disk_free = shutil.disk_usage(str(config.DATA_DIR)).free if config.DATA_DIR.exists() else 0

    healthy = all(check["ok"] for check in checks)

    return {
        "ok": healthy,
        "checks": checks,
        "upstream": upstream,
        "slow_sources": [item["name"] for item in slow],
        "platform": platform.platform(),
        "disk_free_mb": int(disk_free / (1024 * 1024)),
        "addresses": info,
        "advice": _advice(checks, slow, internet),
    }


def _advice(checks: List[Dict[str, Any]], slow: List[Dict[str, Any]], internet: bool) -> List[str]:
    """Plain sentences, in the order worth trying."""
    tips: List[str] = []

    failing = [check for check in checks if not check["ok"]]
    for check in failing:
        if check.get("fix"):
            tips.append(check["fix"])

    if internet and slow:
        names = ", ".join(item["name"] for item in slow)
        tips.append(f"{names} answered slowly. Harmony will keep using cached data.")

    if not internet:
        tips.append("Harmony runs on this Mac, so voice commands still work without internet.")

    if not tips:
        tips.append("Everything checks out. If the phone feels slow, move closer to the router.")

    return tips
