/* Sentinel — early warning, with its limits shown rather than hidden. */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const esc = (v) => String(v ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;")
    .replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  let started = false;

  async function api(path, options) {
    const r = await fetch(path, options);
    if (!r.ok) throw new Error("HTTP " + r.status);
    return r.json();
  }

  function chip(sev) {
    const map = { critical: "crit", high: "high", medium: "med", low: "low" };
    return `<span class="sev sev-${map[sev] || "low"}">${esc(sev)}</span>`;
  }

  async function loadStatus() {
    try {
      const d = await api("/api/sentinel/status");
      const p = d.pulse || {};
      $("senState").textContent = p.running
        ? `Watching · ${p.checks || 0} checks · ${p.raised || 0} raised`
        : "Not watching";
      $("senLast").textContent = p.last_check
        ? `Last check ${p.last_check.replace("T", " ")} (${p.last_duration}s)`
        : "No check yet";
    } catch (e) { $("senState").textContent = "Status unavailable"; }
  }

  async function loadQuakes() {
    try {
      const d = await api("/api/sentinel/quakes");
      const rows = d.quakes || [];
      if (!rows.length) {
        $("senQuakes").innerHTML = `<p class="cam-empty">Nothing above magnitude 4 within 800 km in the last day.</p>`;
        return;
      }
      $("senQuakes").innerHTML = rows.map((q) => `
        <div class="sen-row">
          ${chip(q.likely_felt ? "medium" : "low")}
          <div class="sen-main">
            <div class="sen-title">M${q.magnitude} · ${Math.round(q.distance_km)} km ${esc(q.direction)}</div>
            <div class="sen-sub">${esc(q.place)} · ${Math.round(q.depth_km)} km deep ·
              ${q.already_passed ? "shaking has passed" : Math.round(q.seconds_of_warning) + "s of warning left"} ·
              intensity ≈ ${q.intensity_estimate}</div>
          </div>
        </div>`).join("");
    } catch (e) { $("senQuakes").innerHTML = `<p class="cam-empty">${esc(e.message)}</p>`; }
  }

  async function loadCyber() {
    try {
      const d = await api("/api/sentinel/cyber");
      const rows = d.newest || [];
      const local = d.local || {};
      $("senCyberMeta").textContent =
        `${rows.length} exploited in the last 14 days · ${local.blocked || 0} blocked on this Mac`;
      $("senCyber").innerHTML = rows.slice(0, 8).map((r) => `
        <div class="sen-row">
          ${chip(r.ransomware ? "high" : "medium")}
          <div class="sen-main">
            <div class="sen-title">${esc(r.cve)} · ${esc(r.vendor)} ${esc(r.product)}</div>
            <div class="sen-sub">${esc(r.name)} · added ${esc(r.added)}</div>
          </div>
        </div>`).join("") || `<p class="cam-empty">Nothing listed.</p>`;
    } catch (e) { $("senCyber").innerHTML = `<p class="cam-empty">${esc(e.message)}</p>`; }
  }

  async function loadArea() {
    try {
      const d = await api("/api/sentinel/area");
      const air = d.aircraft || {};
      const dis = d.disasters || {};
      const rep = d.reported || {};
      $("senAreaMeta").textContent =
        `${air.count || 0} aircraft · ${dis.count || 0} disaster alerts · ` +
        `${(rep.missile_reported || []).length + (rep.conflict_reported || []).length} security reports`;
    } catch (e) { $("senAreaMeta").textContent = esc(e.message); }
  }

  async function loadAlerts() {
    try {
      const d = await api("/api/sentinel/alerts");
      const rows = d.alerts || [];
      $("senAlerts").innerHTML = rows.length
        ? rows.map((a) => `
          <div class="sen-row">
            ${chip(a.severity)}
            <div class="sen-main">
              <div class="sen-title">${esc(a.title)}</div>
              <div class="sen-sub">${esc(a.spoken)}</div>
            </div>
          </div>`).join("")
        : `<p class="cam-empty">Nothing has been worth warning you about yet.</p>`;
    } catch (e) { $("senAlerts").innerHTML = `<p class="cam-empty">${esc(e.message)}</p>`; }
  }

  async function check() {
    $("senState").textContent = "Checking…";
    try {
      const d = await api("/api/sentinel/check", { method: "POST" });
      $("senState").textContent = d.raised.length
        ? `${d.raised.length} new warning${d.raised.length === 1 ? "" : "s"}`
        : "Checked. Nothing new.";
      loadAlerts(); loadStatus();
    } catch (e) { $("senState").textContent = esc(e.message); }
  }

  async function toggle() {
    const running = ($("senState").textContent || "").startsWith("Watching");
    try {
      await api(running ? "/api/sentinel/stop" : "/api/sentinel/start", { method: "POST" });
      loadStatus();
    } catch (e) { $("senState").textContent = esc(e.message); }
  }

  function init() {
    if (started) return;
    started = true;
    $("senCheck").addEventListener("click", check);
    $("senToggle").addEventListener("click", toggle);
    loadStatus(); loadQuakes(); loadCyber(); loadArea(); loadAlerts();
  }

  window.HarmonySentinel = { init, refresh: loadStatus };
})();
