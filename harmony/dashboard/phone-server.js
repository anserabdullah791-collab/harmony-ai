/* Phone mode — Harmony running on the phone itself, unlocked by the phone's
   own fingerprint sensor through WebAuthn. */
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

  const b64urlToBuf = (s) => {
    const pad = s + "=".repeat((4 - (s.length % 4)) % 4);
    const raw = atob(pad.replace(/-/g, "+").replace(/_/g, "/"));
    return Uint8Array.from(raw, (c) => c.charCodeAt(0));
  };
  const bufToB64url = (buf) => {
    const bytes = new Uint8Array(buf);
    let bin = "";
    for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  };

  function supported() {
    return !!(window.PublicKeyCredential && navigator.credentials);
  }

  async function load() {
    try {
      const [report, auth] = await Promise.all([
        api("/api/phone/report"),
        api("/api/phone/webauthn/status"),
      ]);

      $("pmMode").textContent = report.phone_mode ? "Phone mode: on" : "Phone mode: off";
      $("pmMode").className = "cam-state " + (report.phone_mode ? "on" : "off");
      $("pmWhere").textContent = report.termux
        ? "Running inside Termux on the phone."
        : "Running on a computer.";
      $("pmEngine").textContent = report.voiceprint_engine;

      $("pmBind").textContent = `${report.host}:8420${report.https ? " https" : " http"}`;

      $("pmFingerprint").textContent = auth.enrolled
        ? `Enrolled${auth.credentials[0] && auth.credentials[0].created_at ? " on " + auth.credentials[0].created_at.slice(0, 10) : ""}`
        : "Not enrolled";
      $("pmFingerprint").className = "cam-state " + (auth.enrolled ? "on" : "off");

      $("pmForget").style.display = auth.enrolled ? "" : "none";
      $("pmEnrol").style.display = auth.enrolled ? "none" : "";
      $("pmHint").textContent = report.hint || "";

      $("pmLimits").innerHTML = (report.limits || [])
        .map((l) => `<div class="pm-limit">${esc(l)}</div>`).join("");

      const onPhone = report.phone_mode;
      $("pmWarn").style.display = onPhone ? "none" : "";
    } catch (e) {
      $("pmMode").textContent = esc(e.message);
    }
  }

  async function enrol() {
    if (!supported()) {
      $("pmMsg").textContent = "This browser has no fingerprint support. Use Chrome on the phone.";
      return;
    }
    $("pmMsg").textContent = "Waiting for your finger…";
    try {
      const opts = await api("/api/phone/webauthn/register/begin", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: "Abdullah" }),
      });
      const pk = opts.publicKey;
      pk.challenge = b64urlToBuf(pk.challenge);
      pk.user.id = b64urlToBuf(pk.user.id);

      const cred = await navigator.credentials.create({ publicKey: pk });
      const res = await api("/api/phone/webauthn/register/finish", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          clientDataJSON: bufToB64url(cred.response.clientDataJSON),
          attestationObject: bufToB64url(cred.response.attestationObject),
        }),
      });
      $("pmMsg").textContent = res.message || "Enrolled.";
      load();
    } catch (e) {
      $("pmMsg").textContent = e.name === "NotAllowedError"
        ? "No finger was presented." : esc(e.message);
    }
  }

  async function unlockWithFingerprint() {
    if (!supported()) {
      $("pmMsg").textContent = "This browser has no fingerprint support.";
      return;
    }
    $("pmMsg").textContent = "Waiting for your finger…";
    try {
      const begin = await api("/api/phone/webauthn/assert/begin", { method: "POST" });
      if (!begin.ok) { $("pmMsg").textContent = begin.message; return; }

      const pk = begin.publicKey;
      pk.challenge = b64urlToBuf(pk.challenge);
      pk.allowCredentials = (pk.allowCredentials || []).map((c) => ({
        ...c, id: b64urlToBuf(c.id),
      }));

      const assertion = await navigator.credentials.get({ publicKey: pk });
      const res = await api("/api/phone/webauthn/assert/finish", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          clientDataJSON: bufToB64url(assertion.response.clientDataJSON),
          authenticatorData: bufToB64url(assertion.response.authenticatorData),
          signature: bufToB64url(assertion.response.signature),
          rawId: bufToB64url(assertion.rawId),
        }),
      });
      $("pmMsg").textContent = res.ok ? "Unlocked." : res.message;
      if (res.ok && window.HarmonyApp && window.HarmonyApp.refreshStatus) {
        window.HarmonyApp.refreshStatus();
      }
    } catch (e) {
      $("pmMsg").textContent = e.name === "NotAllowedError"
        ? "No finger was presented." : esc(e.message);
    }
  }

  async function forget() {
    if (!confirm("Remove the fingerprint? She will fall back to the voiceprint.")) return;
    await api("/api/phone/webauthn", { method: "DELETE" });
    load();
  }

  function init() {
    if (started) return;
    started = true;
    $("pmEnrol").addEventListener("click", enrol);
    $("pmUnlock").addEventListener("click", unlockWithFingerprint);
    $("pmForget").addEventListener("click", forget);
    load();
  }

  window.HarmonyPhoneServer = { init, refresh: load };
})();
