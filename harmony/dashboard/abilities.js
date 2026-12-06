/* Abilities — read the code, edit it, install a new one. */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const esc = (v) => String(v ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;")
    .replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  let started = false;
  let current = null;

  async function api(path, options) {
    const r = await fetch(path, options);
    const body = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(body.detail || body.message || ("HTTP " + r.status));
    return body;
  }

  async function load() {
    try {
      const d = await api("/api/abilities");
      const rows = d.abilities || [];
      $("abList").innerHTML = rows.length
        ? rows.map((a) => `
          <div class="ab-card ${a.ok ? "" : "ab-broken"}" data-name="${esc(a.name)}">
            <div class="ab-head">
              <span class="ab-name">${esc(a.name)}</span>
              <span class="sev sev-${a.risk === "high" ? "high" : a.risk === "medium" ? "med" : "low"}">${esc(a.risk)}</span>
            </div>
            <div class="ab-desc">${esc(a.description || a.error || "No description")}</div>
            <div class="ab-trig">${(a.triggers || []).map((t) => `<code>${esc(t)}</code>`).join(" ")}</div>
            <div class="ab-actions">
              <button class="btn ghost" data-act="source" data-name="${esc(a.name)}">Code</button>
              <button class="btn ghost" data-act="toggle" data-name="${esc(a.name)}">On/off</button>
              <button class="btn ghost" data-act="delete" data-name="${esc(a.name)}">Delete</button>
            </div>
          </div>`).join("")
        : `<p class="cam-empty">No abilities yet. Describe one below and I'll write it.</p>`;

      $("abList").querySelectorAll("button[data-act]").forEach((b) => {
        b.addEventListener("click", () => act(b.dataset.act, b.dataset.name));
      });
    } catch (e) { $("abList").innerHTML = `<p class="cam-empty">${esc(e.message)}</p>`; }
  }

  async function act(kind, name) {
    if (kind === "source") return openSource(name);
    if (kind === "toggle") {
      await api(`/api/abilities/${encodeURIComponent(name)}/disable`, { method: "POST" });
      return load();
    }
    if (kind === "delete") {
      if (!confirm(`Delete ${name}?`)) return;
      await api(`/api/abilities/${encodeURIComponent(name)}`, { method: "DELETE" });
      return load();
    }
  }

  async function openSource(name) {
    try {
      const d = await api(`/api/abilities/${encodeURIComponent(name)}/source`);
      current = name;
      $("abEditor").style.display = "";
      $("abEditorName").textContent = name;
      $("abCode").value = d.code;
      $("abMsg").textContent = "";
    } catch (e) { $("abMsg").textContent = esc(e.message); }
  }

  async function save() {
    if (!current) return;
    $("abMsg").textContent = "Saving…";
    try {
      const d = await api(`/api/abilities/${encodeURIComponent(current)}/source`, {
        method: "PUT", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code: $("abCode").value }),
      });
      $("abMsg").textContent = d.message || "Saved.";
      load();
    } catch (e) { $("abMsg").textContent = esc(e.message); }
  }

  async function draft() {
    const description = $("abDesc").value.trim();
    if (!description) return;
    $("abDraftMsg").textContent = "Writing…";
    try {
      const d = await api("/api/abilities/draft", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ description }),
      });
      $("abPreview").style.display = "";
      $("abPreviewName").textContent = d.name;
      $("abPreviewNote").textContent = d.note || "";
      $("abPreviewCode").value = d.code;
      $("abDraftMsg").textContent = "";
      $("abInstall").onclick = () => install(d.name);
    } catch (e) { $("abDraftMsg").textContent = esc(e.message); }
  }

  async function install(name) {
    $("abDraftMsg").textContent = "Installing…";
    try {
      const d = await api("/api/abilities/install", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, code: $("abPreviewCode").value }),
      });
      $("abDraftMsg").textContent = d.message || "Installed.";
      $("abPreview").style.display = "none";
      $("abDesc").value = "";
      load();
    } catch (e) { $("abDraftMsg").textContent = esc(e.message); }
  }

  function init() {
    if (started) return;
    started = true;
    $("abDraft").addEventListener("click", draft);
    $("abSave").addEventListener("click", save);
    $("abClose").addEventListener("click", () => { $("abEditor").style.display = "none"; });
    load();
  }

  window.HarmonyAbilities = { init, refresh: load };
})();
