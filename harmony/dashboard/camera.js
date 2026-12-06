/*
 * Camera — the dashboard side.
 *
 * Two paths, deliberately different:
 *   local   the Mac's own camera, captured by ffmpeg on the server
 *   device  this browser's camera through getUserMedia, which the browser gates
 *
 * Both end in the same place and both are logged. Neither runs on a timer.
 */

(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const esc = (value) =>
    String(value === undefined || value === null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");

  let started = false;
  let stream = null;

  async function api(path, options) {
    const response = await fetch(path, options);
    if (!response.ok) {
      let detail = "HTTP " + response.status;
      try {
        const body = await response.json();
        if (body.detail) detail = body.detail;
      } catch (err) { /* keep the status code */ }
      throw new Error(detail);
    }
    return response.json();
  }

  // -- status ------------------------------------------------------------

  async function refreshStatus() {
    try {
      const data = await api("/api/camera/status");

      const parts = [];
      if (!data.enabled) parts.push("Switched off");
      else if (!data.can_capture) parts.push("No camera reachable");
      else parts.push("Ready");

      $("camState").textContent =
        `${parts[0]} · ${data.captures || 0} capture${data.captures === 1 ? "" : "s"}`;

      $("camNote").textContent = data.note || "";

      const toggle = $("camEnabled");
      if (toggle) toggle.checked = !!data.enabled;

      const warn = $("camWarn");
      if (data.capturing) {
        warn.textContent = "The lens is open right now.";
        warn.classList.add("is-live");
      } else {
        warn.textContent = data.enabled
          ? "macOS shows its own green light whenever the lens is live. Nothing here can hide that."
          : "Nothing can capture while this is off, including voice commands.";
        warn.classList.remove("is-live");
      }
    } catch (err) {
      $("camState").textContent = "Camera status unavailable";
      $("camNote").textContent = err.message;
    }
  }

  // -- capture -----------------------------------------------------------

  async function capture(kind) {
    const seconds = kind === "video" ? 5 : 0;
    $("camWarn").textContent = kind === "video"
      ? "Recording for five seconds…"
      : "Capturing…";

    try {
      const result = await api("/api/camera/capture", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ kind, seconds }),
      });

      $("camWarn").textContent = result.message || "";
      if (!result.ok) {
        $("camWarn").classList.add("is-live");
      } else {
        $("camWarn").classList.remove("is-live");
      }
      refreshStatus();
      loadGallery();
    } catch (err) {
      $("camWarn").textContent = err.message;
      $("camWarn").classList.add("is-live");
    }
  }

  // -- browser camera ----------------------------------------------------

  async function startBrowserCamera() {
    const card = $("camPreviewCard");
    card.style.display = "";

    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      $("camWarn").textContent =
        "This browser will not give a page a camera. Open the dashboard over HTTPS on the phone instead.";
      return;
    }

    try {
      stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "environment", width: { ideal: 1280 } },
        audio: false,
      });
      $("camVideoEl").srcObject = stream;
      $("camWarn").textContent = "Preview is live on this device. Nothing is stored until you press capture.";
      $("camWarn").classList.add("is-live");
    } catch (err) {
      $("camWarn").textContent =
        "This device refused the camera. Check the browser's site permissions.";
      $("camWarn").classList.add("is-live");
    }
  }

  function stopBrowserCamera() {
    if (stream) {
      stream.getTracks().forEach((track) => track.stop());
      stream = null;
    }
    $("camVideoEl").srcObject = null;
    $("camPreviewCard").style.display = "none";
    $("camWarn").classList.remove("is-live");
    $("camWarn").textContent = "Preview stopped.";
  }

  async function snapFrame() {
    const video = $("camVideoEl");
    if (!video || !video.videoWidth) {
      $("camWarn").textContent = "No preview to capture yet.";
      return;
    }

    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext("2d").drawImage(video, 0, 0);

    const dataUrl = canvas.toDataURL("image/jpeg", 0.88);

    try {
      const result = await api("/api/camera/upload", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ image: dataUrl, kind: "photo" }),
      });
      $("camWarn").textContent = result.message || "";
      $("camWarn").classList.remove("is-live");
      refreshStatus();
      loadGallery();
    } catch (err) {
      $("camWarn").textContent = err.message;
      $("camWarn").classList.add("is-live");
    }
  }

  // -- gallery -----------------------------------------------------------

  async function loadGallery() {
    try {
      const data = await api("/api/camera/gallery");
      const rows = data.captures || [];

      if (!rows.length) {
        $("camGallery").innerHTML =
          `<p class="cam-empty">Nothing captured yet. Say "take a photo" or use the buttons above.</p>`;
        return;
      }

      $("camGallery").innerHTML = rows
        .map((row) => {
          const when = String(row.at || "").replace("T", " ").slice(5, 16);
          const kb = Math.round((row.size || 0) / 1024);
          if (row.kind === "video") {
            return `
              <div class="cam-thumb">
                <div style="display:flex;align-items:center;justify-content:center;height:100%;color:var(--muted);font-size:12px">video</div>
                <div class="cam-thumb-meta"><span>${esc(when)}</span><span>${kb} KB</span></div>
              </div>`;
          }
          return `
            <div class="cam-thumb">
              <img src="/api/camera/file/${encodeURIComponent(row.name)}" alt="capture" loading="lazy">
              <div class="cam-thumb-meta"><span>${esc(when)}</span><span>${kb} KB</span></div>
            </div>`;
        })
        .join("");
    } catch (err) {
      $("camGallery").innerHTML = `<p class="cam-empty">${esc(err.message)}</p>`;
    }
  }

  // -- wiring ------------------------------------------------------------

  async function toggleEnabled(event) {
    try {
      await api("/api/camera/enable", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ enabled: event.target.checked }),
      });
      if (!event.target.checked) stopBrowserCamera();
      refreshStatus();
    } catch (err) {
      $("camWarn").textContent = err.message;
    }
  }

  function init() {
    if (started) return;
    started = true;

    $("camPhoto").addEventListener("click", () => capture("photo"));
    $("camVideo").addEventListener("click", () => capture("video"));
    $("camBrowser").addEventListener("click", startBrowserCamera);
    $("camSnap").addEventListener("click", snapFrame);
    $("camStop").addEventListener("click", stopBrowserCamera);
    $("camEnabled").addEventListener("change", toggleEnabled);

    refreshStatus();
    loadGallery();
  }

  window.HarmonyCamera = { init, refresh: refreshStatus };
})();
