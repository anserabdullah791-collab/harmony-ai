# Harmony AI

**Harmony** is Abdullah Anser's personal AI assistant.
She runs locally on a MacBook as a server, listens for his voice, and acts **only** on his command.

---

## Who Harmony is

- Harmony was created by **Abdullah Anser**, who is her boss, creator and owner.
- She is warm, friendly and direct. She speaks plainly and never pretends to be human.
- She **only** acts when Abdullah tells her to. No background actions, no surprises.
- Every command is logged. Every risky action needs confirmation.

---

## What Harmony can do

| Skill | Description | Risk |
|---|---|---|
| `google_search` | Search the web and return the top results | low |
| `web_reader` | Open a URL and read its contents back to you | low |
| `downloader` | Download a file from a URL to `~/Downloads/Harmony` | medium |
| `terminal` | Run a shell command on the MacBook | high |
| `system` | Volume, mute, sleep, lock, screenshots, open apps | medium |
| `files` | List, read and search local files | medium |
| `memory` | Remember and recall personal facts | low |

Beyond talking, Harmony is a working development environment and a hardened
personal server. Three capabilities sit alongside the skills:

| Capability | What it does |
|---|---|
| **Forge** | Writes, edits, runs and previews code in 35 languages, in the dashboard |
| **Self** | Reads her own source, proposes a change, shows the diff, applies it safely |
| **Fortress** | Rate limiting, token auth, LAN-only access, injection screening, secret scanning, tamper detection |

High and medium risk skills require an explicit spoken confirmation
(*"yes, do it"*) unless **Trust Mode** is enabled in the dashboard.

---

## Voice only

Harmony is a **voice-first** assistant.

- She listens through the microphone.
- She answers out loud using the native macOS `say` voice.
- She will only execute a command that arrived through the **voice channel**.

Typing in the dashboard is for **settings and configuration** only, never for
issuing commands — unless you turn off `voice_only` in settings.

---

## She opens for one voice

Harmony can learn your voice and refuse everyone else.

Enrolment stores a few embeddings of your voice. After that, every spoken
command is checked before Harmony acts:

| Speaker | Similarity |
|---|---|
| Abdullah (same person) | ~0.98 |
| A different male voice | 0.42 – 0.64 |
| A female voice | ~0.41 |

The default threshold is **0.80**, which sits in the empty gap between the two
groups. Say the wrong thing to Harmony and she answers:

> I heard someone, but that voice isn't yours. I'm staying locked.

She re-locks herself after 15 minutes of silence, and you can lock her by voice
any time — just say **"lock"**.

The voiceprint never leaves the Mac. It lives in `harmony/data/voiceprint.json`
with `0600` permissions.

**To enrol:** open the dashboard → **Voice** → *Record sample* three times.

---

## Quick start (MacBook)

```bash
git clone https://github.com/anserabdullah791-collab/harmony-ai.git
cd harmony-ai
./install.sh
./run.sh
```

`install.sh` fetches the 26 MB speaker model and creates a TLS certificate.
`run.sh` prints two addresses:

```
This Mac     https://localhost:8420
Your phone   https://192.168.1.24:8420
```

---

## Using Harmony on your phone

Harmony runs on the Mac. The phone is just a remote screen — everything she
does still happens on the Mac, and the voiceprint stays there.

1. Connect the phone to the same Wi-Fi as the Mac.
2. Start Harmony with `./run.sh`. It prints the phone address.
3. Open that address on the phone, or scan the QR code in the dashboard under
   **Phone**.
4. The browser warns about the certificate — choose **Advanced**, then
   **Proceed**. This is Harmony's own certificate, created on your Mac.
5. Allow the microphone.
6. Add Harmony to your home screen. She then opens full-screen like an app.

**Why the warning?** Mobile browsers only allow microphone access over HTTPS.
Harmony generates its own certificate so the microphone works without sending
anything to a third party. On iPhone you can install the certificate once from
**Phone → Install certificate** and trust it in Settings → General → About →
Certificate Trust Settings; after that the warning stops.

---

## Run as a permanent server on macOS

`install.sh` can register Harmony as a launch agent so she starts automatically
at login and keeps running in the background:

```bash
./install.sh --service
```

Stop or remove the service any time:

```bash
./run.sh --uninstall-service
```

---

## Dashboard

The dashboard at `http://localhost:8420` gives you:

1. **Console** — everything Harmony hears and says, in real time
2. **Forge** — project tree, code editor, generate, run, preview
3. **Self** — propose a change to her own source, review the diff, apply, roll back, commit
4. **Fortress** — security posture, access token, threat log, snippet scanner
5. **Voice** — enrol your voiceprint, test it, set strictness
6. **Phone** — QR code, LAN address, certificate install
7. **Settings** — name, voice, personality, permissions, model keys
8. **Skills** — enable or disable individual capabilities
9. **Memory** — what she remembers about you
10. **Audit** — every action Harmony has ever taken
11. **Shutdown** — stop Harmony cleanly

---

## Architecture

```
Phone / Mac browser  (voice + dashboard)
        |  HTTPS + WebSocket
        v
FastAPI server  -->  Voice gate  -->  Agent core  -->  Skills
        |                 |                 |
        |                 |                 +-- personality.py  (who Harmony is)
        |                 |                 +-- brain.py        (intent -> action)
        |                 |                 +-- memory.py       (conversation + facts)
        |                 |
        |                 +-- voice/fbank.py       (log-mel features)
        |                 +-- voice/encoder.py     (WeSpeaker ONNX, 256-d)
        |                 +-- voice/voiceprint.py  (enrol + verify)
        |
        +-- server/network.py   (LAN address, TLS certificate, QR)
        +-- security/guard.py   (permissions, confirmation, allowlists)
        +-- security/audit.py   (append-only log)
```

A spoken command travels: microphone → WAV → speaker embedding → compare with
the enrolled voiceprint → only then does the transcript reach the agent.

---

## Forge — where Harmony builds software

Forge is a development environment inside the dashboard, in the spirit of a
code editor rather than a chat window.

- **Projects** live under `~/HarmonyForge`, each in its own folder.
- **Templates**: website, web app, FastAPI service, Python program, empty.
- **Editor** with a file tree, line numbers, syntax checking and save.
- **Generate**: describe what you want, Harmony proposes files, you review them,
  then press *Write files*. Nothing lands on disk before you approve it.
- **Run**: executes the entry file with a hard timeout and shows the output.
  Static sites open in a preview instead.
- **Check / Explain / Fix**: compile without running, get a plain-language
  walkthrough, or have a broken file repaired.

**35 languages** are recognised: Python, JavaScript, TypeScript, JSX, Vue,
Svelte, Go, Rust, Java, Kotlin, C#, C, C++, PHP, Ruby, Elixir, Swift, Dart, R,
Lua, SQL, GraphQL, HTML, CSS, SCSS, JSON, YAML, TOML, XML, Markdown, Bash,
PowerShell, Dockerfile, Terraform and nginx config.

Code quality depends on a model. Without `OPENAI_API_KEY` or
`ANTHROPIC_API_KEY` Harmony still scaffolds working projects from her built-in
templates, and says plainly that it is a scaffold rather than pretending it is
custom code.

---

## Self — Harmony changing her own code

This is the capability that needs the most care, so it is the most restricted.

1. You describe a change in plain language.
2. Harmony reads her own source and proposes complete replacement files.
3. You see a real diff, file by file, with line counts.
4. On **Apply**, she:
   - copies every affected file into `harmony/data/backups/<timestamp>/`
   - writes the new contents
   - compiles every touched Python file
   - **rolls the whole change back if any file fails to compile**
   - refreshes her source fingerprint
5. A restart loads the new code.
6. **Push to GitHub** is a separate, explicit step with its own commit message.

Three files are permanently off limits to her own edits, because they are the
checks on her behaviour:

```
selfmod/patcher.py      the self-update rules themselves
security/guard.py       permission and confirmation logic
security/hardening.py   the defence layer
```

If a proposal touches one of those, she refuses and tells you why.

---

## Fortress — defending the machine

Harmony runs on a laptop and holds a terminal, which makes her worth attacking.
The defence layer does not trust anything arriving from outside:

| Defence | What it stops |
|---|---|
| Rate limiting | 120 requests per minute per client, then 429 |
| Access token | Optional `x-harmony-token` header required on every call |
| LAN-only mode | Refuses any request routed in from the open internet |
| Instruction screening | Blocks prompt injection, prompt extraction, jailbreak framing and credential-theft phrasing |
| Secret scanning | Refuses to save a file containing what looks like an API key or private key |
| Tamper detection | SHA-256 fingerprint of her own source, checked at startup |
| Run timeout | Executed code is killed after 45 seconds |
| Security headers | CSP, nosniff, frame options, referrer policy on every response |

Everything blocked is written to `harmony/data/threats.jsonl` and shown in the
dashboard under **Fortress**.

**An honest limit:** this is strong hygiene for a personal machine on a home
network. It is not a certified security product, and no local assistant can
truthfully promise that no other AI will ever get in. What it does promise is
that nothing gets in quietly — every refusal is logged and visible.

---

## Safety model

Harmony is deliberately conservative:

1. **Command source check** — only the voice channel can issue commands.
2. **Risk gating** — `terminal`, `downloader` and `files` require confirmation.
3. **Denylist** — destructive system-level commands are refused outright,
   even in Trust Mode.
4. **Workspace sandbox** — file and download operations are confined to
   `~/Downloads/Harmony` and the configured workspace.
5. **Audit trail** — every command, every result, every refusal is written to disk.
6. **No ambient behaviour** — Harmony never acts without a spoken instruction.

---

## Configuration

All settings live in `harmony/config.json`, editable from the dashboard.

```json
{
  "owner_name": "Abdullah Anser",
  "assistant_name": "Harmony",
  "voice_only": true,
  "trust_mode": false,
  "voice": "Samantha",
  "speech_rate": 175,
  "llm_provider": "none",
  "skills": {
    "google_search": true,
    "web_reader": true,
    "downloader": true,
    "terminal": true,
    "system": true,
    "files": true
  }
}
```

Optional API keys go in `.env` (never committed):

```
OPENAI_API_KEY=
ANTHROPIC_API_KEY=
SERPER_API_KEY=
```

Without a key, Harmony falls back to a built-in rule-based intent parser,
so she still works offline.

---

## Licence

Private personal project. Built by Abdullah Anser.
