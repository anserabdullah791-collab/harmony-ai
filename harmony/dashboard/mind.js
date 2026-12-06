/*
 * Mind — the dashboard side of harmony/mind.
 *
 * The point of this page is not decoration. It is that every claim she makes
 * about herself can be checked here: the numbers behind the feeling, the
 * candidates behind the answer, the lessons behind the regret.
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

  let loaded = false;

  async function api(path, options) {
    const response = await fetch(path, options);
    if (!response.ok) throw new Error("HTTP " + response.status);
    return response.json();
  }

  // -- feeling -----------------------------------------------------------

  function renderFeeling(data) {
    const feeling = data.feeling || {};
    const pct = (value, low, high) =>
      Math.max(0, Math.min(100, ((value - low) / (high - low)) * 100));

    const valence = Number(feeling.valence || 0);
    const arousal = Number(feeling.arousal || 0);
    const dominance = Number(feeling.dominance || 0);

    $("mindFeeling").innerHTML = `
      <div class="mf-top">
        <div class="mf-name">${esc(feeling.emotion || "unknown")}</div>
        <div class="mf-intensity">intensity ${Math.round((feeling.intensity || 0) * 100)}%</div>
      </div>
      <div class="mf-said">${esc(data.said || "")}</div>
      <div class="mf-dims">
        <div class="mf-dim">
          <div class="mf-dim-label"><span>valence</span><span>${valence.toFixed(2)}</span></div>
          <div class="mf-track"><div class="mf-fill ${valence < 0 ? "neg" : ""}" style="width:${pct(valence, -1, 1)}%"></div></div>
        </div>
        <div class="mf-dim">
          <div class="mf-dim-label"><span>arousal</span><span>${arousal.toFixed(2)}</span></div>
          <div class="mf-track"><div class="mf-fill" style="width:${pct(arousal, 0, 1)}%"></div></div>
        </div>
        <div class="mf-dim">
          <div class="mf-dim-label"><span>dominance</span><span>${dominance.toFixed(2)}</span></div>
          <div class="mf-track"><div class="mf-fill" style="width:${pct(dominance, 0, 1)}%"></div></div>
        </div>
      </div>
      <div class="mf-meters">
        <div class="mf-meter">
          <div class="mf-meter-value">${Math.round((data.trust || 0) * 100)}%</div>
          <div class="mf-meter-label">trust in you</div>
        </div>
        <div class="mf-meter">
          <div class="mf-meter-value">${Math.round((data.familiarity || 0) * 100)}%</div>
          <div class="mf-meter-label">familiarity</div>
        </div>
        <div class="mf-meter">
          <div class="mf-meter-value">${Math.round((data.energy || 0) * 100)}%</div>
          <div class="mf-meter-label">energy</div>
        </div>
      </div>
    `;
  }

  function renderDrives(data) {
    const drives = data.drives || {};
    const loudest = (data.loudest || {}).drive || "";

    $("mindDrives").innerHTML = Object.keys(drives)
      .map((name) => {
        const value = Number(drives[name] || 0);
        return `
          <div class="mind-drive ${name === loudest ? "is-loud" : ""}">
            <div class="mind-drive-name">${esc(name)}</div>
            <div class="mind-drive-track">
              <div class="mind-drive-fill" style="width:${Math.round(value * 100)}%"></div>
            </div>
            <div class="mind-drive-value">${value.toFixed(2)}</div>
          </div>`;
      })
      .join("");

    $("mindDriveSaid").textContent = data.drive_said || "";
  }

  // -- thinking ----------------------------------------------------------

  function renderTrace(result) {
    const thought = result.thought || {};
    const considered = thought.considered || [];

    if (!considered.length) {
      $("mindTrace").innerHTML =
        `<div class="mt-answer">${esc(result.reply || "")}</div>`;
      return;
    }

    const rows = considered
      .map((candidate) => {
        const win = candidate.option === thought.chosen;
        return `
          <div class="mt-row ${win ? "win" : ""}">
            <div>
              <div class="mt-name">${esc(candidate.option.replace(/_/g, " "))}</div>
              <div class="mt-bar"><i style="width:${Math.round((candidate.score || 0) * 100)}%"></i></div>
            </div>
            <div class="mt-score">${(candidate.score || 0).toFixed(2)}</div>
          </div>`;
      })
      .join("");

    $("mindTrace").innerHTML = `
      <div class="mt-answer">${esc(result.reply || "")}</div>
      <div class="mt-why">confidence ${Math.round((thought.confidence || 0) * 100)}% · ${esc(thought.why || "")}</div>
      ${rows}
    `;
  }

  async function askMind() {
    const input = $("mindQuestion");
    const question = (input.value || "").trim();
    if (!question) return;

    $("mindTrace").innerHTML = `<p class="muted">Thinking…</p>`;
    try {
      const result = await api("/api/mind/think", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question }),
      });
      renderTrace(result);
      refresh();
    } catch (err) {
      $("mindTrace").innerHTML =
        `<p class="muted">Could not reach her mind. ${esc(err.message)}</p>`;
    }
  }

  // -- tastes ------------------------------------------------------------

  function renderTastes(data) {
    const tastes = (data.tastes || {}).tastes || [];
    $("mindFavSaid").textContent = data.summary || "";

    const shown = tastes
      .filter((taste) => Number(taste.strength || 0) >= 0.55)
      .slice(0, 14);

    $("mindTastes").innerHTML = shown
      .map((taste) => `
        <div class="mind-taste ${taste.stance === "dislike" ? "dislike" : ""}">
          <div class="mind-taste-dot"></div>
          <div class="mind-taste-body">
            <div class="mind-taste-text">${esc(taste.item)}</div>
            ${taste.reason ? `<div class="mind-taste-reason">${esc(taste.reason)}</div>` : ""}
          </div>
          <div class="mind-taste-origin">${esc(taste.origin)}</div>
        </div>`)
      .join("");
  }

  // -- regret ------------------------------------------------------------

  function renderRegret(data) {
    const stats = data.stats || {};
    $("mindRegretStats").innerHTML = `
      <div class="mf-meter">
        <div class="mf-meter-value">${stats.settled || 0}</div>
        <div class="mf-meter-label">judged</div>
      </div>
      <div class="mf-meter">
        <div class="mf-meter-value">${stats.lessons || 0}</div>
        <div class="mf-meter-label">lessons</div>
      </div>
      <div class="mf-meter">
        <div class="mf-meter-value">${(stats.average_regret || 0).toFixed(2)}</div>
        <div class="mf-meter-label">avg regret</div>
      </div>
      <div class="mf-meter">
        <div class="mf-meter-value">${(stats.worst || 0).toFixed(2)}</div>
        <div class="mf-meter-label">worst</div>
      </div>`;

    $("mindRegretSaid").textContent = data.said || "";

    const lessons = data.lessons || [];
    $("mindLessons").innerHTML = lessons.length
      ? lessons
          .map((lesson) => `<div class="mind-lesson">${esc(lesson.lesson)}</div>`)
          .join("")
      : `<div class="mind-lesson">Nothing judged yet. She has to commit to something and be wrong first.</div>`;
  }

  // -- story -------------------------------------------------------------

  function renderStory(data) {
    $("mindWho").textContent = data.who || "";
    $("mindChanged").textContent = data.changed || "";
    $("mindAboutHim").textContent = data.about_him || "";

    const milestones = (data.story || {}).milestones || [];
    $("mindMilestones").innerHTML = milestones
      .slice(0, 10)
      .map((milestone) => {
        const when = String(milestone.at || "").slice(0, 16).replace("T", " ");
        return `
          <div class="mind-milestone">
            <div class="mind-milestone-title">${esc(milestone.title)}</div>
            <div class="mind-milestone-when">${esc(when)}</div>
          </div>`;
      })
      .join("");
  }

  function renderThoughts(thoughts) {
    const list = thoughts || [];
    $("mindThoughts").innerHTML = list.length
      ? list
          .slice()
          .reverse()
          .map((thought) => `
            <div class="mind-thought">
              <div class="mind-thought-q">${esc(thought.question)}</div>
              <div class="mind-thought-meta">
                <span>chose ${esc(String(thought.chosen || "").replace(/_/g, " "))}</span>
                <span>${Math.round((thought.confidence || 0) * 100)}% sure</span>
                <span>${esc(String(thought.at || "").slice(11, 16))}</span>
              </div>
              <div class="mind-thought-why">${esc(thought.why)}</div>
            </div>`)
          .join("")
      : `<p class="muted">She hasn't had to think about anything yet.</p>`;
  }

  // -- load --------------------------------------------------------------

  async function refresh() {
    try {
      const [feelings, favourites, regrets, story, thoughts] = await Promise.all([
        api("/api/mind/feelings"),
        api("/api/mind/favourites"),
        api("/api/mind/regrets"),
        api("/api/mind/story"),
        api("/api/mind/thoughts"),
      ]);

      renderFeeling(feelings);
      renderDrives(feelings);
      renderTastes(favourites);
      renderRegret(regrets);
      renderStory(story);
      renderThoughts(thoughts.thoughts);
    } catch (err) {
      $("mindFeeling").innerHTML =
        `<p class="muted">Her mind is not answering. ${esc(err.message)}</p>`;
    }
  }

  function init() {
    if (loaded) return;
    loaded = true;

    const button = $("mindAskBtn");
    const input = $("mindQuestion");
    if (button) button.addEventListener("click", askMind);
    if (input) {
      input.addEventListener("keydown", (event) => {
        if (event.key === "Enter") askMind();
      });
    }
    refresh();
  }

  window.HarmonyMind = { init, refresh };
})();
