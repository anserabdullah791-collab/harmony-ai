/* Packs — teacher, management, design, construction playbooks. */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const esc = (v) => String(v ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;")
    .replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  let started = false;

  async function api(path, options) {
    const r = await fetch(path, options);
    const body = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(body.detail || body.message || ("HTTP " + r.status));
    return body;
  }

  async function load() {
    try {
      const d = await api("/api/packs");
      $("packList").innerHTML = (d.packs || []).map((p) => `
        <div class="pack-card" data-pack="${esc(p.name)}">
          <div class="pack-name">${esc(p.name)}</div>
          <div class="pack-desc">${esc(p.description)}</div>
          <div class="pack-meta">${p.phases} phases: ${p.phase_names.map(esc).join(" · ")}</div>
        </div>`).join("");

      $("packList").querySelectorAll(".pack-card").forEach((c) => {
        c.addEventListener("click", () => {
          $("packName").value = c.dataset.pack;
          $("packGoal").focus();
        });
      });
    } catch (e) { $("packList").innerHTML = `<p class="cam-empty">${esc(e.message)}</p>`; }
  }

  async function build() {
    const pack = $("packName").value.trim();
    const goal = $("packGoal").value.trim();
    const weeks = Number($("packWeeks").value) || 12;
    if (!pack || !goal) { $("packMsg").textContent = "Pick a pack and describe the goal."; return; }

    $("packMsg").textContent = "Planning…";
    try {
      const d = await api("/api/packs/plan", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pack, goal, weeks }),
      });
      $("packMsg").textContent = d.summary || "";
      $("packOut").style.display = "";
      $("packOut").textContent = d.text || "";
    } catch (e) { $("packMsg").textContent = esc(e.message); }
  }

  function init() {
    if (started) return;
    started = true;
    $("packBuild").addEventListener("click", build);
    load();
  }

  window.HarmonyPacks = { init, refresh: load };
})();
