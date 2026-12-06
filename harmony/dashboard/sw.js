/*
 * Harmony's service worker.
 *
 * This is the piece that makes a weak connection survivable. The interface is
 * cached on the phone, so opening Harmony is instant even when the link is
 * crawling, and map tiles that have been seen once are kept, so panning back
 * over familiar ground costs nothing.
 *
 * Deliberate limits:
 *   - Live data (/api/ except tiles) is never cached. Stale weather presented
 *     as current would be a lie.
 *   - Tiles are capped, so the cache cannot grow without bound on a phone.
 */

const VERSION = "harmony-v14";
const SHELL_CACHE = `${VERSION}-shell`;
const TILE_CACHE = `${VERSION}-tiles`;
const MAX_TILES = 400;

const SHELL = [
  "/",
  "/static/styles.css",
  "/static/app.js",
  "/static/link.js",
  "/static/atlas.js",
  "/static/vendor/leaflet.js",
  "/static/vendor/leaflet.css",
];

// ── install ────────────────────────────────────────────────────────────

self.addEventListener("install", (event) => {
  event.waitUntil(
    (async () => {
      const cache = await caches.open(SHELL_CACHE);

      // addAll fails the whole install if one file 404s, so each is separate.
      await Promise.all(
        SHELL.map((url) =>
          cache.add(new Request(url, { cache: "reload" })).catch(() => {})
        )
      );

      await self.skipWaiting();
    })()
  );
});

// ── activate ───────────────────────────────────────────────────────────

self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      const names = await caches.keys();
      await Promise.all(
        names
          .filter((name) => !name.startsWith(VERSION))
          .map((name) => caches.delete(name))
      );

      await self.clients.claim();
    })()
  );
});

// ── strategies ─────────────────────────────────────────────────────────

async function networkFirst(request, timeoutMs) {
  const cache = await caches.open(SHELL_CACHE);

  try {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs || 5000);

    const response = await fetch(request, { signal: controller.signal });
    clearTimeout(timer);

    if (response && response.ok) {
      cache.put("/", response.clone()).catch(() => {});
    }
    return response;
  } catch (_) {
    const cached = await cache.match("/");
    if (cached) return cached;
    throw _;
  }
}

async function cacheFirst(request, cacheName) {
  const cache = await caches.open(cacheName);
  const hit = await cache.match(request);
  if (hit) return hit;

  const response = await fetch(request);
  if (response && (response.ok || response.type === "opaque")) {
    cache.put(request, response.clone()).catch(() => {});
  }
  return response;
}

async function staleWhileRevalidate(request) {
  const cache = await caches.open(SHELL_CACHE);
  const hit = await cache.match(request);

  const network = fetch(request)
    .then((response) => {
      if (response && response.ok) {
        cache.put(request, response.clone()).catch(() => {});
      }
      return response;
    })
    .catch(() => null);

  return hit || (await network) || new Response("", { status: 504 });
}

async function trimTiles() {
  const cache = await caches.open(TILE_CACHE);
  const keys = await cache.keys();

  if (keys.length <= MAX_TILES) return;

  // Cache API keeps insertion order, so the first keys are the oldest.
  const excess = keys.length - MAX_TILES;
  await Promise.all(keys.slice(0, excess).map((key) => cache.delete(key)));
}

// ── fetch routing ──────────────────────────────────────────────────────

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;

  const url = new URL(request.url);

  // Only this origin. Harmony never proxies anything else.
  if (url.origin !== self.location.origin) return;

  // Opening the app.
  if (request.mode === "navigate") {
    event.respondWith(networkFirst(request, 5000));
    return;
  }

  // Map tiles: cache hard, they never change.
  if (url.pathname.startsWith("/api/atlas/tiles/")) {
    event.respondWith(
      cacheFirst(request, TILE_CACHE).then(async (response) => {
        if (Math.random() < 0.05) await trimTiles();
        return response;
      })
    );
    return;
  }

  // Everything else live: network only, never stale.
  if (url.pathname.startsWith("/api/")) return;

  // Vendored libraries never change within a version.
  if (url.pathname.startsWith("/static/vendor/")) {
    event.respondWith(cacheFirst(request, SHELL_CACHE));
    return;
  }

  // Harmony's own files: show instantly, refresh in the background.
  if (url.pathname.startsWith("/static/")) {
    event.respondWith(staleWhileRevalidate(request));
    return;
  }
});

// ── messages ───────────────────────────────────────────────────────────

self.addEventListener("message", (event) => {
  if (event.data === "skip-waiting") self.skipWaiting();
});
