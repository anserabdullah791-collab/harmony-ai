/*
 * Languages and Scholar — the two pages that make Harmony learned.
 *
 * Kept out of app.js so the core stays readable. Both pages are read-mostly:
 * one selection, one question, and a browse view.
 */

(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);

  function escapeHtml(text) {
    return String(text === undefined || text === null ? "" : text).replace(
      /[&<>"']/g,
      (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])
    );
  }

  async function api(path, options) {
    const init = {
      headers: { "Content-Type": "application/json" },
      ...(options || {}),
    };
    const response = window.HarmonyLink
      ? await window.HarmonyLink.request(path, init, { attempts: 3, timeout: 15000 })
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

  // ── Languages ──────────────────────────────────────────────────────────

  const langState = { all: [], selected: null, filter: "" };

  async function loadLanguages() {
    const grid = $("langGrid");
    if (!grid) return;

    const data = await api("/api/i18n/languages");
    langState.all = data.languages || [];
    langState.selected = data.selected;

    renderLanguages();
    renderCoverage(data.selected);

    const note = $("langCoverageNote");
    if (note) note.textContent = data.note;
  }

  function renderLanguages() {
    const grid = $("langGrid");
    if (!grid) return;

    const needle = langState.filter.trim().toLowerCase();
    const visible = langState.all.filter((language) => {
      if (!needle) return true;
      return (
        language.name.toLowerCase().includes(needle) ||
        language.native.toLowerCase().includes(needle) ||
        language.code.toLowerCase().includes(needle)
      );
    });

    const count = $("langCount");
    if (count) count.textContent = `${visible.length} of ${langState.all.length}`;

    grid.innerHTML = "";

    if (!visible.length) {
      grid.innerHTML = '<p class="muted">No language matches that.</p>';
      return;
    }

    visible.forEach((language) => {
      const card = document.createElement("div");
      card.className = "lang-card" + (language.code === langState.selected ? " on" : "");
      card.dataset.code = language.code;

      const tier = language.tier === 1
        ? '<span class="t1">full commands</span>'
        : '<span class="t2">core words</span>';

      const voice = language.can_speak
        ? `<span>${escapeHtml(language.speech_voice)}</span>`
        : '<span class="novoice">no voice installed</span>';

      card.innerHTML = `
        <div class="lang-native${language.rtl ? " rtl" : ""}">${escapeHtml(language.native)}</div>
        <div class="lang-english">${escapeHtml(language.name)}</div>
        <div class="lang-meta">${tier}<span>${language.intent_count} commands</span>${voice}</div>
      `;

      if (language.speech_hint) card.title = language.speech_hint;

      card.addEventListener("click", () => selectLanguage(language));
      grid.appendChild(card);
    });
  }

  async function selectLanguage(language) {
    try {
      const result = await api("/api/i18n/select", {
        method: "POST",
        body: JSON.stringify({ code: language.code }),
      });

      langState.selected = result.selected;

      document.querySelectorAll(".lang-card").forEach((card) => {
        card.classList.toggle("on", card.dataset.code === result.selected);
      });

      renderCoverage(result.selected);

      // Speech recognition follows the choice immediately.
      if (window.HarmonyVoice && window.HarmonyVoice.setLanguage) {
        window.HarmonyVoice.setLanguage(result.selected);
      }

      window.dispatchEvent(
        new CustomEvent("harmony:language", { detail: { code: result.selected } })
      );

      if (window.toast) {
        window.toast(`${language.native} — ${result.coverage.label}.`);
      }
    } catch (error) {
      if (window.toast) window.toast(error.message);
    }
  }

  function renderCoverage(code) {
    const language = langState.all.find((entry) => entry.code === code);
    if (!language) return;

    const name = $("langCoverageName");
    const label = $("langCoverageLabel");
    const chips = $("langCoverageChips");

    if (name) name.textContent = language.name;
    if (label) {
      label.textContent = `${language.coverage_label}. ${language.intent_count} recognised commands.`;
    }

    if (chips) {
      chips.innerHTML = "";
      const intents = (language.intents || []).slice().sort();
      intents.forEach((intent) => {
        const chip = document.createElement("span");
        chip.className = "chip";
        chip.textContent = intent.replace(/_/g, " ");
        chips.appendChild(chip);
      });

      if (!intents.length) {
        chips.innerHTML = '<span class="chip">English only</span>';
      }
    }
  }

  // ── Scholar ────────────────────────────────────────────────────────────

  const EXAMPLES = [
    "what is entropy",
    "who is Ibn Khaldun",
    "what is the speed of light",
    "formula for the ideal gas law",
    "what is a black hole",
    "when was the Battle of Badr",
    "what is opportunity cost",
    "what is the periodic table",
  ];

  async function loadScholar() {
    if (!$("scholarStats")) return;

    try {
      const [stats, domains] = await Promise.all([
        api("/api/scholar/stats"),
        api("/api/scholar/domains"),
      ]);

      renderStats(stats.stats);
      renderDomains(domains.domains || []);
    } catch (error) {
      const target = $("scholarStats");
      if (target) target.innerHTML = `<p class="muted">${escapeHtml(error.message)}</p>`;
    }

    renderExamples();
  }

  function renderStats(stats) {
    const target = $("scholarStats");
    if (!target) return;

    const order = [
      ["elements", "elements"],
      ["constants", "constants"],
      ["equations", "equations"],
      ["terms", "definitions"],
      ["events", "dated events"],
      ["figures", "people"],
      ["domains", "fields"],
      ["zodiac", "zodiac signs"],
    ];

    target.innerHTML = order
      .filter(([key]) => stats[key] !== undefined)
      .map(
        ([key, label]) =>
          `<div class="stat-tile"><div class="stat-num">${stats[key]}</div><div class="stat-label">${label}</div></div>`
      )
      .join("");
  }

  function renderDomains(domains) {
    const grid = $("domainGrid");
    if (!grid) return;

    grid.innerHTML = "";

    domains.forEach((domain) => {
      const card = document.createElement("div");
      card.className = "domain-card";
      card.innerHTML = `
        <div class="domain-name">${escapeHtml(domain.name)}</div>
        <div class="domain-tag">${escapeHtml(domain.tagline)}</div>
      `;
      card.addEventListener("click", () => showDomain(domain));
      grid.appendChild(card);
    });
  }

  function showDomain(domain) {
    const panel = $("domainDetail");
    if (!panel) return;

    panel.hidden = false;
    $("domainDetailName").textContent = domain.name;
    $("domainDetailTagline").textContent = domain.tagline;
    $("domainDetailStudies").textContent = domain.studies;

    const branches = $("domainDetailBranches");
    branches.innerHTML = "";
    (domain.branches || []).forEach((branch) => {
      const chip = document.createElement("span");
      chip.className = "chip";
      chip.textContent = branch;
      branches.appendChild(chip);
    });

    const figures = $("domainDetailFigures");
    const list = domain.figures || [];
    figures.innerHTML = list.length
      ? "<h4 style='font-size:12px;margin-bottom:6px;color:#9fb6ff'>People</h4>" +
        list
          .map(
            (figure) =>
              `<div class="figure-line"><b>${escapeHtml(figure.name)}</b> — ${escapeHtml(figure.known)}</div>`
          )
          .join("")
      : '<p class="muted">No figures recorded for this field.</p>';

    if (domain.note) {
      figures.innerHTML += `<p class="hint" style="margin-top:12px">${escapeHtml(domain.note)}</p>`;
    }

    panel.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function renderExamples() {
    const target = $("scholarExamples");
    if (!target) return;

    target.innerHTML = "";
    EXAMPLES.forEach((example) => {
      const chip = document.createElement("span");
      chip.className = "chip act";
      chip.textContent = example;
      chip.addEventListener("click", () => {
        const input = $("scholarAsk");
        if (input) input.value = example;
        askScholar(example);
      });
      target.appendChild(chip);
    });
  }

  async function askScholar(question) {
    const input = $("scholarAsk");
    const text = (question || (input && input.value) || "").trim();
    if (!text) return;

    const panel = $("scholarAnswer");
    if (!panel) return;

    panel.hidden = false;
    panel.className = "scholar-answer";
    panel.textContent = "Looking…";

    try {
      const result = await api("/api/scholar/ask", {
        method: "POST",
        body: JSON.stringify({ question: text }),
      });

      if (!result.answered) {
        panel.className = "scholar-answer miss";
        panel.innerHTML = `<div>${escapeHtml(result.spoken)}</div>`;
        return;
      }

      panel.className = "scholar-answer";
      panel.innerHTML = `
        <div class="sa-title">${escapeHtml(result.title || "")}</div>
        <div>${escapeHtml(result.text)}</div>
        <span class="sa-source">${escapeHtml(result.source || "")}${
        result.domain ? " · " + escapeHtml(result.domain) : ""
      }</span>
      `;

      // Speak it, if the page is being used by voice.
      if (window.speakInBrowser && !result.os_voice_used) {
        window.speakInBrowser(result.text);
      }
    } catch (error) {
      panel.className = "scholar-answer miss";
      panel.textContent = error.message;
    }
  }

  // ── wiring ─────────────────────────────────────────────────────────────

  function wire() {
    const filter = $("langFilter");
    if (filter) {
      filter.addEventListener("input", () => {
        langState.filter = filter.value;
        renderLanguages();
      });
    }

    const askBtn = $("btnScholarAsk");
    if (askBtn) askBtn.addEventListener("click", () => askScholar());

    const askInput = $("scholarAsk");
    if (askInput) {
      askInput.addEventListener("keydown", (event) => {
        if (event.key === "Enter") askScholar();
      });
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", wire);
  } else {
    wire();
  }

  window.HarmonyStudy = { loadLanguages, loadScholar, askScholar };
})();
