/*
 * Apps — connecting Harmony to Gmail, Calendar, Instagram and the rest.
 *
 * The page refuses to pretend. A card shows "Connected" only when a token
 * exists, "Needs setup" when the app registration is missing, and "Not wired"
 * when the endpoints are catalogued but the actions are not written yet.
 */

(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);

  const state = { apps: [], data: null };

  function escapeHtml(text) {
    return String(text === undefined || text === null ? "" : text).replace(
      /[&<>"']/g,
      (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])
    );
  }

  async function api(path, options) {
    const init = { headers: { "Content-Type": "application/json" }, ...(options || {}) };
    const response = window.HarmonyLink
      ? await window.HarmonyLink.request(path, init, { attempts: 2, timeout: 20000 })
      : await fetch(path, init);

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

  // ── rendering ──────────────────────────────────────────────────────────

  function badgeFor(app) {
    if (app.connected) return { cls: "live", text: app.expired ? "expired" : "connected" };
    if (!app.wired) return { cls: "todo", text: "not wired" };
    if (app.needs_credentials) return { cls: "setup", text: "needs setup" };
    return { cls: "todo", text: "ready" };
  }

  function appCard(app) {
    const badge = badgeFor(app);
    const card = document.createElement("div");
    card.className =
      "app-card" + (app.connected ? " on" : "") + (badge.cls === "setup" ? " warn" : "");

    const actions = (app.actions || []).slice(0, 6).join(" · ");

    card.innerHTML = `
      <div class="app-head">
        <span class="app-name">${escapeHtml(app.name)}</span>
        <span class="app-badge ${badge.cls}">${badge.text}</span>
      </div>
      <div class="app-blurb">${escapeHtml(app.blurb)}</div>
      ${actions ? `<div class="app-actions">${escapeHtml(actions)}</div>` : ""}
      ${app.account ? `<div class="app-actions">as ${escapeHtml(app.account)}</div>` : ""}
      <div class="app-buttons"></div>
    `;

    const buttons = card.querySelector(".app-buttons");

    if (app.connected) {
      const test = document.createElement("button");
      test.className = "app-btn";
      test.textContent = "Test";
      test.addEventListener("click", () => testApp(app, test));
      buttons.appendChild(test);

      const off = document.createElement("button");
      off.className = "app-btn danger";
      off.textContent = "Disconnect";
      off.addEventListener("click", () => disconnectApp(app));
      buttons.appendChild(off);
    } else if (!app.wired) {
      const note = document.createElement("span");
      note.className = "app-actions";
      note.textContent = "Endpoints saved, actions not written.";
      buttons.appendChild(note);
    } else if (app.auth === "token") {
      const input = document.createElement("input");
      input.type = "password";
      input.placeholder = app.token_field || "Token";
      input.style.cssText =
        "flex:1;min-width:100px;padding:5px 9px;border-radius:7px;font-size:11px;" +
        "border:1px solid rgba(255,255,255,0.13);background:rgba(255,255,255,0.05);color:inherit;";
      buttons.appendChild(input);

      const save = document.createElement("button");
      save.className = "app-btn primary";
      save.textContent = "Save";
      save.addEventListener("click", () => saveToken(app, input.value, save));
      buttons.appendChild(save);
    } else if (app.needs_credentials) {
      const hint = document.createElement("span");
      hint.className = "app-actions";
      hint.textContent = "Add your app registration above first.";
      buttons.appendChild(hint);

      if (app.console) {
        const link = document.createElement("a");
        link.className = "app-btn";
        link.href = app.console;
        link.target = "_blank";
        link.rel = "noreferrer";
        link.textContent = "Console";
        buttons.appendChild(link);
      }
    } else {
      const connect = document.createElement("button");
      connect.className = "app-btn primary";
      connect.textContent = "Connect";
      connect.addEventListener("click", () => connectApp(app, connect));
      buttons.appendChild(connect);
    }

    if (app.setup) card.title = app.setup;
    return card;
  }

  function render(data) {
    state.data = data;
    state.apps = data.apps || [];

    const summary = $("appSummary");
    if (summary) {
      const connected = state.apps.filter((app) => app.connected).length;
      summary.innerHTML = [
        ["connected", connected],
        ["available", data.summary.total],
        ["wired", data.summary.wired],
        ["categories", data.summary.categories],
      ]
        .map(
          ([label, value]) =>
            `<div class="stat-tile"><div class="stat-num">${value}</div><div class="stat-label">${label}</div></div>`
        )
        .join("");
    }

    const note = $("appNote");
    if (note) {
      note.textContent =
        `Tokens are stored in ${data.token_storage}. ` +
        `Redirect URI for every provider: ${data.redirect_uri}`;
    }

    const redirect = $("redirectHint");
    if (redirect) {
      redirect.textContent = `Use this exact redirect URI in each console: ${data.redirect_uri}`;
    }

    const googleState = $("googleState");
    if (googleState) {
      googleState.textContent = data.credentials.google ? "saved" : "not saved";
    }
    const msState = $("msState");
    if (msState) {
      msState.textContent = data.credentials.microsoft ? "saved" : "not saved";
    }

    const connectedGrid = $("connectedGrid");
    const connected = state.apps.filter((app) => app.connected);
    if (connectedGrid) {
      connectedGrid.innerHTML = "";
      if (!connected.length) {
        connectedGrid.innerHTML = '<p class="muted">None yet. Connect one below.</p>';
      } else {
        connected.forEach((app) => connectedGrid.appendChild(appCard(app)));
      }
    }

    const categories = $("appCategories");
    if (categories) {
      categories.innerHTML = "";
      const groups = {};
      state.apps.forEach((app) => {
        groups[app.category] = groups[app.category] || [];
        groups[app.category].push(app);
      });

      Object.keys(groups).forEach((category) => {
        const head = document.createElement("div");
        head.className = "app-cat-head";
        head.textContent = category;
        categories.appendChild(head);

        const grid = document.createElement("div");
        grid.className = "app-grid";
        groups[category].forEach((app) => grid.appendChild(appCard(app)));
        categories.appendChild(grid);
      });
    }
  }

  // ── actions ────────────────────────────────────────────────────────────

  async function load() {
    try {
      const data = await api("/api/connections");
      render(data);
    } catch (error) {
      const target = $("appSummary");
      if (target) target.innerHTML = `<p class="muted">${escapeHtml(error.message)}</p>`;
    }
  }

  async function connectApp(app, button) {
    button.disabled = true;
    button.textContent = "Opening…";
    try {
      const result = await api(`/api/connections/${app.id}/start`, { method: "POST" });
      window.open(result.url, "_blank", "noopener");
      button.textContent = "Finish in the new tab";
      if (window.toast) window.toast(`Log in to ${app.name} in the new tab.`);
    } catch (error) {
      button.disabled = false;
      button.textContent = "Connect";
      if (window.toast) window.toast(error.message);
    }
  }

  async function saveToken(app, token, button) {
    if (!token || !token.trim()) {
      if (window.toast) window.toast("Paste the token first.");
      return;
    }
    button.disabled = true;
    try {
      await api(`/api/connections/${app.id}/token`, {
        method: "POST",
        body: JSON.stringify({ token }),
      });
      if (window.toast) window.toast(`${app.name} saved.`);
      load();
    } catch (error) {
      button.disabled = false;
      if (window.toast) window.toast(error.message);
    }
  }

  async function disconnectApp(app) {
    try {
      await api(`/api/connections/${app.id}/disconnect`, { method: "POST" });
      if (window.toast) window.toast(`${app.name} disconnected.`);
      load();
    } catch (error) {
      if (window.toast) window.toast(error.message);
    }
  }

  async function testApp(app, button) {
    button.disabled = true;
    button.textContent = "Testing…";
    try {
      const result = await api(`/api/connections/${app.id}/test`, { method: "POST" });
      button.disabled = false;
      button.textContent = "Test";
      if (result.ok) {
        const sample = JSON.stringify(result.sample || {}).slice(0, 110);
        if (window.toast) window.toast(`${app.name} works. ${sample}`);
      } else {
        if (window.toast) window.toast(`${app.name}: ${result.reason}`);
      }
    } catch (error) {
      button.disabled = false;
      button.textContent = "Test";
      if (window.toast) window.toast(error.message);
    }
  }

  async function saveCredentials(group, button) {
    const idInput = group === "google" ? $("googleId") : $("msId");
    const secretInput = group === "google" ? $("googleSecret") : $("msSecret");

    const clientId = idInput ? idInput.value.trim() : "";
    const secret = secretInput ? secretInput.value.trim() : "";

    if (!clientId) {
      if (window.toast) window.toast("Client ID is required.");
      return;
    }

    button.disabled = true;
    try {
      await api("/api/connections/credentials", {
        method: "POST",
        body: JSON.stringify({ group, client_id: clientId, client_secret: secret }),
      });
      if (secretInput) secretInput.value = "";
      if (window.toast) window.toast(`${group} credentials saved.`);
      load();
    } catch (error) {
      if (window.toast) window.toast(error.message);
    } finally {
      button.disabled = false;
    }
  }

  function wire() {
    document.querySelectorAll(".cred-box button[data-group]").forEach((button) => {
      button.addEventListener("click", () =>
        saveCredentials(button.dataset.group, button)
      );
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", wire);
  } else {
    wire();
  }

  window.HarmonyApps = { load };
})();
