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

## Quick start (MacBook)

```bash
git clone https://github.com/anserabdullah791-collab/harmony-ai.git
cd harmony-ai
./install.sh
./run.sh
```

Then open **http://localhost:8420** in Chrome or Safari.

Grant microphone permission when the browser asks.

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

1. **Live console** — everything Harmony hears and says, in real time
2. **Wake / mute controls** — start or stop listening
3. **Settings editor** — name, voice, personality, permissions, API keys
4. **Trust Mode toggle** — skip confirmations for trusted skills
5. **Skill toggles** — enable or disable individual capabilities
6. **Audit log** — every action Harmony has ever taken
7. **Shutdown** — stop Harmony cleanly

---

## Architecture

```
Browser (voice + dashboard)
        |  WebSocket
        v
FastAPI server  -->  Agent core  -->  Skills
        |                 |
        |                 +-- personality.py   (who Harmony is)
        |                 +-- brain.py         (intent -> action)
        |                 +-- memory.py        (conversation + facts)
        |
        +-- security/guard.py   (permissions, confirmation, allowlists)
        +-- security/audit.py   (append-only log)
```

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
