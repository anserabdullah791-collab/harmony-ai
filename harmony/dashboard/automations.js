/* Automations — alarms she actually keeps. */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const esc = (v) => String(v ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;")
    .replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  let started = false;
  let ringing = null;

  async function api(path, options) {
    const r = await fetch(path, options);
    const body = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(body.detail || body.message || ("HTTP " + r.status));
    return body;
  }

  function pretty(iso) {
    if (!iso) return "not scheduled";
    const d = new Date(iso);
    if (isNaN(d)) return iso;
    return d.toLocaleString(undefined, {
      weekday: "short", day: "numeric", month: "short",
      hour: "2-digit", minute: "2-digit",
    });
  }

  async function load() {
    try {
      const d = await api("/api/automations");
      const rows = d.automations || [];
      const st = d.status || {};

      $("autoState").textContent = st.running
        ? `Watching · ${st.ticks || 0} ticks · ${st.fired || 0} rung`
        : "Not watching the clock";
      $("autoNext").textContent = st.next_label
        ? `Next: ${st.next_label} at ${pretty(st.next)}`
        : "Nothing scheduled";

      $("autoList").innerHTML = rows.length
        ? rows.map((a) => `
          <div class="auto-row ${a.enabled ? "" : "auto-off"}">
            <div class="auto-time">${esc(a.at)}</div>
            <div class="auto-main">
              <div class="auto-label">${esc(a.label)}</div>
              <div class="auto-sub">${esc(a.days_label)} · next ${esc(pretty(a.next_fire))}
                ${a.fire_count ? " · rung " + a.fire_count + "x" : ""}</div>
            </div>
            <div class="auto-actions">
              <button class="btn ghost" data-act="toggle" data-id="${esc(a.id)}">${a.enabled ? "Off" : "On"}</button>
              <button class="btn ghost" data-act="delete" data-id="${esc(a.id)}">Delete</button>
            </div>
          </div>`).join("")
        : `<p class="cam-empty">No alarms yet. Say "wake me at six" or add one below.</p>`;

      $("autoList").querySelectorAll("button[data-act]").forEach((b) => {
        b.addEventListener("click", () => act(b.dataset.act, b.dataset.id));
      });

      $("autoCap").textContent = st.capability || "";
    } catch (e) { $("autoState").textContent = esc(e.message); }
  }

  async function act(kind, id) {
    try {
      if (kind === "delete") await api(`/api/automations/${id}`, { method: "DELETE" });
      else await api(`/api/automations/${id}/disable`, { method: "POST" });
      load();
    } catch (e) { $("autoState").textContent = esc(e.message); }
  }

  async function create() {
    const label = $("autoLabel").value.trim() || "Alarm";
    const at = $("autoAt").value;
    if (!at) { $("autoMsg").textContent = "Pick a time."; return; }
    const days = [...$("autoDays").querySelectorAll("input:checked")]
      .map((i) => Number(i.value));

    $("autoMsg").textContent = "Setting…";
    try {
      await api("/api/automations", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ label, at, days }),
      });
      $("autoMsg").textContent = "Set.";
      $("autoLabel").value = "";
      load();
    } catch (e) { $("autoMsg").textContent = esc(e.message); }
  }

  function ring(a) {
    ringing = a;
    $("autoRing").style.display = "";
    $("autoRingText").textContent = a.label;
    try {
      const say = new SpeechSynthesisUtterance(
        a.message && a.message !== a.label ? `${a.label}. ${a.message}` : a.label);
      say.rate = 0.95;
      window.speechSynthesis.speak(say);
    } catch (e) { /* speech is a bonus, the banner is the alarm */ }
    document.title = "⏰ " + a.label;
  }

  function silence() {
    $("autoRing").style.display = "none";
    document.title = "Harmony";
    try { window.speechSynthesis.cancel(); } catch (e) {}
    ringing = null;
  }

  function init() {
    if (started) return;
    started = true;
    $("autoAdd").addEventListener("click", create);
    $("autoSilence").addEventListener("click", silence);
    $("autoRefresh").addEventListener("click", load);
    load();
    setInterval(load, 30000);
  }

  window.HarmonyAutomations = { init, ring, refresh: load };
})();
