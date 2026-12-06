"""
Harmony AI server.

Serves the dashboard, the REST API and the live WebSocket. Runs on the
MacBook at http://localhost:8420 by default.
"""

from __future__ import annotations

import asyncio
import contextlib
from pathlib import Path
from typing import Any, Dict

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .. import config
from ..core.agent import agent
from ..security import hardening
from ..security.audit import audit
from ..selfmod import integrity
from . import network
from .atlas_routes import router as atlas_router
from .forge_routes import router as forge_router
from .link_routes import router as link_router
from .. import __version__
from .routes import router
from .ws import manager

DASHBOARD_DIR = Path(__file__).resolve().parent.parent / "dashboard"

app = FastAPI(
    title="Harmony AI",
    description="Abdullah Anser's personal voice assistant.",
    version=__version__,
)

# Compress everything worth compressing. On a slow link a JSON payload of
# incidents and a 145 KB script both shrink by roughly four fifths.
app.add_middleware(GZipMiddleware, minimum_size=500, compresslevel=6)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Harmony is bound to the local network only
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/track/{token}", include_in_schema=False)
async def share_link(token: str) -> Any:
    """The short link a tracked person opens."""
    from fastapi.responses import RedirectResponse

    return RedirectResponse(f"/api/atlas/track/page/{token}")

@app.middleware("http")
async def fortify(request: Any, call_next: Any) -> Any:
    """Attach security headers and screen obviously hostile traffic."""
    client = request.client.host if request.client else "unknown"
    path = request.url.path

    # Static files and the page shell are not worth metering.
    if not (path == "/" or path.startswith("/static/")):
        if path.startswith("/api/atlas/tiles/") or path.startswith("/api/atlas/radar/tile/"):
            allowed, _ = hardening.tile_limiter.allow(client)
        else:
            allowed, _ = hardening.limiter.allow(client)

        if not allowed:
            hardening.record(
                hardening.Threat("rate_limit", "Too many requests", client, "medium")
            )
            return JSONResponse({"error": "Too many requests."}, status_code=429)

    response = await call_next(request)
    for name, value in hardening.security_headers().items():
        response.headers[name] = value
    return response


app.include_router(router)
app.include_router(forge_router)
app.include_router(atlas_router)
app.include_router(link_router)


@app.on_event("startup")
async def on_startup() -> None:
    config.ensure_directories()
    manager.bind_loop(asyncio.get_running_loop())

    def forward(message: Dict[str, Any]) -> None:
        manager.broadcast_threadsafe(message)

    agent.subscribe(forward)

    if config.get("integrity_check_on_start", True):
        try:
            state = integrity.verify()
            if not state.get("known"):
                integrity.save_manifest()
            elif not state.get("ok"):
                audit.record(
                    "integrity",
                    channel="system",
                    detail=f"Source changed: {', '.join(state.get('changed', [])[:5])}",
                    ok=False,
                )
        except Exception:
            pass

    # Sentinel starts watching by itself, because an early-warning system that
    # has to be switched on is not one. It is one daemon thread on a slow timer,
    # so it costs nothing when nothing is happening.
    try:
        from ..sentinel import pulse as sentinel_pulse

        if config.get("sentinel_enabled", True):
            sentinel_pulse.start()
    except Exception:
        pass

    # The clock. Alarms are useless if they only work while someone is looking at
    # the dashboard, so the engine starts with the server and pushes each fire to
    # every open client, which rings there.
    try:
        from ..automations import engine as automation_engine

        def announce(automation) -> None:
            manager.broadcast_threadsafe({
                "event": "automation",
                "label": automation.label,
                "at": automation.at,
                "kind": automation.kind,
                "message": automation.message or automation.label,
            })

        automation_engine.subscribe(announce)
        automation_engine.start()
    except Exception:
        pass

    audit.record("startup", channel="system", detail="Harmony server started")


@app.on_event("shutdown")
async def on_shutdown() -> None:
    try:
        from ..sentinel import pulse as sentinel_pulse

        sentinel_pulse.stop()
    except Exception:
        pass

    audit.record("shutdown_complete", channel="system", detail="Harmony server stopped")


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    await manager.connect(websocket)
    try:
        await websocket.send_json(
            {
                "event": "hello",
                "status": agent.status(),
                "identity": {
                    "name": config.get("assistant_name", "Harmony"),
                    "owner": config.get("owner_name"),
                },
            }
        )
        while True:
            raw = await websocket.receive_text()
            # The socket is a monitor by default; commands must go through
            # /api/command with channel="voice" so the guard can verify them.
            if raw.strip() == "ping":
                await websocket.send_json({"event": "pong"})
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception:
        manager.disconnect(websocket)


@app.get("/")
def serve_dashboard() -> Any:
    index = DASHBOARD_DIR / "index.html"
    if not index.exists():
        return JSONResponse(
            {"error": "Dashboard files missing."}, status_code=500
        )
    return FileResponse(index)


@app.get("/sw.js", include_in_schema=False)
def serve_service_worker() -> Any:
    """
    The service worker has to live at the root, otherwise it can only control
    files under /static and the app shell would not be cached.
    """
    worker = DASHBOARD_DIR / "sw.js"
    if not worker.exists():
        return JSONResponse({"error": "Service worker missing."}, status_code=404)

    return FileResponse(
        worker,
        media_type="application/javascript",
        headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"},
    )


@app.get("/health")
def health() -> Dict[str, Any]:
    return {"ok": True, "assistant": config.get("assistant_name", "Harmony")}


class CachedStatic(StaticFiles):
    """
    Static files with cache lifetimes that match how often they change.

    Leaflet is vendored at a fixed version, so it can be cached hard. Harmony's
    own scripts change with every update, so they are revalidated. Getting this
    wrong on a slow link means either a stale interface or a full re-download
    on every visit.
    """

    async def get_response(self, path: str, scope: Any) -> Any:
        response = await super().get_response(path, scope)

        if path.startswith("vendor/"):
            response.headers["Cache-Control"] = "public, max-age=2592000, immutable"
        else:
            response.headers["Cache-Control"] = "no-cache"

        return response


if DASHBOARD_DIR.exists():
    app.mount("/static", CachedStatic(directory=str(DASHBOARD_DIR)), name="static")


def run() -> None:
    host = config.get("host", "0.0.0.0")
    port = int(config.get("port", 8420))

    # Phone mode: she is running on the phone itself, so loopback is the whole
    # network surface. No certificate either, because Chrome already treats
    # localhost as a secure context, which is what the microphone and the
    # fingerprint sensor both need.
    phone_mode = bool(config.get("phone_mode", False))
    if phone_mode:
        host = config.get("host", "127.0.0.1")

    ssl_kwargs: Dict[str, Any] = {}
    if config.get("https", True) and not phone_mode:
        if network.ensure_certificate():
            files = network.cert_files()
            if files:
                ssl_kwargs = files

    if phone_mode:
        print(
            "\n  Harmony is running on this phone.\n"
            f"  Open http://localhost:{port} in Chrome on this device.\n"
            "  Nothing else on the network can reach her.\n",
            flush=True,
        )
    else:
        print(network.terminal_banner(), flush=True)

    uvicorn.run(
        "harmony.server.app:app",
        host=host,
        port=port,
        log_level="info",
        reload=False,
        **ssl_kwargs,
    )


if __name__ == "__main__":
    run()
