/*
 * Link — making Harmony usable on a bad Wi-Fi connection.
 *
 * Three jobs, in order of importance:
 *
 * 1. Never hang. Every request gets a timeout and a couple of retries with
 *    jitter, so a dropped packet becomes a pause instead of a frozen screen.
 * 2. Tell the truth about the link. A round-trip time and a throughput figure
 *    are more useful than a spinner, so the banner shows real numbers.
 * 3. Shed weight automatically. On a slow or metered connection Harmony drops
 *    to lite mode: no incident feed, no map imagery, fewer tiles.
 *
 * The service worker (sw.js) does the fourth job: keeping the app shell on the
 * phone so the interface appears instantly even when the link is crawling.
 */

(function () {
  "use strict";

  const PROBE_URL = "/api/ping";
  const RTT_FAST = 350;      // below this, the link is good
  const RTT_SLOW = 1200;     // above this, call it slow
  const RTT_DEAD = 6000;     // above this, treat it as gone

  const state = {
    online: navigator.onLine,
    rtt: null,
    bestRtt: null,
    slowSamples: 0,
    healthySamples: 0,
    lite: false,
    liteManual: false,
    dismissed: false,
    probing: false,
    timer: null,
    interval: 15000,
    lastProbeAt: 0,
  };

  // ── small helpers ──────────────────────────────────────────────────────

  const $ = (id) => document.getElementById(id);

  function jitter(base) {
    return base + Math.random() * base * 0.4;
  }

  function sleep(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }

  function connectionInfo() {
    const connection =
      navigator.connection ||
      navigator.mozConnection ||
      navigator.webkitConnection ||
      null;

    if (!connection) return { known: false };

    return {
      known: true,
      effectiveType: connection.effectiveType || null,
      downlinkMbps: typeof connection.downlink === "number" ? connection.downlink : null,
      rttMs: typeof connection.rtt === "number" ? connection.rtt : null,
      saveData: Boolean(connection.saveData),
    };
  }

  // ── fetch with timeout and retries ─────────────────────────────────────

  /**
   * fetch, but bounded.
   *
   * A request that never answers is worse than one that fails, because the
   * interface sits there looking alive. Each attempt is aborted on a timer and
   * retried with growing gaps.
   */
  async function request(url, options, config) {
    const settings = config || {};
    const attempts = settings.attempts || 3;
    const timeout = settings.timeout || (state.lite ? 20000 : 12000);

    let lastError = null;

    for (let attempt = 0; attempt < attempts; attempt += 1) {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), timeout);

      try {
        const response = await fetch(url, {
          ...(options || {}),
          signal: controller.signal,
          cache: "no-store",
        });
        clearTimeout(timer);

        if (response.status === 429) {
          // Rate limited: back off rather than hammering.
          await sleep(jitter(900));
          lastError = new Error("Too many requests");
          continue;
        }

        return response;
      } catch (error) {
        clearTimeout(timer);
        lastError = error;

        const isAbort = error && error.name === "AbortError";
        if (attempt < attempts - 1) {
          announce(isAbort ? "reconnecting" : "retrying");
          await sleep(jitter(isAbort ? 600 : 400) * (attempt + 1));
        }
      }
    }

    throw lastError || new Error("Could not reach Harmony");
  }

  async function json(url, options, config) {
    const response = await request(url, options, config);
    if (!response.ok) {
      let detail = response.statusText;
      try {
        const body = await response.json();
        detail = body.detail || body.error || detail;
      } catch (_) {}
      throw new Error(detail);
    }
    return response.json();
  }

  // ── probing ────────────────────────────────────────────────────────────

  async function probe(force) {
    if (state.probing) return state.rtt;
    if (!force && Date.now() - state.lastProbeAt < 4000) return state.rtt;

    state.probing = true;
    state.lastProbeAt = Date.now();

    const started = performance.now();

    try {
      const response = await request(PROBE_URL, { method: "GET" }, { attempts: 2, timeout: 8000 });
      if (!response.ok) throw new Error("bad status");

      const rtt = Math.round(performance.now() - started);
      state.rtt = rtt;
      state.bestRtt = state.bestRtt === null ? rtt : Math.min(state.bestRtt, rtt);
      state.online = true;

      if (rtt > RTT_SLOW) {
        state.slowSamples += 1;
        state.healthySamples = 0;
      } else {
        state.healthySamples += 1;
        state.slowSamples = Math.max(0, state.slowSamples - 1);
      }

      // Two slow samples in a row is a pattern, not a blip.
      if (state.slowSamples >= 2 && !state.liteManual) enableLite(true);
      if (state.healthySamples >= 3 && state.lite && !state.liteManual) enableLite(false);

      evaluate();
    } catch (error) {
      state.online = navigator.onLine;
      state.rtt = null;
      announce(state.online ? "reconnecting" : "offline");
    } finally {
      state.probing = false;
    }

    return state.rtt;
  }

  async function measureThroughput() {
    try {
      const started = performance.now();
      const response = await request("/api/link/probe?bytes=262144", {}, { attempts: 1, timeout: 30000 });
      const bytes = Number(response.headers.get("content-length")) || 262144;
      const seconds = (performance.now() - started) / 1000;
      const kbps = Math.round((bytes * 8) / seconds / 1000);
      return { kbps, seconds: Math.round(seconds * 10) / 10 };
    } catch (_) {
      return null;
    }
  }

  // ── lite mode ──────────────────────────────────────────────────────────

  function enableLite(on, manual) {
    if (manual) state.liteManual = on;
    state.lite = on;
    document.body.classList.toggle("lite", on);

    const button = $("linkLiteBtn");
    if (button) {
      button.classList.toggle("on", on);
      button.textContent = on ? "Lite on" : "Lite mode";
    }

    window.dispatchEvent(new CustomEvent("harmony:lite", { detail: { lite: on } }));
  }

  // ── the banner ─────────────────────────────────────────────────────────

  function evaluate() {
    if (!state.online) return announce("offline");
    if (state.rtt === null) return announce("unknown");
    if (state.rtt > RTT_DEAD) return announce("stalled");
    if (state.rtt > RTT_SLOW) return announce("slow");
    if (state.lite && !state.liteManual) return announce("lite");
    return announce("good");
  }

  const MESSAGES = {
    offline: {
      tone: "bad",
      text: "No connection to this Wi-Fi. Harmony is still running on the Mac.",
    },
    stalled: {
      tone: "bad",
      text: "The connection has stalled. Trying again…",
    },
    reconnecting: {
      tone: "warn",
      text: "Reconnecting to Harmony…",
    },
    retrying: {
      tone: "warn",
      text: "Slow reply. Trying again…",
    },
    slow: {
      tone: "warn",
      text: "Weak Wi-Fi. Harmony is still responding, just slowly.",
    },
    lite: {
      tone: "warn",
      text: "Lite mode on to save this connection.",
    },
    unknown: {
      tone: "warn",
      text: "Checking the connection…",
    },
    good: {
      tone: "good",
      text: "Connected.",
    },
  };

  let hideTimer = null;

  function announce(kind) {
    const banner = $("linkBanner");
    if (!banner) return;

    const message = MESSAGES[kind] || MESSAGES.unknown;
    const text = $("linkText");
    const dot = $("linkDot");
    const liteBtn = $("linkLiteBtn");

    banner.classList.remove("warn", "bad");
    if (message.tone !== "good") banner.classList.add(message.tone);

    let body = message.text;
    if (kind === "slow" && state.rtt) body = `Weak Wi-Fi — ${state.rtt} ms round trip.`;
    if (kind === "lite" && state.rtt) body = `Lite mode on — ${state.rtt} ms round trip.`;
    if (kind === "good" && state.rtt) body = `Connected — ${state.rtt} ms.`;

    text.textContent = body;
    if (dot) dot.setAttribute("aria-hidden", "true");

    if (liteBtn) {
      liteBtn.hidden = kind === "offline";
      liteBtn.classList.toggle("on", state.lite);
      liteBtn.textContent = state.lite ? "Lite on" : "Lite mode";
    }

    const shouldShow = kind !== "good" || state.lite;

    clearTimeout(hideTimer);

    if (shouldShow) {
      banner.hidden = false;
    } else if (!state.dismissed) {
      banner.hidden = false;
      hideTimer = setTimeout(() => {
        banner.hidden = true;
      }, 2500);
    }
  }

  // ── lifecycle ──────────────────────────────────────────────────────────

  function schedule() {
    clearInterval(state.timer);

    // Probe more often when the link is bad, less when it is fine.
    state.interval = state.rtt === null || state.rtt > RTT_SLOW ? 6000 : 20000;

    state.timer = setInterval(() => {
      if (document.hidden) return;
      probe(false);
    }, state.interval);
  }

  function wire() {
    window.addEventListener("online", () => {
      state.online = true;
      state.dismissed = false;
      announce("reconnecting");
      probe(true).then(schedule);
    });

    window.addEventListener("offline", () => {
      state.online = false;
      announce("offline");
    });

    document.addEventListener("visibilitychange", () => {
      if (!document.hidden) probe(true);
    });

    const liteBtn = $("linkLiteBtn");
    if (liteBtn) {
      liteBtn.addEventListener("click", () => {
        enableLite(!state.lite, true);
        announce(state.lite ? "lite" : "good");
      });
    }

    const dismiss = $("linkDismiss");
    if (dismiss) {
      dismiss.addEventListener("click", () => {
        state.dismissed = true;
        $("linkBanner").hidden = true;
      });
    }

    const connection = connectionInfo();
    if (connection.known && (connection.saveData || /2g/.test(connection.effectiveType || ""))) {
      enableLite(true, false);
    }
  }

  async function registerWorker() {
    if (!("serviceWorker" in navigator)) return;
    if (location.protocol !== "https:" && location.hostname !== "localhost") return;

    try {
      await navigator.serviceWorker.register("/sw.js", { scope: "/" });
    } catch (_) {
      // The dashboard works without it; it just will not load instantly.
    }
  }

  function boot() {
    wire();
    registerWorker();
    probe(true).then(() => {
      schedule();
      announce(state.rtt !== null && state.rtt <= RTT_FAST ? "good" : undefined);
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }

  window.HarmonyLink = {
    json: json,
    request: request,
    probe: probe,
    measureThroughput: measureThroughput,
    setLite: (on) => enableLite(on, true),
    isLite: () => state.lite,
    rtt: () => state.rtt,
    connection: connectionInfo,
  };
})();
