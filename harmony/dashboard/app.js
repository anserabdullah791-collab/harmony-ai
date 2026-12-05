/* Harmony AI — dashboard controller
   Voice capture, live socket, settings, skills, memory and audit. */

(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);

  const state = {
    listening: false,
    recognition: null,
    speaking: false,
    awake: true,
    voiceOnly: true,
    trust: false,
    pending: null,
    ws: null,
    reconnectTimer: null,
    voices: [],
  };

  // ── Utilities ──────────────────────────────────────────
  function toast(text, ms = 2400) {
    const el = $("toast");
    el.textContent = text;
    el.classList.add("show");
    clearTimeout(el._t);
    el._t = setTimeout(() => el.classList.remove("show"), ms);
  }

  async function api(path, options = {}) {
    const res = await fetch(path, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
    if (!res.ok) {
      let detail = res.statusText;
      try {
        const body = await res.json();
        detail = body.detail || detail;
      } catch (_) {}
      throw new Error(detail);
    }
    return res.json();
  }

  // ── Log rendering ──────────────────────────────────────
  function addMessage(kind, text, meta = {}) {
    const log = $("log");
    const wrap = document.createElement("div");
    wrap.className = `msg ${kind}`;

    const who = document.createElement("div");
    who.className = "who";
    who.textContent =
      kind === "user" ? "You" : kind === "harmony" ? "Harmony" : "System";

    const body = document.createElement("div");
    body.className = "body";

    if (kind === "harmony" && meta.skill) {
      const tag = document.createElement("span");
      tag.className = "skill-tag";
      tag.textContent = meta.skill.replace(/_/g, " ");
      body.appendChild(tag);
      body.appendChild(document.createElement("br"));
    }

    body.appendChild(document.createTextNode(text));

    wrap.appendChild(who);
    wrap.appendChild(body);
    log.appendChild(wrap);
    log.scrollTop = log.scrollHeight;
  }

  function addUser(text) {
    addMessage("user", text);
  }

  function addHarmony(text, skill) {
    addMessage("harmony", text, { skill });
  }

  function addSystem(text) {
    addMessage("system", text);
  }

  // ── Browser speech output (fallback when macOS `say` is absent) ──
  function speakInBrowser(text) {
    if (!window.speechSynthesis || !text) return;
    try {
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(text.slice(0, 900));
      utter.rate = 1.02;
      utter.pitch = 1.0;
      const preferred = state.voices.find((v) =>
        v.name.toLowerCase().includes("samantha")
      );
      if (preferred) utter.voice = preferred;
      utter.onstart = () => (state.speaking = true);
      utter.onend = () => (state.speaking = false);
      window.speechSynthesis.speak(utter);
    } catch (_) {}
  }

  function loadBrowserVoices() {
    if (!window.speechSynthesis) return;
    state.voices = window.speechSynthesis.getVoices() || [];
  }

  if (window.speechSynthesis) {
    loadBrowserVoices();
    window.speechSynthesis.onvoiceschanged = loadBrowserVoices;
  }

  // ── Command dispatch ───────────────────────────────────
  async function sendCommand(text) {
    if (!text || !text.trim()) return;

    addUser(text.trim());
    setVoiceState("Thinking…");

    try {
      const result = await api("/api/command", {
        method: "POST",
        body: JSON.stringify({ text: text.trim(), channel: "voice" }),
      });

      if (result.spoken) addHarmony(result.spoken, result.skill);

      if (!result.os_voice_used && result.spoken) {
        speakInBrowser(result.spoken);
      }

      if (result.skill === "") {
        // conversational reply
      }

      await refreshPending();
    } catch (err) {
      addMessage("error", `Could not reach Harmony: ${err.message}`);
    } finally {
      setVoiceState(
        state.listening ? "Listening…" : "Tap the mic to start listening"
      );
    }
  }

  // ── Speech recognition ─────────────────────────────────
  function initRecognition() {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;

    if (!SR) {
      $("voiceState").textContent = "This browser has no speech recognition";
      $("voiceHint").textContent =
        "Use Chrome or Safari on your Mac to talk to Harmony";
      return null;
    }

    const rec = new SR();
    rec.continuous = true;
    rec.interimResults = true;
    rec.lang = "en-US";

    let finalBuffer = "";

    rec.onstart = () => {
      state.listening = true;
      $("btnMic").classList.add("listening");
      setVoiceState("Listening…");
      $("voiceHint").textContent = "Speak now — I'm with you";
    };

    rec.onresult = (event) => {
      let interim = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const chunk = event.results[i][0].transcript;
        if (event.results[i].isFinal) {
          finalBuffer += chunk + " ";
        } else {
          interim += chunk;
        }
      }

      if (interim) setVoiceState(`Hearing: ${interim.slice(-60)}`);

      if (finalBuffer.trim().length > 1) {
        const text = finalBuffer.trim();
        finalBuffer = "";
        sendCommand(text);
      }
    };

    rec.onerror = (event) => {
      if (event.error === "not-allowed") {
        setVoiceState("Microphone blocked");
        $("voiceHint").textContent =
          "Allow microphone access in your browser settings";
        state.listening = false;
        $("btnMic").classList.remove("listening");
        return;
      }
      if (event.error === "no-speech") return;
      if (event.error === "aborted") return;
      setVoiceState(`Mic error: ${event.error}`);
    };

    rec.onend = () => {
      if (state.listening) {
        // continuous mode dropped — restart quietly
        try {
          rec.start();
        } catch (_) {}
      } else {
        $("btnMic").classList.remove("listening");
        setVoiceState("Tap the mic to start listening");
        $("voiceHint").textContent = "Harmony listens for your voice only";
      }
    };

    return rec;
  }

  function setVoiceState(text) {
    $("voiceState").textContent = text;
  }

  function toggleListening() {
    if (!state.recognition) {
      toast("Speech recognition is not available in this browser");
      return;
    }

    if (state.listening) {
      state.listening = false;
      try {
        state.recognition.stop();
      } catch (_) {}
      $("btnMic").classList.remove("listening");
      setVoiceState("Microphone off");
      $("voiceHint").textContent = "Tap the mic when you want to talk";
    } else {
      state.listening = true;
      try {
        state.recognition.start();
      } catch (_) {}
    }
  }

  // ── WebSocket ──────────────────────────────────────────
  function connectSocket() {
    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${proto}//${location.host}/ws`);
    state.ws = ws;

    ws.onopen = () => {
      $("connDot").className = "dot on";
      $("connText").textContent = "Connected";
      clearTimeout(state.reconnectTimer);
    };

    ws.onmessage = (event) => {
      let msg;
      try {
        msg = JSON.parse(event.data);
      } catch (_) {
        return;
      }

      if (msg.event === "hello") {
        if (msg.identity) {
          $("ownerName").textContent = msg.identity.owner || "Abdullah Anser";
        }
        applyStatus(msg.status);
      }

      if (msg.event === "state") {
        state.awake = msg.awake;
        applyStatus();
      }

      if (msg.event === "confirm") {
        refreshPending();
      }

      if (msg.event === "result" && msg.ok === false) {
        // already rendered by the HTTP response; keep socket quiet
      }
    };

    ws.onclose = () => {
      $("connDot").className = "dot off";
      $("connText").textContent = "Reconnecting…";
      state.reconnectTimer = setTimeout(connectSocket, 2000);
    };

    ws.onerror = () => {
      try {
        ws.close();
      } catch (_) {}
    };
  }

  // ── Status pills ───────────────────────────────────────
  function applyStatus(status) {
    if (status) {
      state.awake = status.awake !== undefined ? status.awake : state.awake;
      state.voiceOnly = !!status.voice_only;
      state.trust = !!status.trust_mode;
    }

    const awakePill = $("pillAwake");
    awakePill.textContent = state.awake ? "Awake" : "Asleep";
    awakePill.className = "pill " + (state.awake ? "good" : "");

    const voicePill = $("pillVoice");
    voicePill.textContent = state.voiceOnly ? "Voice only" : "Voice + text";
    voicePill.className = "pill " + (state.voiceOnly ? "good" : "");

    const trustPill = $("pillTrust");
    trustPill.textContent = state.trust ? "Trust on" : "Trust off";
    trustPill.className = "pill " + (state.trust ? "hot" : "");

    $("btnAwake").textContent = state.awake ? "Sleep" : "Wake";
  }

  // ── Pending confirmation ───────────────────────────────
  async function refreshPending() {
    try {
      const data = await api("/api/pending");
      const card = $("pendingCard");

      if (data.pending) {
        state.pending = data.pending;
        $("pendingDesc").textContent =
          `${data.pending.description} — expires in ${data.pending.expires_in}s`;
        card.classList.remove("hidden");
      } else {
        state.pending = null;
        card.classList.add("hidden");
      }
    } catch (_) {}
  }

  async function resolvePending(approve) {
    try {
      await api("/api/pending", {
        method: "POST",
        body: JSON.stringify({ approve }),
      });
      if (!approve) addSystem("Cancelled.");
      await refreshPending();
    } catch (err) {
      toast(err.message);
    }
  }

  // ── Settings ───────────────────────────────────────────
  async function loadSettings() {
    const s = await api("/api/settings");

    $("sOwner").value = s.owner_name || "";
    $("sName").value = s.assistant_name || "";
    $("sWake").value = s.wake_word || "";
    $("sPersonality").value = s.personality || "";
    $("sLLM").value = s.llm_provider || "none";
    $("sVoiceOnly").checked = !!s.voice_only;
    $("sTrust").checked = !!s.trust_mode;
    $("sSpeak").checked = !!s.speak_responses;
    $("sWakeReq").checked = !!s.require_wake_word;

    $("sRate").value = s.speech_rate || 175;
    $("rateVal").textContent = s.speech_rate || 175;

    const voiceSelect = $("sVoice");
    voiceSelect.innerHTML = "";
    const voices = s.voices || [];
    const fallback = [
      "Samantha", "Alex", "Daniel", "Karen", "Moira", "Tessa", "Fiona", "Veena",
    ];
    const list = voices.length ? voices : fallback;
    list.forEach((name) => {
      const opt = document.createElement("option");
      opt.value = name;
      opt.textContent = name;
      if (name === s.voice) opt.selected = true;
      voiceSelect.appendChild(opt);
    });

    applyStatus(s);
  }

  async function saveSettings() {
    const updates = {
      owner_name: $("sOwner").value.trim(),
      assistant_name: $("sName").value.trim(),
      wake_word: $("sWake").value.trim(),
      personality: $("sPersonality").value,
      llm_provider: $("sLLM").value,
      voice: $("sVoice").value,
      speech_rate: parseInt($("sRate").value, 10),
      voice_only: $("sVoiceOnly").checked,
      trust_mode: $("sTrust").checked,
      speak_responses: $("sSpeak").checked,
      require_wake_word: $("sWakeReq").checked,
    };

    try {
      const res = await api("/api/settings", {
        method: "PUT",
        body: JSON.stringify({ updates }),
      });
      applyStatus(res.settings);
      toast("Settings saved");
    } catch (err) {
      toast(err.message);
    }
  }

  async function resetSettings() {
    if (!confirm("Restore all settings to defaults?")) return;
    try {
      const res = await api("/api/settings/reset", { method: "POST" });
      applyStatus(res.settings);
      await loadSettings();
      toast("Defaults restored");
    } catch (err) {
      toast(err.message);
    }
  }

  // ── Skills ─────────────────────────────────────────────
  async function loadSkills() {
    const [skillsData, settings] = await Promise.all([
      api("/api/skills"),
      api("/api/settings"),
    ]);

    const container = $("skillList");
    container.innerHTML = "";

    const enabledMap = settings.skills || {};

    skillsData.skills.forEach((skill) => {
      const card = document.createElement("div");
      card.className = "skill-card";

      const head = document.createElement("div");
      head.className = "skill-head";

      const name = document.createElement("div");
      name.className = "skill-name";
      name.textContent = skill.name.replace(/_/g, " ");

      const risk = document.createElement("span");
      risk.className = `skill-risk risk-${skill.risk}`;
      risk.textContent = skill.risk;

      head.appendChild(name);
      head.appendChild(risk);

      const desc = document.createElement("div");
      desc.className = "skill-desc";
      desc.textContent = skill.description;

      const toggle = document.createElement("label");
      toggle.className = "toggle";

      const input = document.createElement("input");
      input.type = "checkbox";
      input.checked = enabledMap[skill.name] !== false;

      const span = document.createElement("span");
      toggle.appendChild(input);
      toggle.appendChild(span);

      const labelText = document.createElement("span");
      labelText.textContent = "Enabled";
      labelText.style.fontSize = "12px";
      labelText.style.color = "var(--muted)";
      toggle.appendChild(labelText);

      input.addEventListener("change", async () => {
        const updates = { skills: { [skill.name]: input.checked } };
        try {
          await api("/api/settings", {
            method: "PUT",
            body: JSON.stringify({ updates }),
          });
          toast(`${skill.name} ${input.checked ? "enabled" : "disabled"}`);
        } catch (err) {
          input.checked = !input.checked;
          toast(err.message);
        }
      });

      card.appendChild(head);
      card.appendChild(desc);
      card.appendChild(toggle);
      container.appendChild(card);
    });
  }

  // ── Memory ─────────────────────────────────────────────
  async function loadMemory() {
    const data = await api("/api/memory");
    const container = $("factList");
    container.innerHTML = "";

    if (!data.facts.length) {
      const empty = document.createElement("div");
      empty.className = "muted";
      empty.textContent =
        "Nothing stored yet. Say “remember that I prefer tea” to add a fact.";
      container.appendChild(empty);
      return;
    }

    data.facts.forEach((fact) => {
      const card = document.createElement("div");
      card.className = "fact-card";

      const left = document.createElement("div");

      const text = document.createElement("div");
      text.className = "fact-text";
      text.textContent = fact.fact;

      const meta = document.createElement("div");
      meta.className = "fact-meta";
      const when = new Date(fact.created_at * 1000);
      meta.textContent = `${fact.tag} · ${when.toLocaleDateString()}`;

      left.appendChild(text);
      left.appendChild(meta);
      card.appendChild(left);
      container.appendChild(card);
    });
  }

  async function clearTurns() {
    if (!confirm("Clear the recent conversation history?")) return;
    await api("/api/memory/turns", { method: "DELETE" });
    toast("Conversation cleared");
    await loadMemory();
  }

  // ── Audit ──────────────────────────────────────────────
  async function loadAudit() {
    const data = await api("/api/audit?limit=150");
    const container = $("auditList");
    container.innerHTML = "";

    if (!data.entries.length) {
      const empty = document.createElement("div");
      empty.className = "muted";
      empty.textContent = "No activity yet.";
      container.appendChild(empty);
      return;
    }

    data.entries.forEach((entry) => {
      const row = document.createElement("div");
      row.className = "audit-row";

      const time = document.createElement("div");
      time.className = "audit-time";
      time.textContent = (entry.iso || "").split("T")[1] || "";

      const event = document.createElement("div");
      event.className = "audit-event " + (entry.ok ? "ok" : "fail");
      event.textContent = entry.event;

      const detail = document.createElement("div");
      detail.className = "audit-detail";
      detail.textContent = entry.detail || "";
      detail.title = entry.detail || "";

      row.appendChild(time);
      row.appendChild(event);
      row.appendChild(detail);
      container.appendChild(row);
    });
  }

  async function clearAudit() {
    if (!confirm("Clear the audit log? This cannot be undone.")) return;
    await api("/api/audit", { method: "DELETE" });
    await loadAudit();
    toast("Audit log cleared");
  }

  // ── Wake / sleep ───────────────────────────────────────
  async function toggleAwake() {
    try {
      const path = state.awake ? "/api/sleep" : "/api/wake";
      const res = await api(path, { method: "POST" });
      state.awake = res.awake;
      applyStatus();
      addSystem(state.awake ? "Harmony is awake." : "Harmony is asleep.");
    } catch (err) {
      toast(err.message);
    }
  }

  // ── Shutdown ───────────────────────────────────────────
  async function shutdown() {
    if (!confirm("Shut Harmony down? The server will stop running.")) return;
    try {
      await api("/api/shutdown", { method: "POST" });
      addSystem("Harmony is shutting down…");
      toast("Shutting down");
      setTimeout(() => {
        $("connDot").className = "dot off";
        $("connText").textContent = "Offline";
      }, 800);
    } catch (err) {
      toast(err.message);
    }
  }

  // ── View switching ─────────────────────────────────────
  function switchView(name) {
    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.view === name);
    });
    document.querySelectorAll(".view").forEach((view) => {
      view.classList.toggle("active", view.id === `view-${name}`);
    });

    if (name === "settings") loadSettings().catch(() => {});
    if (name === "skills") loadSkills().catch(() => {});
    if (name === "memory") loadMemory().catch(() => {});
    if (name === "audit") loadAudit().catch(() => {});
  }

  // ── Boot ───────────────────────────────────────────────
  function bind() {
    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.addEventListener("click", () => switchView(btn.dataset.view));
    });

    $("btnMic").addEventListener("click", toggleListening);
    $("btnAwake").addEventListener("click", toggleAwake);
    $("btnShutdown").addEventListener("click", shutdown);

    $("btnApprove").addEventListener("click", () => resolvePending(true));
    $("btnDeny").addEventListener("click", () => resolvePending(false));

    $("btnSaveSettings").addEventListener("click", saveSettings);
    $("btnResetSettings").addEventListener("click", resetSettings);

    $("sRate").addEventListener("input", (e) => {
      $("rateVal").textContent = e.target.value;
    });

    $("btnClearTurns").addEventListener("click", clearTurns);
    $("btnRefreshAudit").addEventListener("click", () => loadAudit().catch(() => {}));
    $("btnClearAudit").addEventListener("click", clearAudit);
  }

  async function boot() {
    bind();
    state.recognition = initRecognition();
    connectSocket();

    try {
      const status = await api("/api/status");
      applyStatus(status);
    } catch (_) {}

    addSystem("Harmony is ready. Tap the mic and speak.");
    setInterval(() => refreshPending().catch(() => {}), 4000);
  }

  document.addEventListener("DOMContentLoaded", boot);
})();
