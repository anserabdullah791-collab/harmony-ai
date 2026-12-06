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
    sound: null,
    sounds: [],
    language: "en-US",
    recorder: null,
    locked: false,
    gate: null,
  };

  /* ── WAV recorder ────────────────────────────────────────
     Harmony must hear the actual audio to verify who is speaking,
     so every command is captured as 16-bit PCM WAV and posted with
     its transcript. Encoding here keeps the server dependency-free. */

  class WavRecorder {
    constructor() {
      this.ctx = null;
      this.stream = null;
      this.source = null;
      this.processor = null;
      this.chunks = [];
      this.recording = false;
    }

    async start() {
      if (this.recording) return;
      this.stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });
      this.ctx = new (window.AudioContext || window.webkitAudioContext)();
      this.source = this.ctx.createMediaStreamSource(this.stream);
      this.processor = this.ctx.createScriptProcessor(4096, 1, 1);
      this.chunks = [];

      this.processor.onaudioprocess = (e) => {
        if (!this.recording) return;
        this.chunks.push(new Float32Array(e.inputBuffer.getChannelData(0)));
      };

      this.source.connect(this.processor);
      this.processor.connect(this.ctx.destination);
      this.recording = true;
    }

    async stop() {
      if (!this.recording) return null;
      this.recording = false;

      try { this.processor.disconnect(); } catch (_) {}
      try { this.source.disconnect(); } catch (_) {}
      try { this.stream.getTracks().forEach((t) => t.stop()); } catch (_) {}

      const rate = this.ctx ? this.ctx.sampleRate : 48000;
      try { await this.ctx.close(); } catch (_) {}

      const blob = this.encodeWav(this.chunks, rate);
      this.chunks = [];
      this.ctx = null;
      return blob;
    }

    encodeWav(chunks, sampleRate) {
      let total = 0;
      for (const c of chunks) total += c.length;
      if (total === 0) return null;

      const pcm = new Int16Array(total);
      let offset = 0;
      for (const c of chunks) {
        for (let i = 0; i < c.length; i++) {
          let v = Math.max(-1, Math.min(1, c[i]));
          pcm[offset++] = v < 0 ? v * 0x8000 : v * 0x7fff;
        }
      }

      const buffer = new ArrayBuffer(44 + pcm.length * 2);
      const view = new DataView(buffer);

      const writeStr = (pos, str) => {
        for (let i = 0; i < str.length; i++) view.setUint8(pos + i, str.charCodeAt(i));
      };

      writeStr(0, "RIFF");
      view.setUint32(4, 36 + pcm.length * 2, true);
      writeStr(8, "WAVE");
      writeStr(12, "fmt ");
      view.setUint32(16, 16, true);
      view.setUint16(20, 1, true);              // PCM
      view.setUint16(22, 1, true);              // mono
      view.setUint32(24, sampleRate, true);
      view.setUint32(28, sampleRate * 2, true); // byte rate
      view.setUint16(32, 2, true);              // block align
      view.setUint16(34, 16, true);             // bits
      writeStr(36, "data");
      view.setUint32(40, pcm.length * 2, true);

      new Int16Array(buffer, 44).set(pcm);
      return new Blob([buffer], { type: "audio/wav" });
    }
  }

  // ── Utilities ──────────────────────────────────────────
  window.harmonyToast = (text, ms) => toast(text, ms);

  function toast(text, ms = 2400) {
    const el = $("toast");
    el.textContent = text;
    el.classList.add("show");
    clearTimeout(el._t);
    el._t = setTimeout(() => el.classList.remove("show"), ms);
  }

  async function api(path, options = {}) {
    const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
    const init = { ...options, headers };

    // link.js adds timeouts and retries so a weak connection pauses instead of
    // freezing the interface.
    const res = window.HarmonyLink
      ? await window.HarmonyLink.request(path, init, { attempts: 3, timeout: 15000 })
      : await fetch(path, init);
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
      const sound = state.sound || { rate: 178, pitch: 1.0, browser_hints: [] };

      utter.rate = Math.min(2, Math.max(0.6, (sound.rate || 178) / 178));
      utter.pitch = Math.min(2, Math.max(0, sound.pitch || 1));

      const preferred = pickBrowserVoice(sound.browser_hints || []);
      if (preferred) utter.voice = preferred;
      utter.onstart = () => (state.speaking = true);
      utter.onend = () => (state.speaking = false);
      window.speechSynthesis.speak(utter);
    } catch (_) {}
  }

  function pickBrowserVoice(hints) {
    if (!state.voices.length) return null;

    for (const hint of hints) {
      const needle = hint.toLowerCase();
      const found = state.voices.find((voice) => voice.name.toLowerCase().includes(needle));
      if (found) return found;
    }
    return null;
  }

  window.speakInBrowser = speakInBrowser;
  window.toast = (text) => toast(text);

  function loadBrowserVoices() {
    if (!window.speechSynthesis) return;
    state.voices = window.speechSynthesis.getVoices() || [];
  }

  if (window.speechSynthesis) {
    loadBrowserVoices();
    window.speechSynthesis.onvoiceschanged = loadBrowserVoices;
  }

  // ── The five sounds ────────────────────────────────────
  async function loadSounds() {
    const grid = $("soundGrid");
    if (!grid) return;

    const data = await api("/api/voice/sounds");
    state.sounds = data.sounds || [];

    const selected = state.sounds.find((sound) => sound.id === data.selected);
    state.sound = selected || state.sounds[0] || null;

    grid.innerHTML = "";

    state.sounds.forEach((sound) => {
      const card = document.createElement("div");
      card.className = "sound-card" + (sound.id === data.selected ? " on" : "");
      card.dataset.sound = sound.id;

      const meta = [];
      if (sound.resolved_voice) {
        meta.push(`<span>Voice <b>${escapeHtml(sound.resolved_voice)}</b></span>`);
      } else {
        meta.push('<span class="warn">Needs a voice download</span>');
      }
      meta.push(`<span>Speed <b>${sound.rate}</b></span>`);

      card.innerHTML = `
        <div class="sound-name"><span class="sound-wave">◗◗</span>${escapeHtml(sound.name)}</div>
        <div class="sound-character">${escapeHtml(sound.character)}</div>
        <div class="sound-desc">${escapeHtml(sound.description)}</div>
        <div class="sound-meta">${meta.join("")}</div>
        <button class="sound-play" title="Hear it">▶</button>
      `;

      if (sound.install_hint) card.title = sound.install_hint;

      card.addEventListener("click", () => selectSound(sound.id));

      const play = card.querySelector(".sound-play");
      play.addEventListener("click", (event) => {
        event.stopPropagation();
        previewSound(sound, card);
      });

      grid.appendChild(card);
    });

    const note = $("soundNote");
    if (note) {
      note.textContent =
        data.installed_voices > 0
          ? `${data.installed_voices} voices are installed on this Mac. ${data.note}`
          : "No macOS voices detected. Harmony will use the browser's own voice.";
    }
  }

  async function selectSound(id) {
    try {
      const result = await api("/api/voice/sounds/select", {
        method: "POST",
        body: JSON.stringify({ id }),
      });

      document.querySelectorAll(".sound-card").forEach((card) => {
        card.classList.toggle("on", card.dataset.sound === id);
      });

      const chosen = state.sounds.find((sound) => sound.id === id);
      if (chosen) state.sound = chosen;

      toast(`${result.name} is her voice now.`);
      previewSound(chosen || { id, name: result.name }, null);
    } catch (error) {
      toast(error.message);
    }
  }

  async function previewSound(sound, card) {
    if (!sound) return;

    if (card) {
      card.classList.add("playing");
      setTimeout(() => card.classList.remove("playing"), 3200);
    }

    try {
      const result = await api("/api/voice/sounds/preview", {
        method: "POST",
        body: JSON.stringify({ id: sound.id }),
      });

      // On a Mac the OS voice speaks. Elsewhere, the browser does it.
      if (!result.os_voice_used) {
        speakInBrowser(result.text);
      }
    } catch (error) {
      speakInBrowser(`This is ${sound.name}.`);
    }
  }

  function escapeHtml(text) {
    return String(text === undefined || text === null ? "" : text).replace(
      /[&<>"']/g,
      (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])
    );
  }

  // ── Language ───────────────────────────────────────────
  function setLanguage(code) {
    if (!code) return;
    state.language = code;

    if (state.recognition) {
      try {
        state.recognition.lang = code;
      } catch (_) {}
    }

    // Right-to-left languages flip the console so the transcript reads properly.
    const rtl = /^(ur|ar|fa|he|sd|ps)/i.test(code);
    document.body.classList.toggle("rtl", rtl);
  }

  window.HarmonyVoice = { setLanguage };

  async function loadLanguage() {
    try {
      const settings = await api("/api/settings");
      const saved = (settings.settings || settings).language;
      if (saved) setLanguage(saved);
    } catch (_) {}
  }

  // ── Command dispatch ───────────────────────────────────
  async function sendCommand(text, audioBlob = null) {
    if (!text || !text.trim()) return;

    addUser(text.trim());
    setVoiceState("Checking your voice…");

    try {
      let result;

      if (audioBlob) {
        // The real path: Harmony verifies the speaker before acting.
        const form = new FormData();
        form.append("audio", audioBlob, "command.wav");
        form.append("text", text.trim());
        result = await api("/api/voice/command", { method: "POST", body: form });
      } else {
        result = await api("/api/command", {
          method: "POST",
          body: JSON.stringify({ text: text.trim(), channel: "voice" }),
        });
      }

      if (result.voice) applyGate(result.voice, result.locked);

      if (result.blocked) {
        addMessage("error", result.spoken);
        if (result.spoken) speakInBrowser(result.spoken);
        setVoiceState("Locked — that wasn't your voice");
        return;
      }

      if (result.spoken) addHarmony(result.spoken, result.skill);

      if (!result.os_voice_used && result.spoken) {
        speakInBrowser(result.spoken);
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
    rec.lang = state.language || "en-US";

    let finalBuffer = "";

    rec.onstart = async () => {
      state.listening = true;
      $("btnMic").classList.add("listening");
      setVoiceState("Listening…");
      $("voiceHint").textContent = "Speak now — I'm with you";
      await startCapture();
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
        deliverSpoken(text);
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
        stopCapture();
        $("btnMic").classList.remove("listening");
        setVoiceState("Tap the mic to start listening");
        $("voiceHint").textContent = "Harmony listens for your voice only";
      }
    };

    return rec;
  }

  // ── Voice capture ──────────────────────────────────────
  async function startCapture() {
    if (state.recorder && state.recorder.recording) return;
    try {
      state.recorder = new WavRecorder();
      await state.recorder.start();
    } catch (err) {
      addSystem("Microphone unavailable — Harmony cannot verify your voice.");
      state.recorder = null;
    }
  }

  async function stopCapture() {
    if (!state.recorder) return null;
    const blob = await state.recorder.stop();
    state.recorder = null;
    return blob;
  }

  async function deliverSpoken(text) {
    const blob = await stopCapture();
    await sendCommand(text, blob);
    if (state.listening) startCapture();
  }

  // ── Gate rendering ─────────────────────────────────────
  function applyGate(voice, locked) {
    if (locked !== undefined) {
      state.locked = !!locked;
      const pill = $("pillLock");
      pill.textContent = state.locked ? "Locked" : "Unlocked";
      pill.className = "pill lock" + (state.locked ? "" : " open");
    }

    if (voice && voice.score !== undefined) {
      const card = $("gateCard");
      if (card) {
        card.classList.toggle("locked", !!state.locked);
        card.classList.toggle("unlocked", !state.locked);
      }
      const icon = $("gateIcon");
      if (icon) icon.textContent = state.locked ? "▣" : "◉";
      const title = $("gateTitle");
      if (title) title.textContent = state.locked ? "Locked" : "Unlocked";
      const sub = $("gateSub");
      if (sub) {
        sub.textContent = voice.matched
          ? `Recognised you — match ${(voice.score * 100).toFixed(1)}%`
          : `Voice rejected — best match ${(voice.score * 100).toFixed(1)}%, needs ${(voice.threshold * 100).toFixed(0)}%`;
      }
    }
  }

  async function loadVoice() {
    try {
      const data = await api("/api/voice");
      state.locked = !!data.locked;
      state.gate = data.voiceprint;

      const vp = data.voiceprint;
      const card = $("gateCard");
      if (card) {
        card.classList.toggle("locked", state.locked);
        card.classList.toggle("unlocked", !state.locked && vp.enrolled);
      }
      $("gateIcon").textContent = state.locked ? "▣" : (vp.enrolled ? "◉" : "◎");
      $("gateTitle").textContent = vp.enrolled
        ? (state.locked ? "Locked" : "Unlocked")
        : "No voiceprint yet";
      $("gateSub").textContent = vp.enrolled
        ? `Enrolled from ${vp.samples} sample${vp.samples === 1 ? "" : "s"}. Only your voice opens Harmony.`
        : "Record a few samples so Harmony learns your voice.";

      $("gateEngine").textContent = vp.engine === "wespeaker" ? "WeSpeaker (accurate)" : "Built-in (basic)";
      $("gateSamples").textContent = `${vp.samples}${vp.enrolled ? "" : ` / ${vp.needed} more`}`;
      $("gateThreshold").textContent = vp.threshold.toFixed(2);
      $("gateLast").textContent = data.last_verified_at
        ? new Date(data.last_verified_at * 1000).toLocaleTimeString()
        : "Never";

      const pill = $("pillLock");
      pill.textContent = state.locked ? "Locked" : (vp.enrolled ? "Unlocked" : "No voiceprint");
      pill.className = "pill lock" + (state.locked ? "" : " open");

      const pct = Math.min(100, (vp.samples / 3) * 100);
      $("enrolBar").style.width = pct + "%";
      $("enrolCount").textContent = vp.enrolled
        ? `${vp.samples} samples stored`
        : `${vp.samples} of 2 minimum`;

      $("sThreshold").value = vp.threshold;
      $("threshVal").textContent = vp.threshold.toFixed(2);
      $("sVoiceGate").checked = !!data.voice_gate;
      $("sAutoLock").value = data.auto_lock_minutes ?? 15;
      $("autoLockVal").textContent = data.auto_lock_minutes ?? 15;
    } catch (err) {
      addSystem(`Could not read voice settings: ${err.message}`);
    }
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

      if (msg.event === "automation" && window.HarmonyAutomations) {
        // The engine fired an alarm. Ring wherever the dashboard happens to be,
        // because he may be on any page when it goes off.
        window.HarmonyAutomations.ring(msg);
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
  async function refreshStatus() {
    try {
      const status = await api("/api/status");
      applyStatus(status);
    } catch (_) {}
  }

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

    if (status && status.locked !== undefined) {
      state.locked = !!status.locked;
      const lockPill = $("pillLock");
      const enrolled = status.voiceprint && status.voiceprint.enrolled;
      lockPill.textContent = state.locked ? "Locked" : (enrolled ? "Unlocked" : "No voiceprint");
      lockPill.className = "pill lock" + (state.locked ? "" : " open");
    }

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
    // The hash may carry map parameters after a "?"; only the part before it
    // names the view.
    const currentName = window.location.hash.slice(1).split("?")[0];
    if (currentName !== name) {
      history.replaceState(null, "", "#" + name);
    }
    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.view === name);
    });
    document.querySelectorAll(".view").forEach((view) => {
      view.classList.toggle("active", view.id === `view-${name}`);
    });

    if (name === "atlas" && window.Atlas) {
      window.Atlas.init();
    } else if (window.Atlas) {
      window.Atlas.deactivate();
    }

    if (name === "voice") {
      loadVoice().catch(() => {});
      loadSounds().catch(() => {});
    }

    if (name === "phone" && window.HarmonyPhoneServer) {
      window.HarmonyPhoneServer.init();
    }
    if (name === "automations" && window.HarmonyAutomations) {
      window.HarmonyAutomations.init();
    }
    if (name === "vault" && window.HarmonyVault) {
      window.HarmonyVault.init();
    }
    if (name === "packs" && window.HarmonyPacks) {
      window.HarmonyPacks.init();
    }
    if (name === "sentinel" && window.HarmonySentinel) {
      window.HarmonySentinel.init();
    }
    if (name === "abilities" && window.HarmonyAbilities) {
      window.HarmonyAbilities.init();
    }
    if (name === "camera" && window.HarmonyCamera) {
      window.HarmonyCamera.init();
    }
    if (name === "mind" && window.HarmonyMind) {
      window.HarmonyMind.init();
    }
    if (name === "apps" && window.HarmonyApps) {
      window.HarmonyApps.load().catch(() => {});
    }

    if (name === "languages" && window.HarmonyStudy) {
      window.HarmonyStudy.loadLanguages().catch(() => {});
    }

    if (name === "scholar" && window.HarmonyStudy) {
      window.HarmonyStudy.loadScholar().catch(() => {});
    }
    if (name === "phone") loadAccess().catch(() => {});
    if (name === "settings") loadSettings().catch(() => {});
    if (name === "skills") loadSkills().catch(() => {});
    if (name === "memory") loadMemory().catch(() => {});
    if (name === "audit") loadAudit().catch(() => {});
    if (name === "forge") loadForge().catch(() => {});
    if (name === "self") loadSelf().catch(() => {});
    if (name === "security") loadSecurity().catch(() => {});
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
    // Forge
    $("forgeProjectSelect").addEventListener("change", async (e) => {
      forge.project = e.target.value;
      forge.file = null;
      $("forgeFilePath").textContent = "No file open";
      $("forgeCode").value = "";
      $("forgeGutter").textContent = "";
      await forgeLoadTree();
    });
    $("btnForgeCreate").addEventListener("click", forgeCreateProject);
    $("btnForgeNewFile").addEventListener("click", forgeNewFile);
    $("btnForgeSave").addEventListener("click", forgeSave);
    $("btnForgeRun").addEventListener("click", forgeRun);
    $("btnForgeCheck").addEventListener("click", forgeCheck);
    $("btnForgeExplain").addEventListener("click", forgeExplain);
    $("btnForgeInstall").addEventListener("click", forgeInstall);
    $("btnForgeGenerate").addEventListener("click", forgeGenerate);
    $("btnForgeApply").addEventListener("click", forgeApply);
    $("btnForgeDiscard").addEventListener("click", () => {
      $("forgePlan").classList.add("hidden");
      forge.plan = null;
    });
    $("btnForgeClearOut").addEventListener("click", () => {
      $("forgeOut").textContent = "Nothing run yet.";
    });

    $("forgeCode").addEventListener("input", () => {
      forge.dirty = true;
      forgeRenderGutter();
      $("forgeStatus").textContent = "Unsaved";
    });
    $("forgeCode").addEventListener("scroll", () => {
      $("forgeGutter").scrollTop = $("forgeCode").scrollTop;
    });
    $("forgeCode").addEventListener("keydown", (e) => {
      if (e.key === "Tab") {
        e.preventDefault();
        const el = e.target;
        const start = el.selectionStart;
        el.value = el.value.slice(0, start) + "  " + el.value.slice(el.selectionEnd);
        el.selectionStart = el.selectionEnd = start + 2;
        forgeRenderGutter();
      }
    });

    // Self
    $("btnSelfPropose").addEventListener("click", selfPropose);
    $("btnSelfApply").addEventListener("click", selfApply);
    $("btnSelfRefresh").addEventListener("click", loadSelf);
    $("btnSelfCommit").addEventListener("click", selfCommit);
    $("btnSelfDiscard").addEventListener("click", () => {
      $("selfPlan").classList.add("hidden");
      selfProposal = null;
    });

    // Fortress
    $("btnIssueToken").addEventListener("click", issueToken);
    $("btnRefreshSecurity").addEventListener("click", loadSecurity);
    $("btnScan").addEventListener("click", scanSnippet);

    $("btnClearAudit").addEventListener("click", clearAudit);

    // Voice gate
    $("btnEnroll").addEventListener("click", enrollSample);
    $("btnTestVoice").addEventListener("click", testVoice);
    $("btnLockNow").addEventListener("click", () => lockNow(true));
    $("btnUnlockNow").addEventListener("click", () => lockNow(false));
    $("btnResetVoice").addEventListener("click", resetVoice);
    $("btnSaveVoice").addEventListener("click", saveVoiceSettings);
    $("btnFetchModel").addEventListener("click", fetchModel);

    $("sThreshold").addEventListener("input", (e) => {
      $("threshVal").textContent = Number(e.target.value).toFixed(2);
    });
    $("sAutoLock").addEventListener("input", (e) => {
      $("autoLockVal").textContent = e.target.value;
    });

    // Phone access
    $("btnCopyUrl").addEventListener("click", copyLanUrl);
    $("btnRefreshAccess").addEventListener("click", loadAccess);
  }

  // ── Phone access ───────────────────────────────────────
  async function loadAccess() {
    try {
      const info = await api("/api/access");

      const urlEl = $("lanUrl");
      const qrEl = $("qrImage");

      if (info.lan_url) {
        urlEl.textContent = info.lan_url;
        if (info.qr_svg) {
          qrEl.src = info.qr_svg;
          qrEl.style.display = "block";
        } else {
          qrEl.style.display = "none";
        }
      } else {
        urlEl.textContent = "Connect this Mac to Wi-Fi first";
        qrEl.style.display = "none";
      }

      const certBtn = $("btnCert");
      certBtn.style.display = info.cert_path ? "inline-flex" : "none";

      if (!info.https) {
        addSystem("HTTPS is off, so phone microphones will be blocked.");
      }
    } catch (err) {
      addSystem(`Could not read phone settings: ${err.message}`);
    }
  }

  async function copyLanUrl() {
    const text = $("lanUrl").textContent;
    if (!text || text === "—") return;
    try {
      await navigator.clipboard.writeText(text);
      toast("Address copied");
    } catch (_) {
      toast("Copy failed — select the address manually");
    }
  }

  // ── Voice gate actions ─────────────────────────────────
  async function enrollSample() {
    const btn = $("btnEnroll");
    btn.disabled = true;
    btn.classList.add("recording");
    btn.textContent = "Recording 4s…";
    $("enrolCount").textContent = "Speak naturally — “Harmony, this is Abdullah.”";

    const rec = new WavRecorder();
    try {
      await rec.start();
      await new Promise((r) => setTimeout(r, 4000));
      const blob = await rec.stop();

      if (!blob) throw new Error("Nothing was recorded.");

      const form = new FormData();
      form.append("audio", blob, "enroll.wav");
      const res = await api("/api/voice/enroll", { method: "POST", body: form });

      toast(res.message, 3200);
      addSystem(res.message);
      await loadVoice();
      await refreshStatus();
    } catch (err) {
      toast(`Enrolment failed: ${err.message}`, 3600);
      addMessage("error", `Enrolment failed: ${err.message}`);
    } finally {
      btn.disabled = false;
      btn.classList.remove("recording");
      btn.textContent = "Record sample";
    }
  }

  async function testVoice() {
    const btn = $("btnTestVoice");
    btn.disabled = true;
    btn.classList.add("recording");
    btn.textContent = "Listening 3s…";

    const rec = new WavRecorder();
    try {
      await rec.start();
      await new Promise((r) => setTimeout(r, 3000));
      const blob = await rec.stop();

      const form = new FormData();
      form.append("audio", blob, "test.wav");
      const res = await api("/api/voice/verify", { method: "POST", body: form });

      const pct = (res.score * 100).toFixed(1);
      const need = (res.threshold * 100).toFixed(0);
      $("testResult").textContent = res.matched
        ? `Recognised you — ${pct}% match`
        : `Not you — ${pct}% match, needs ${need}%`;
      applyGate(res, res.locked);
      toast(res.matched ? `Voice recognised (${pct}%)` : `Voice rejected (${pct}%)`, 3000);
      await refreshStatus();
    } catch (err) {
      toast(`Test failed: ${err.message}`, 3200);
    } finally {
      btn.disabled = false;
      btn.classList.remove("recording");
      btn.textContent = "Test my voice";
    }
  }

  async function lockNow(lock) {
    try {
      const res = await api(lock ? "/api/lock" : "/api/unlock", {
        method: "POST",
        body: JSON.stringify({ reason: "Locked from the dashboard." }),
      });
      applyGate(null, res.locked);
      await loadVoice();
      await refreshStatus();
      toast(lock ? "Harmony is locked" : "Harmony is unlocked (logged)");
    } catch (err) {
      toast(`Could not change lock: ${err.message}`);
    }
  }

  async function resetVoice() {
    if (!confirm("Forget your enrolled voice? Harmony will open to any voice until you enrol again.")) return;
    try {
      const res = await api("/api/voice", { method: "DELETE" });
      toast(res.message, 3200);
      await loadVoice();
      await refreshStatus();
    } catch (err) {
      toast(`Could not reset: ${err.message}`);
    }
  }

  async function saveVoiceSettings() {
    try {
      const threshold = Number($("sThreshold").value);
      await api("/api/voice/threshold", {
        method: "PUT",
        body: JSON.stringify({ threshold }),
      });
      await api("/api/settings", {
        method: "PUT",
        body: JSON.stringify({
          updates: {
            voice_gate: $("sVoiceGate").checked,
            auto_lock_minutes: Number($("sAutoLock").value),
          },
        }),
      });
      toast("Voice settings saved");
      await loadVoice();
    } catch (err) {
      toast(`Could not save: ${err.message}`);
    }
  }

  async function fetchModel() {
    const btn = $("btnFetchModel");
    btn.disabled = true;
    btn.textContent = "Downloading…";
    try {
      const res = await api("/api/voice/model", { method: "POST" });
      toast(res.message, 3600);
      await loadVoice();
    } catch (err) {
      toast(`Download failed: ${err.message}`, 3600);
    } finally {
      btn.disabled = false;
      btn.textContent = "Download speaker model";
    }
  }

  // ══ Forge ═══════════════════════════════════════════════════
  const forge = {
    project: null,
    file: null,
    plan: null,
    dirty: false,
  };

  async function loadForge() {
    try {
      const data = await api("/api/forge/projects");
      const select = $("forgeProjectSelect");
      select.innerHTML = data.projects.length
        ? data.projects.map((p) => `<option value="${p.name}">${p.name}</option>`).join("")
        : '<option value="">No projects yet</option>';

      const templateSelect = $("forgeNewTemplate");
      if (!templateSelect.options.length) {
        templateSelect.innerHTML = Object.entries(data.templates)
          .map(([key, label]) => `<option value="${key}">${label}</option>`)
          .join("");
      }

      if (!forge.project && data.projects.length) {
        forge.project = data.projects[0].name;
        select.value = forge.project;
        await forgeLoadTree();
      }
    } catch (err) {
      toast(`Forge: ${err.message}`);
    }
  }

  async function forgeLoadTree() {
    if (!forge.project) return;
    try {
      const data = await api(`/api/forge/projects/${encodeURIComponent(forge.project)}`);
      const tree = $("forgeTree");
      const files = data.files.filter((f) => f.type === "file");
      tree.innerHTML = files.length
        ? files
            .map(
              (f) =>
                `<button class="tree-item" data-path="${f.path}">${f.path}` +
                (f.language ? `<span class="lang">${f.language}</span>` : "") +
                `</button>`
            )
            .join("")
        : '<p class="muted" style="padding:10px;font-size:12px">Empty project.</p>';

      tree.querySelectorAll(".tree-item").forEach((btn) => {
        btn.addEventListener("click", () => forgeOpenFile(btn.dataset.path));
      });
    } catch (err) {
      toast(`Files: ${err.message}`);
    }
  }

  async function forgeOpenFile(path) {
    if (!forge.project) return;
    try {
      const data = await api(
        `/api/forge/projects/${encodeURIComponent(forge.project)}/file?path=${encodeURIComponent(path)}`
      );
      forge.file = path;
      forge.dirty = false;
      $("forgeFilePath").textContent = `${path} · ${data.language}`;
      $("forgeCode").value = data.content;
      forgeRenderGutter();
      $("forgeStatus").textContent = `${data.lines} lines`;
      document.querySelectorAll(".tree-item").forEach((b) => {
        b.classList.toggle("active", b.dataset.path === path);
      });
    } catch (err) {
      toast(`Open: ${err.message}`);
    }
  }

  function forgeRenderGutter() {
    const lines = $("forgeCode").value.split("\n").length;
    $("forgeGutter").textContent = Array.from({ length: lines }, (_, i) => i + 1).join("\n");
    $("forgeGutter").scrollTop = $("forgeCode").scrollTop;
  }

  async function forgeSave() {
    if (!forge.project || !forge.file) {
      toast("Open a file first");
      return;
    }
    try {
      await api(`/api/forge/projects/${encodeURIComponent(forge.project)}/file`, {
        method: "PUT",
        body: JSON.stringify({ path: forge.file, content: $("forgeCode").value }),
      });
      forge.dirty = false;
      $("forgeStatus").textContent = "Saved";
      toast("Saved");
      await forgeLoadTree();
    } catch (err) {
      toast(`Save failed: ${err.message}`);
    }
  }

  async function forgeRun() {
    if (!forge.project) return;
    $("forgeOut").textContent = "Running…";
    try {
      const data = await api(
        `/api/forge/projects/${encodeURIComponent(forge.project)}/run`,
        { method: "POST" }
      );
      let out = data.output || "(no output)";
      if (data.preview) out += `\n\nPreview: ${data.preview}`;
      if (data.error) out += `\n\n${data.error}`;
      $("forgeOut").textContent = out;
    } catch (err) {
      $("forgeOut").textContent = `Error: ${err.message}`;
    }
  }

  async function forgeGenerate() {
    const request = $("forgeRequest").value.trim();
    if (!request) {
      toast("Describe what to build");
      return;
    }
    if (!forge.project) {
      toast("Create a project first");
      return;
    }

    $("forgePlan").classList.remove("hidden");
    $("forgePlanNote").textContent = "Thinking…";
    $("forgePlanFiles").innerHTML = "";

    try {
      const plan = await api(
        `/api/forge/projects/${encodeURIComponent(forge.project)}/generate`,
        { method: "POST", body: JSON.stringify({ request }) }
      );

      if (!plan.ok) {
        $("forgePlanNote").textContent = plan.explanation || "Could not generate.";
        $("forgePlanFiles").innerHTML = "";
        return;
      }

      forge.plan = plan;
      $("forgePlanTitle").textContent = `${plan.files.length} file(s) ready`;
      $("forgePlanProvider").textContent = plan.provider;
      $("forgePlanNote").textContent =
        plan.explanation + (plan.warnings.length ? ` — ${plan.warnings.join(" ")}` : "");
      $("forgePlanFiles").innerHTML = plan.files
        .map(
          (f) =>
            `<div class="plan-file"><span>${f.path}</span><span>${f.lines} lines · ${f.action}</span></div>`
        )
        .join("");
    } catch (err) {
      $("forgePlanNote").textContent = `Error: ${err.message}`;
    }
  }

  async function forgeApply() {
    if (!forge.plan) return;
    try {
      const result = await api(
        `/api/forge/projects/${encodeURIComponent(forge.project)}/apply`,
        {
          method: "POST",
          body: JSON.stringify({
            files: forge.plan.files,
            explanation: forge.plan.explanation,
          }),
        }
      );

      $("forgePlan").classList.add("hidden");
      $("forgeRequest").value = "";
      forge.plan = null;

      let message = `Wrote ${result.written.length} file(s).`;
      if (result.syntax && !result.syntax.ok) {
        message += ` ${result.syntax.problems.length} syntax problem(s) — press Check.`;
      }
      $("forgeOut").textContent = message;
      toast("Files written");
      await forgeLoadTree();
    } catch (err) {
      toast(`Write failed: ${err.message}`);
    }
  }

  async function forgeCheck() {
    if (!forge.project) return;
    try {
      const data = await api(
        `/api/forge/projects/${encodeURIComponent(forge.project)}/check`,
        { method: "POST" }
      );
      $("forgeOut").textContent = data.ok
        ? "All files compile cleanly."
        : data.problems.map((p) => `${p.path}\n${p.error}`).join("\n\n");
    } catch (err) {
      $("forgeOut").textContent = `Check failed: ${err.message}`;
    }
  }

  async function forgeExplain() {
    if (!forge.project || !forge.file) {
      toast("Open a file first");
      return;
    }
    $("forgeOut").textContent = "Reading…";
    try {
      const data = await api(
        `/api/forge/projects/${encodeURIComponent(forge.project)}/explain`,
        { method: "POST", body: JSON.stringify({ path: forge.file }) }
      );
      $("forgeOut").textContent = data.explanation;
    } catch (err) {
      $("forgeOut").textContent = `Error: ${err.message}`;
    }
  }

  async function forgeInstall() {
    if (!forge.project) return;
    $("forgeOut").textContent = "Installing…";
    try {
      const data = await api(
        `/api/forge/projects/${encodeURIComponent(forge.project)}/install`,
        { method: "POST" }
      );
      $("forgeOut").textContent = data.output || data.error || "Done.";
    } catch (err) {
      $("forgeOut").textContent = `Error: ${err.message}`;
    }
  }

  async function forgeCreateProject() {
    const name = $("forgeNewName").value.trim();
    const template = $("forgeNewTemplate").value;
    if (!name) {
      toast("Give the project a name");
      return;
    }
    try {
      await api("/api/forge/projects", {
        method: "POST",
        body: JSON.stringify({ name, template }),
      });
      forge.project = name;
      $("forgeNewName").value = "";
      await loadForge();
      $("forgeProjectSelect").value = name;
      await forgeLoadTree();
      toast(`Created ${name}`);
    } catch (err) {
      toast(`Create failed: ${err.message}`);
    }
  }

  async function forgeNewFile() {
    if (!forge.project) {
      toast("Create a project first");
      return;
    }
    const path = prompt("New file path (e.g. about.html):");
    if (!path) return;
    try {
      await api(`/api/forge/projects/${encodeURIComponent(forge.project)}/file`, {
        method: "PUT",
        body: JSON.stringify({ path, content: "" }),
      });
      await forgeLoadTree();
      await forgeOpenFile(path);
    } catch (err) {
      toast(`Error: ${err.message}`);
    }
  }

  // ══ Self ════════════════════════════════════════════════════
  let selfProposal = null;

  async function loadSelf() {
    try {
      const data = await api("/api/self/status");

      const integrity = $("selfIntegrity");
      integrity.textContent = data.integrity.ok ? "Clean" : "Changed";
      integrity.className = "stat-value " + (data.integrity.ok ? "good" : "bad");
      $("selfIntegrityHint").textContent = data.integrity.message;

      $("selfGit").textContent = data.git.clean ? "Clean" : `${data.git.changes.length} changed`;
      $("selfGit").className = "stat-value " + (data.git.clean ? "good" : "");
      $("selfGitHint").textContent = `${data.git.branch || "no branch"} · ${data.git.remote ? "remote set" : "no remote"}`;

      $("selfModel").textContent = data.model.usable ? "Connected" : "Not set";
      $("selfModel").className = "stat-value " + (data.model.usable ? "good" : "bad");
      $("selfModelHint").textContent = data.model.usable
        ? `${data.model.configured_provider} · ${data.model.model}`
        : "Add a key in .env";

      const backups = $("selfBackups");
      backups.innerHTML = data.backups.length
        ? data.backups
            .map(
              (b) =>
                `<div class="backup-row"><span>${b.name} · ${b.files.length} file(s)</span>` +
                `<button class="btn ghost tiny" data-backup="${b.name}">Restore</button></div>`
            )
            .join("")
        : '<p class="muted">No backups yet.</p>';

      backups.querySelectorAll("[data-backup]").forEach((btn) => {
        btn.addEventListener("click", () => selfRollback(btn.dataset.backup));
      });

      const tree = await api("/api/self/tree");
      $("selfFiles").textContent = tree.count;
    } catch (err) {
      toast(`Self: ${err.message}`);
    }
  }

  async function selfPropose() {
    const instruction = $("selfInstruction").value.trim();
    if (!instruction) {
      toast("Describe the change");
      return;
    }

    $("selfPlan").classList.remove("hidden");
    $("selfPlanNote").textContent = "Working out the change…";
    $("selfDiffs").innerHTML = "";

    try {
      const data = await api("/api/self/propose", {
        method: "POST",
        body: JSON.stringify({ instruction }),
      });

      selfProposal = data;
      $("selfPlanTitle").textContent = data.changes.length
        ? `${data.changes.length} file(s) to change`
        : "No change proposed";
      $("selfPlanProvider").textContent = data.provider;
      $("selfPlanNote").textContent = data.explanation;

      $("selfDiffs").innerHTML = data.diff
        .map((d) => {
          const body = d.diff
            .split("\n")
            .map((line) => {
              const cls = line.startsWith("+") ? "diff-add" : line.startsWith("-") ? "diff-del" : "";
              return cls ? `<span class="${cls}">${escapeForge(line)}</span>` : escapeForge(line);
            })
            .join("\n");
          return (
            `<div class="diff-block"><div class="diff-head"><span>${d.path}</span>` +
            `<span>+${d.added} −${d.removed}</span></div>` +
            `<pre class="diff-body">${body}</pre></div>`
          );
        })
        .join("");
    } catch (err) {
      $("selfPlanNote").textContent = `Error: ${err.message}`;
    }
  }

  function escapeForge(text) {
    return String(text).replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" })[c]);
  }

  async function selfApply() {
    if (!selfProposal) return;
    try {
      const result = await api("/api/self/apply", {
        method: "POST",
        body: JSON.stringify({ proposal_id: selfProposal.id }),
      });
      $("selfPlan").classList.add("hidden");
      $("selfInstruction").value = "";
      selfProposal = null;
      toast(result.message || "Applied");
      await loadSelf();
    } catch (err) {
      toast(`Apply failed: ${err.message}`);
    }
  }

  async function selfRollback(name) {
    if (!confirm(`Restore backup ${name}?`)) return;
    try {
      const result = await api("/api/self/rollback", {
        method: "POST",
        body: JSON.stringify({ name }),
      });
      toast(`Restored ${result.restored.length} file(s)`);
      await loadSelf();
    } catch (err) {
      toast(`Restore failed: ${err.message}`);
    }
  }

  async function selfCommit() {
    const message = $("selfCommitMessage").value.trim();
    if (!message) {
      toast("Write a commit message");
      return;
    }
    try {
      const result = await api("/api/self/commit", {
        method: "POST",
        body: JSON.stringify({ message, push: $("selfPush").checked }),
      });
      toast(result.message || "Committed");
      $("selfCommitMessage").value = "";
      await loadSelf();
    } catch (err) {
      toast(`Commit failed: ${err.message}`);
    }
  }

  // ══ Fortress ════════════════════════════════════════════════
  async function loadSecurity() {
    try {
      const data = await api("/api/security/posture");

      $("secChecks").innerHTML = data.checks
        .map(
          (c) =>
            `<div class="stat-card"><div class="stat-label">${c.name}</div>` +
            `<div class="stat-value ${c.ok ? "good" : "bad"}">${c.ok ? "On" : "Off"}</div>` +
            `<div class="stat-hint">${c.hint}</div></div>`
        )
        .join("");

      const threats = await api("/api/security/threats?limit=60");
      $("threatList").innerHTML = threats.threats.length
        ? threats.threats
            .slice()
            .reverse()
            .map(
              (t) =>
                `<div class="audit-row"><div class="audit-main">` +
                `<span class="audit-kind">${t.kind}</span>` +
                `<span class="audit-detail">${escapeForge(t.detail)}</span></div>` +
                `<span class="audit-time">${new Date(t.at * 1000).toLocaleTimeString()}</span></div>`
            )
            .join("")
        : '<p class="muted">Nothing blocked yet.</p>';
    } catch (err) {
      toast(`Security: ${err.message}`);
    }
  }

  async function issueToken() {
    if (!confirm("Issue a new access token? Existing clients will need the new one.")) return;
    try {
      const data = await api("/api/security/token", { method: "POST" });
      $("tokenBox").classList.remove("hidden");
      $("tokenBox").textContent = data.token;
      toast("Token issued — copy it now");
    } catch (err) {
      toast(`Token: ${err.message}`);
    }
  }

  async function scanSnippet() {
    const content = $("scanInput").value;
    if (!content.trim()) return;
    try {
      const data = await api("/api/security/scan", {
        method: "POST",
        body: JSON.stringify({ content }),
      });
      $("scanResult").classList.remove("hidden");
      $("scanResult").textContent = data.clean
        ? "Clean — no credentials found."
        : data.findings.map((f) => `${f.kind}: ${f.preview}`).join("\n");
    } catch (err) {
      toast(`Scan: ${err.message}`);
    }
  }

  async function boot() {
    bind();
    state.recognition = initRecognition();
    connectSocket();

    try {
      const status = await api("/api/status");
      applyStatus(status);
    } catch (_) {}

    await loadVoice().catch(() => {});
    await loadAccess().catch(() => {});
    await loadSounds().catch(() => {});
    await loadLanguage().catch(() => {});

    const startView = window.location.hash.slice(1).split("?")[0];
    if (startView) switchView(startView);

    if (state.locked) {
      addSystem("Harmony is locked to your voice. Say anything and she will check it is you.");
    } else {
      addSystem("Harmony is ready. Tap the mic and speak.");
    }
    setInterval(() => refreshPending().catch(() => {}), 4000);
  }

  document.addEventListener("DOMContentLoaded", boot);
})();
