/* Vault — encrypted projects. The passphrase is typed, never spoken. */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const esc = (v) => String(v ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;")
    .replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  let started = false;
  let openProject = null;

  async function api(path, options) {
    const r = await fetch(path, options);
    const body = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(body.detail || body.message || ("HTTP " + r.status));
    return body;
  }

  async function load() {
    try {
      const st = await api("/api/vault/status");
      $("vaultState").textContent = !st.initialised
        ? "No vault yet"
        : st.unlocked ? "Unlocked" : "Locked";
      $("vaultState").className = "cam-state " + (st.unlocked ? "on" : "off");

      $("vaultSetup").style.display = st.initialised ? "none" : "";
      $("vaultGate").style.display = (st.initialised && !st.unlocked) ? "" : "none";
      $("vaultBody").style.display = st.unlocked ? "" : "none";
      $("vaultLock").style.display = st.unlocked ? "" : "none";

      if (st.factors) {
        $("vaultFactors").innerHTML =
          `<div class="vf-row"><span>Voice</span><b class="vf-ok">on</b></div>
           <div class="vf-row"><span>Passphrase</span><b class="vf-ok">on</b></div>
           <div class="vf-row"><span>Touch ID</span><b class="vf-no">${esc(st.factors.touch_id)}</b></div>
           <div class="vf-row"><span>Iris</span><b class="vf-no">${esc(st.factors.iris)}</b></div>`;
      }
      if (st.unlocked) await listProjects();
    } catch (e) { $("vaultState").textContent = esc(e.message); }
  }

  async function listProjects() {
    const d = await api("/api/vault/projects");
    const rows = d.projects || [];
    $("vaultProjects").innerHTML = rows.length
      ? rows.map((p) => `
        <div class="vault-card" data-id="${esc(p.id)}">
          <div class="vault-title">${esc(p.title)}</div>
          <div class="vault-sub">${p.entries} entries · ${esc((p.updated_at || "").slice(0, 10))}</div>
          <div class="ab-actions">
            <button class="btn ghost" data-open="${esc(p.id)}">Open</button>
            <button class="btn ghost" data-del="${esc(p.id)}">Delete</button>
          </div>
        </div>`).join("")
      : `<p class="cam-empty">Empty. Create a project below.</p>`;

    $("vaultProjects").querySelectorAll("button[data-open]").forEach((b) =>
      b.addEventListener("click", () => openEntry(b.dataset.open)));
    $("vaultProjects").querySelectorAll("button[data-del]").forEach((b) =>
      b.addEventListener("click", () => removeProject(b.dataset.del)));
  }

  async function openEntry(id) {
    openProject = id;
    const d = await api(`/api/vault/projects/${encodeURIComponent(id)}/entries`);
    $("vaultEditor").style.display = "";
    $("vaultEditorName").textContent = id;
    $("vaultEntryName").value = "";
    $("vaultEntryBody").value = "";
    $("vaultEntryList").innerHTML = (d.entries || []).length
      ? d.entries.map((n) => `<button class="btn ghost" data-name="${esc(n)}">${esc(n)}</button>`).join("")
      : `<span class="cam-note">Nothing saved in it yet.</span>`;
    $("vaultEntryList").querySelectorAll("button[data-name]").forEach((b) =>
      b.addEventListener("click", () => readEntry(b.dataset.name)));
  }

  async function readEntry(name) {
    const d = await api(`/api/vault/projects/${encodeURIComponent(openProject)}/entries?name=${encodeURIComponent(name)}`);
    $("vaultEntryName").value = name;
    $("vaultEntryBody").value = d.content || "";
  }

  async function saveEntry() {
    const name = $("vaultEntryName").value.trim();
    if (!name) { $("vaultMsg").textContent = "Name the entry first."; return; }
    try {
      await api(`/api/vault/projects/${encodeURIComponent(openProject)}/entries`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, content: $("vaultEntryBody").value }),
      });
      $("vaultMsg").textContent = "Sealed.";
      openEntry(openProject);
    } catch (e) { $("vaultMsg").textContent = esc(e.message); }
  }

  async function removeProject(id) {
    if (!confirm("Delete this project and everything in it? This cannot be undone.")) return;
    await api(`/api/vault/projects/${encodeURIComponent(id)}`, { method: "DELETE" });
    load();
  }

  async function createVault() {
    const p = $("vaultNewPass").value;
    if (p.length < 8) { $("vaultSetupMsg").textContent = "At least eight characters."; return; }
    try {
      await api("/api/vault/create", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ passphrase: p }),
      });
      $("vaultNewPass").value = "";
      load();
    } catch (e) { $("vaultSetupMsg").textContent = esc(e.message); }
  }

  async function unlock() {
    try {
      await api("/api/vault/unlock", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ passphrase: $("vaultPass").value }),
      });
      $("vaultPass").value = "";
      $("vaultGateMsg").textContent = "";
      load();
    } catch (e) { $("vaultGateMsg").textContent = esc(e.message); }
  }

  async function lock() {
    await api("/api/vault/lock", { method: "POST" });
    $("vaultEditor").style.display = "none";
    load();
  }

  async function newProject() {
    const title = $("vaultNewTitle").value.trim();
    if (!title) return;
    try {
      await api("/api/vault/projects", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title }),
      });
      $("vaultNewTitle").value = "";
      listProjects();
    } catch (e) { $("vaultMsg").textContent = esc(e.message); }
  }

  function init() {
    if (started) return;
    started = true;
    $("vaultMake").addEventListener("click", createVault);
    $("vaultUnlockBtn").addEventListener("click", unlock);
    $("vaultPass").addEventListener("keydown", (e) => { if (e.key === "Enter") unlock(); });
    $("vaultLock").addEventListener("click", lock);
    $("vaultNewBtn").addEventListener("click", newProject);
    $("vaultSaveEntry").addEventListener("click", saveEntry);
    load();
  }

  window.HarmonyVault = { init, refresh: load };
})();
