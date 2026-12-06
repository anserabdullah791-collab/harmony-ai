"""
Atlas — the shared plumbing under the map.

Every outside request Harmony makes on behalf of the map goes through here:
one user agent, one timeout, one disk cache. Nothing else in the module talks
to the network directly.

Two things matter more than they look:

  * A polite User-Agent. OpenStreetMap, Nominatim and NASA all throttle or ban
    anonymous traffic. Harmony identifies herself.
  * A cache with per-source lifetimes. Map tiles do not change every second;
    radar does. Serving from disk keeps Harmony fast and keeps her a good
    citizen of free public APIs.
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import httpx

from .. import config

USER_AGENT = (
    "HarmonyAI/1.3 (personal assistant on macOS; owner Abdullah Anser; "
    "+https://github.com/anserabdullah791-collab/harmony-ai)"
)

DEFAULT_TIMEOUT = 20.0
CACHE_DIR = Path(config.get("data_dir", Path.home() / ".harmony")) / "atlas_cache"

# Lifetimes in seconds. Anything not listed falls back to DEFAULT_TTL.
TTL: Dict[str, int] = {
    "tile": 6 * 3600,
    "tile_satellite": 3 * 3600,
    "tile_radar": 120,
    "gibs": 3600,
    "quakes": 120,
    "eonet": 300,
    "gdacs": 900,
    "flights": 20,
    "iss": 5,
    "weather": 600,
    "airquality": 900,
    "news": 300,
    "geocode": 30 * 86400,
    "reverse": 30 * 86400,
    "route": 3600,
    "sun": 3600,
    "earth": 86400,
    # Sentinel feeds. Short, because an earthquake alert that is five minutes
    # stale is not an alert.
    "quake_hour": 45,
    "quake_day": 90,
    "quake_emsc": 45,
    "cisa_kev": 3600,
}
DEFAULT_TTL = 600

MAX_CACHE_BYTES = 400 * 1024 * 1024  # 400 MB cap, pruned oldest-first


class AtlasError(Exception):
    """An outside source refused, timed out, or answered with nonsense."""


def _key(url: str, extra: str = "") -> str:
    return hashlib.sha256(f"{url}|{extra}".encode("utf-8")).hexdigest()[:32]


def _paths(key: str) -> Tuple[Path, Path]:
    folder = CACHE_DIR / key[:2]
    return folder / f"{key}.bin", folder / f"{key}.meta"


def cache_get(url: str, kind: str = "default", extra: str = "") -> Optional[Tuple[bytes, str]]:
    """Return (body, content_type) when a fresh copy exists."""
    body_path, meta_path = _paths(_key(url, extra))
    if not body_path.exists() or not meta_path.exists():
        return None

    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None

    ttl = TTL.get(kind, DEFAULT_TTL)
    if time.time() - meta.get("stored_at", 0) > ttl:
        return None

    try:
        return body_path.read_bytes(), meta.get("content_type", "application/octet-stream")
    except OSError:
        return None


def cache_put(url: str, body: bytes, content_type: str, extra: str = "") -> None:
    body_path, meta_path = _paths(_key(url, extra))
    try:
        body_path.parent.mkdir(parents=True, exist_ok=True)
        body_path.write_bytes(body)
        meta_path.write_text(
            json.dumps({"url": url, "stored_at": time.time(), "content_type": content_type}),
            encoding="utf-8",
        )
    except OSError:
        pass


def prune() -> Dict[str, Any]:
    """Keep the cache under its cap, dropping the oldest files first."""
    if not CACHE_DIR.exists():
        return {"removed": 0, "freed_bytes": 0}

    files = [p for p in CACHE_DIR.rglob("*.bin")]
    total = sum(p.stat().st_size for p in files if p.exists())
    if total <= MAX_CACHE_BYTES:
        return {"removed": 0, "freed_bytes": 0, "total_bytes": total}

    files.sort(key=lambda p: p.stat().st_mtime if p.exists() else 0)
    freed = 0
    removed = 0
    for path in files:
        if total - freed <= MAX_CACHE_BYTES * 0.8:
            break
        try:
            size = path.stat().st_size
            path.unlink()
            meta = path.with_suffix(".meta")
            if meta.exists():
                meta.unlink()
            freed += size
            removed += 1
        except OSError:
            continue

    return {"removed": removed, "freed_bytes": freed, "total_bytes": total - freed}


def cache_stats() -> Dict[str, Any]:
    if not CACHE_DIR.exists():
        return {"files": 0, "bytes": 0}
    files = list(CACHE_DIR.rglob("*.bin"))
    return {
        "files": len(files),
        "bytes": sum(p.stat().st_size for p in files if p.exists()),
    }


# ---------------------------------------------------------------------------
# Fetching
# ---------------------------------------------------------------------------

def fetch_bytes(
    url: str,
    kind: str = "default",
    extra: str = "",
    timeout: float = DEFAULT_TIMEOUT,
    use_cache: bool = True,
) -> Tuple[bytes, str, bool]:
    """
    GET a URL and return (body, content_type, from_cache).

    Raises AtlasError with a human-readable reason on failure, so the route
    layer can tell the boss something true instead of a stack trace.
    """
    if use_cache:
        hit = cache_get(url, kind, extra)
        if hit:
            return hit[0], hit[1], True

    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "*/*",
        "Accept-Encoding": "gzip, deflate",
    }

    try:
        with httpx.Client(timeout=timeout, follow_redirects=True, headers=headers) as client:
            response = client.get(url)
    except httpx.TimeoutException:
        raise AtlasError(f"{_host(url)} took too long to answer.") from None
    except httpx.HTTPError as exc:
        raise AtlasError(f"Could not reach {_host(url)}: {type(exc).__name__}") from None

    if response.status_code >= 400:
        raise AtlasError(f"{_host(url)} answered {response.status_code}.")

    content_type = response.headers.get("content-type", "application/octet-stream")
    body = response.content

    if use_cache and body:
        cache_put(url, body, content_type, extra)

    return body, content_type, False


def fetch_json(
    url: str,
    kind: str = "default",
    extra: str = "",
    timeout: float = DEFAULT_TIMEOUT,
) -> Any:
    body, _content_type, _cached = fetch_bytes(url, kind, extra, timeout)
    try:
        return json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise AtlasError(f"{_host(url)} sent something that is not JSON.") from None


def fetch_text(url: str, kind: str = "default", extra: str = "", timeout: float = DEFAULT_TIMEOUT) -> str:
    body, _content_type, _cached = fetch_bytes(url, kind, extra, timeout)
    try:
        return body.decode("utf-8", errors="replace")
    except Exception:
        raise AtlasError(f"Could not read {_host(url)}.") from None


def _host(url: str) -> str:
    try:
        return url.split("/")[2]
    except IndexError:
        return url


def optional(fn, default: Any = None) -> Any:
    """Run a provider, swallow AtlasError, return the default instead."""
    try:
        return fn()
    except AtlasError:
        return default
