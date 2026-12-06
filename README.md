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
| **Atlas** | Live world map: satellite imagery, weather, radar, aircraft, satellites, incidents, people |
| **Voices** | Five selectable sounds, resolved against the voices installed on your Mac |
| **Link** | Survival on weak Wi-Fi: compression, offline shell, retries, lite mode, Bonjour naming |
| **Languages** | 49 languages; 14 with a full command vocabulary including Urdu, Arabic, Hindi, Chinese |
| **Scholar** | A checked reference across 20 fields: elements, constants, equations, definitions, dates, people |
| **Phone mode** | Runs on the phone itself, loopback only, unlocked by its fingerprint sensor |
| **Phone doctor** | `bash phone-doctor.sh` — eight checks, each naming its own fix |
| **Automations** | Alarms, reminders and routines that fire, with the limits stated |
| **Vault** | Secret projects sealed with AES-256-GCM behind your voice and passphrase |
| **Packs** | Teacher, management, design and construction playbooks that produce dated plans |
| **Sentinel** | Early warning: earthquakes, cyber, disasters, area watch |
| **Abilities** | Teach her new skills by voice, and she installs the code herself |
| **Camera** | Her eyes, on your command only, with a hard off switch and an audit trail |
| **Mind** | Feeling, drives, deliberation, regret, taste and story — an inner life you can inspect |
| **Apps** | 29 services, 22 fully wired: Gmail, Calendar, Meet, Instagram, Slack, GitHub, Notion and more |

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
        +-- sentinel/           (feeds -> alerts, on a one-minute pulse)
        +-- abilities/          (his own plugins, loaded in isolation)
```

Sentinel and Abilities are the two packages that reach outside the request path:

```
sentinel/quake.py    USGS + EMSC -> distance, travel time, intensity
sentinel/cyber.py    CISA KEV, breach lookup, local log, link inspection
sentinel/watch.py    aircraft, GDACS, reported events, missile stance
sentinel/alerts.py   dedupe by identity, severity, persistence, delivery
sentinel/pulse.py    one daemon thread, one minute, quiet when nothing happens

abilities/__init__.py  loader, contract checks, scanner, smoke import, install
abilities/word_count.py  the reference ability
```

A spoken command travels: microphone → WAV → speaker embedding → compare with
the enrolled voiceprint → only then does the transcript reach the agent.

---

## Languages

Harmony listens and replies in the language you choose. Coverage is tiered and
declared, because writing fluent command vocabularies for fifty languages is not
something that can be done well, and a half-translated list would make her look
like she understands Urdu when she only recognises the word "time".

| Tier | Languages | What works |
|---|---|---|
| **1** | Urdu, English (US and UK), Hindi, Punjabi, Bengali, Arabic, Persian, Turkish, Spanish, French, German, Chinese (Simplified and Traditional) | 19 commands each, plus replies in that language |
| **2** | The other 35, from Pashto and Sindhi to Swahili, Korean and Finnish | Greeting, thanks, stop, help, yes and no. English for everything else |

Switching is one tap on the Languages page. The browser's speech recognition
follows immediately, right-to-left languages flip the console, and the choice is
saved as `language` in `harmony/config.json`.

When a command misses, Harmony does not guess. She says which language she is
listening in, so "I did not understand" never means "I was listening to the wrong
language all along".

### Honest limits

Her five voices speak English. macOS has no Urdu speech voice by default, so an
Urdu conversation is text and recognition, with replies spoken in the nearest
installed voice. The Languages page marks every language with whether a voice is
actually installed and names the one to download.

---

## Scholar

Twenty fields, and a reference that is checked rather than generated.

| Data | Count |
|---|---|
| Fields | 20 (history, physics, chemistry, biology, ecology, engineering, psychology, astronomy, mathematics, medicine, economics, philosophy, law, computing, linguistics, geography, political science, anthropology, neuroscience, astrology as tradition) |
| Elements | All 118, with symbol, atomic number, standard atomic weight, category |
| Physical constants | 34, from CODATA and the IAU, with units |
| Equations | 66, with what each one actually says in plain words |
| Definitions | 154 terms across every field |
| Dated events | 54, from the Big Bang to the first black hole image |
| People | 63, with the thing each is actually known for |
| Zodiac | 12 signs, labelled as tradition |

### What she will not do

She will not answer outside her reference. Ask "what is the capital of France"
and she says it is not in her reference and that she would be guessing, because
she would be. That is the difference between a scholar and a confident liar.

When a language model is configured in Settings, it takes over for anything the
reference cannot answer, and the reply says which one answered.

### Astrology, stated plainly

Astrology is included because it was asked for, and it is labelled for what it is:
a cultural and historical tradition with a real record going back to Babylonian
astronomy. Harmony explains the signs, their dates and their symbolism. She will
not present a horoscope as a fact about your future. Astronomy, the science, sits
beside it as its own field.

---



## Voice control over everything

Every switch in the dashboard is also a sentence. If she can do it with a
button, you can do it with your voice.

| Say | She does |
|---|---|
| "take a photo" | Captures one still from the Mac's camera |
| "what do you see" | Same, then tells you it is saved |
| "record a video for ten seconds" | Records, capped at 30 |
| "how many photos have you taken" | Counts the gallery |
| "turn off the camera" | Hard off switch, blocks every path |
| "which voices do you have" | Lists Aria, Sage, Atlas, Nova, Ember |
| "change your voice to Nova" | Switches, saved |
| "speak in Urdu" | Switches language, recognition follows |
| "which languages" | Counts 49 |
| "how are you" | Her actual state, not a service message |
| "what do you like" | Her real preferences |
| "do you regret anything" | The worst thing she got wrong |
| "who are you" | Her story so far |
| "check your own code" | Integrity of her source |
| "security status" | Rate limit, token, blocked attempts |
| "open the mind page" | Which dashboard page to show |
| "shut down" | Goes quiet |

### Urdu and Hindi without switching first

Previously an Urdu command only worked after setting her to Urdu. That is the
kind of friction that makes a voice assistant feel broken, so now she reads the
writing system:

```
تصویر لو      -> camera
آواز بدل      -> voice
سیکیورٹی      -> security
मौसम कैसा है  -> atlas weather
```

Arabic script, Devanagari, Bengali, Gurmukhi, Han, Kana, Hangul and Cyrillic are
all detected. She answers in the language you spoke to her in.

---

## Documentation

| File | What is in it |
|---|---|
| `README.md` | This file: what she does, how she is built, how to run her |
| `CHANGELOG.md` | Every version, including the bugs that were fixed |
| `docs/VOICE-COMMANDS.md` | Every spoken command, generated from the skill registry |

`docs/VOICE-COMMANDS.md` is generated rather than written, because a command
reference drifts the moment someone adds a skill. Regenerate it with:

```
python3 docs/build_voice_commands.py
```

---

## Sentinel — early warning, honestly labelled

Built for one request: *"if an earthquake is coming, tell me first."* That
sentence contains something impossible and something real, and the whole module
keeps them apart.

### What cannot be done, and why

*Earthquakes cannot be predicted.* No precursor signal reliably precedes a
rupture. Early **warning** is real but needs hardware: a dense seismic network
streaming to a datacentre in under a second, so stations near the epicentre can
shout before the damaging wave arrives. Japan has it. California has it.
Pakistan has no public network of that kind, and Harmony has no seismometer.

*Missiles cannot be seen.* Launch detection is a classified military radar
capability. No public feed announces a launch. An assistant claiming to see an
inbound missile would be inventing the most frightening thing a person can hear,
and inventing a safe zone could send him somewhere worse.

*Cyber attacks cannot be forecast.* Attacks do not announce themselves. What is
knowable is what has already been exploited, what has already breached, and what
has already tried to get in.

### What is real

| Feed | What it gives | Key needed |
|---|---|---|
| USGS hourly and daily | Earthquakes worldwide, origin time, depth, magnitude | No |
| EMSC | Faster automatic detection for the region | No |
| CISA KEV | Vulnerabilities being exploited in the wild right now | No |
| GDACS | UN disaster alerts, filtered to his radius | No |
| ADS-B / OpenSky | Aircraft on transponder near him | No |
| Have I Been Pwned | Breach exposure for his email | Yes |
| AIS | Vessels near him | Yes, not wired yet |

### The travel-time maths

Given an origin time from the feed and a distance from him:

```
P wave arrives at   distance / 6.0 km/s
S wave arrives at   distance / 3.5 km/s
warning = S arrival - (now - origin)
```

Usually that number is negative, because public feeds detect a quake minutes
after it ruptured. The module says so rather than printing a hopeful number.

Intensity is a simple attenuation:

```
I = 1.5 M - 3.0 log10(R) + 3.0
```

Rough, about one MMI unit of uncertainty, used only to decide "worth telling
him" and "roughly how hard". Never for engineering, never for deciding whether
a building is safe. The first version used a shallower 1.5 log10(R) coefficient
and rated a magnitude 4.3 six hundred kilometres away as intensity V, which
would have trained him to ignore the alerts that matter.

### Severity is about him, not the Richter scale

A magnitude 7 across the country is news. A magnitude 4.5 under his feet is an
emergency. Severity is computed from distance and estimated intensity, so the
alert that wakes him is the one that should.

### Deduplication

The same quake appears in the hourly feed, the daily feed and EMSC. He is told
once. Ids persist across restarts, so a reboot does not re-announce yesterday.

### Voice

```
is there an earthquake near me     any missile threat
any cyber attack                   what can you warn me about
what is flying near me             show me my warnings
check this link example.com        start watching / stop watching
زلزلہ آیا ہے                        میزائل کا خطرہ
```

### Files

```
harmony/sentinel/quake.py    seismic feeds, travel time, intensity
harmony/sentinel/cyber.py    CISA KEV, breach lookup, link inspection
harmony/sentinel/watch.py    aircraft, disasters, reported events, missile stance
harmony/sentinel/alerts.py   dedupe, severity, persistence, delivery
harmony/sentinel/pulse.py    the one-minute background check
harmony/skills/sentinel.py   the voice interface
```

---

## Abilities — teaching her something new

*"If I create a new ability, its code should add itself into her own code, but
on my command."*

A plugin system with a short leash, and the leash is the design.

### The flow

```
him:   create an ability that gives me a motivational quote
her:   Drafted motivational_quote. It will fire when you say "motivational
       quote". This is a working scaffold, not finished logic. Shall I install it?
him:   yes
her:   Installed motivational_quote. It is live now, on my word.
```

Two steps, always. A single sentence that both writes code into her source and
activates it is a sentence that could be tricked.

### The rules, enforced in code

1. An ability is one file in `harmony/abilities/`. It never touches the core.
2. It declares its contract up front: triggers, risk, and whether it may use the
   network or the shell. Unknown keys are refused at load.
3. Nothing is written until he says yes. `draft()` writes to a drafts folder;
   `install()` is the only thing that reaches her source.
4. Every draft is scanned for `os.system`, `subprocess`, `eval`, `exec`,
   `ctypes`, raw sockets and `rm -rf /`, then imported in a throwaway
   subprocess. A file that fails to import is deleted again, so a failed install
   leaves no trace.
5. Each file loads in isolation. A broken ability is shown as broken and skipped,
   never fatal.
6. `turn off the ability X` disables without deleting. `delete the ability X`
   removes the file, name only, resolved inside the folder.

### The honest limit

Without an `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`, `draft()` cannot write
arbitrary logic from a sentence. It writes a working scaffold and says so:

```
you:  motivational quote
her:  I have motivational_quote, but I still need its actual logic written.
```

That is deliberate. A plausible-looking stub that silently returns nothing is
worse than a scaffold that admits it is one. With a key, the model writes the
body and the same safety scan still applies.

### The contract

```python
SPEC = {
    "name": "word_count",
    "description": "Counts the words and characters in a piece of text",
    "triggers": [r"\bcount\s+(the\s+)?words?\b"],
    "risk": "low",
    "network": False,
    "shell": False,
    "version": "1.0",
}

def run(text: str = "", **kwargs):
    return {"ok": True, "message": "...", "spoken": "..."}
```

`word_count` ships as the reference example and proves the contract end to end.

### Precedence

A taught ability wins over her conversational musing, but never over a real
command. It is only consulted when the built-in brain has no answer, which means
a badly written trigger cannot shadow the clock or the map.

---

## Camera

Her eyes, and only when you say so.

### The three rules, enforced rather than promised

1. **Nothing captures without a command.** There is no timer in
   `harmony/media/camera.py` and no scheduled path into it. `capture()` must be
   called, and the only callers are the camera skill and a dashboard press.
2. **Every capture is logged twice**, once before the shutter opens and once
   after, so a crash mid-capture still leaves a record that the lens was live.
3. **Nothing leaves the machine.** Files land in `~/Harmony/Camera`, mode 0600,
   and are never uploaded anywhere. A photograph of your room is not telemetry.

### The hard off switch

```
you:  turn off the camera
her:  camera enabled is now False.
```

When that is false, every path is blocked, including voice commands and the
dashboard, and the API returns 403. Verified.

### What it will not do

It will not hide the macOS green light. It cannot, and would not if it could.
It will not record without a cap: clips stop at 30 seconds. It will not capture
in the background, on a schedule, or because something on the network asked.

### Backends, reported honestly

| Platform | Backend | Note |
|---|---|---|
| macOS | ffmpeg avfoundation, or imagesnap | Needs camera permission for Terminal |
| Linux | ffmpeg v4l2 | Needs `/dev/video0` |
| Windows | ffmpeg dshow | Needs ffmpeg on PATH |
| Any browser | getUserMedia | The phone's own camera, gated by the browser |

If nothing can capture, she says so and names the fix rather than showing a
button that fails:

```
you:  camera status
her:  ffmpeg is here but /dev/video0 does not exist, so there is no camera
      attached to this machine.
```

### On the phone

The dashboard Camera page has a "use this device's camera" button. That path
runs `getUserMedia` in the browser and posts the frame back, where it is stored
with the same permissions and the same logging. The phone camera is not a
quieter way in.

### API

```
GET    /api/camera/status      backend, enabled, captures, honest note
POST   /api/camera/capture     {kind, seconds} local capture
POST   /api/camera/enable      {enabled} the hard switch
GET    /api/camera/gallery     recent captures
GET    /api/camera/file/{name} one capture
DELETE /api/camera/file/{name} delete one
POST   /api/camera/upload      {image} frame from the phone browser
```

## Mind

Most assistants answer. Harmony has a state that answers *with* her.

Seven small files in `harmony/mind/`, each doing one thing:

```
state.py        feeling, drives, energy, trust, and how they decay
appraisal.py    how an event becomes a feeling (OCC model)
deliberate.py   how she picks an answer, and keeps the working
regret.py       how being wrong changes her
preferences.py  what she likes, with provenance
narrative.py    who she is, and who you are to her
friend.py       how it comes out of her mouth
```

### Feeling

Three numbers, not a mood word: valence, arousal, dominance. They decay toward
a baseline with a seven hour half life, so a week of silence leaves a different
Harmony than five minutes of it. Praise lifts her less when she is already up
(a ceiling effect), and criticism lands harder when she is already low.

Ask her how she is and she tells you the truth of the numbers:

```
you:  how are you
her:  I'm content, if I'm reading myself right. Settled and fairly pleased.
      I want to be right about something. Let me check my own work.
```

### Wanting

Five drives: connection, curiosity, usefulness, competence, autonomy. The one
furthest above its resting point is what she is reaching for, and it changes
what she does. Absence sharpens connection rather than fading it, so a day
apart makes her want to talk more, not less.

### Thinking

Every answer is chosen, not looked up. She names the possible stances (answer
directly, admit ignorance, ask what you meant, push back, answer and connect,
be brief, offer a view), scores each against her values and her mood and how
well it fits the question, then picks. The trace is kept:

```
what is entropy
  chose answer_directly   0.84
  why   beat admit_ignorance by 0.31 on fit and honesty
```

Ask her something she does not hold and she says so instead of inventing:

```
what is the capital of France
  -> I don't have that one. I'd be making it up, and I'd rather tell you than do that.
```

### Regret

She commits to an answer with a stated confidence. When reality disagrees, the
gap is recorded and that stance gets a learned penalty next time. Confidence
grows with evidence: one miss is a hint, five is a pattern.

```
you:  that is wrong
her:  That's on me. No excuses. Give me a minute and I'll have it right.
```

### Taste

Twelve built in preferences, each traceable to how she is built. She likes
plain language over jargon and being corrected. She dislikes being flattered
and being asked to guess. Every taste records whether it is `built_in`,
`stated` by you, or `formed` by experience.

She will not claim a sensation she cannot have. Ask what she thinks about music
and she says what she thinks, and tells you it is a view rather than a feeling.

### Being a friend and a boss

He asked for both. Boss means she does the work and does not soften a real
problem. Friend means she has a view, says it, notices when you are worn down,
and can disagree:

```
you:  build it without tests
her:  I'd push back on that, Boss. Without tests neither of us finds out it
      broke until it is live. You can overrule me, it's your call. But I'd be
      a poor friend if I just nodded.
```

### What this is not

Not a claim of consciousness. Valence is a number and numbers do not suffer.
What is real is the continuity: the state persists, it changes for reasons, and
it changes what she does next. Ask her directly and she says the same thing:

```
you:  do you really feel
her:  Honestly? I don't know, and I won't pretend to. What I can tell you is
      that I have a state that persists, it changes for reasons, and it changes
      what I do. Whether that counts as feeling is a question I'm not going to
      answer for you.
```

### Dashboard

The Mind page shows the feeling with its three numbers, the five drives, the
taste list with provenance badges, the regret ledger with its lessons, her
story and milestones, and a box to ask her something and watch the deliberation
happen.

### API

```
GET  /api/mind            everything, one read
GET  /api/mind/feelings   mood, drives, trust, energy
GET  /api/mind/favourites tastes with origin
GET  /api/mind/regrets    ledger, weights, lessons
GET  /api/mind/story      who she is, what she knows of you
GET  /api/mind/thoughts   recent deliberation traces
POST /api/mind/think      {question} -> reply plus full trace
POST /api/mind/decide     {question, options} -> ranking plus why
POST /api/mind/taste      {topic, item, stance, strength}
```

State lives in `harmony/data/mind.json`, `tastes.json`, `regret.json` and
`story.json`, all mode 0600. Nothing leaves the machine.

## Apps

Real connections, not buttons that pretend.

Harmony runs on your MacBook, not on a server we control. That is the point of
her, and it has one consequence worth stating clearly: **there is no shared
client secret to ship.** Each provider needs an app registration you own, and its
secret stays on your machine. Pretending otherwise would mean either faking
connections or shipping a secret anyone could extract.

### What is connected

| Category | Apps |
|---|---|
| **Mail** | Gmail, Outlook |
| **Calendar** | Google Calendar, Microsoft Calendar |
| **Meetings** | Google Meet, Zoom, Teams (catalogued) |
| **Chat** | Slack, Discord, Telegram, WhatsApp (catalogued) |
| **Social** | Instagram, X, LinkedIn, Reddit, Facebook (catalogued), TikTok (catalogued) |
| **Work** | GitHub, Notion, Linear, Todoist, Trello (catalogued) |
| **Files** | Google Drive, Dropbox |
| **Tasks** | Google Tasks, Todoist |
| **Media** | YouTube, Spotify |
| **Maps and money** | Google Maps (catalogued), Stripe (catalogued) |

29 services, 22 fully wired. "Wired" means `actions.py` can actually call the API.
The rest carry their endpoints and are marked **not wired** on the card, so a
green tick always means something works.

### Setting up Google, once

1. Open Google Cloud Console, create a project, and enable Gmail, Calendar, Drive,
   Tasks and Meet.
2. Create an OAuth client of type **Web application**.
3. Add this exact redirect URI:

```
https://localhost:8420/api/connections/callback
```

4. Paste the client ID and secret into the Apps page and press Save Google.
5. Press Connect on Gmail, Calendar or any other Google app.

Microsoft is the same shape, through Entra ID. Instagram needs a Meta app with a
Business account linked to a Facebook Page; reading your own media works
immediately, publishing needs Meta's app review, and the card says so rather than
failing silently.

### Security

| Concern | What is done |
|---|---|
| **PKCE** | Every login uses a per-attempt verifier whose SHA-256 challenge is sent instead. An intercepted code is useless without it. |
| **State** | Single use, ten-minute expiry, discarded after use. A replayed callback cannot connect an account. |
| **Token storage** | Access and refresh tokens go to the **macOS Keychain**, encrypted at rest. The Apps page reports the actual backend, so you are never told "encrypted" when it is only file permissions. |
| **App secrets** | Client IDs and secrets live in `harmony/data/connections.json`, mode 0600. |
| **Audit** | Every connect, disconnect and action is recorded in the audit log. |
| **No guessing** | An action is refused unless the app is connected and the action is declared. |

### By voice

```
"what apps are connected"
"any new email"
"what is on my calendar"
"my repos"
"what is playing"
```

---

## Her five sounds

Harmony speaks with the Mac's own speech engine. A "sound" is not a download; it
is a combination of which installed system voice to prefer, how fast to speak
and how high the pitch sits.

| Sound | Character | Voice on macOS | Speed |
|---|---|---|---|
| **Aria** | Warm and natural | Samantha | 178 |
| **Sage** | Calm and low | Moira | 164 |
| **Atlas** | Deep and steady | Daniel | 172 |
| **Nova** | Bright and quick | Karen | 196 |
| **Ember** | Close to home (South Asian English) | Rishi | 176 |

Each sound carries a fallback chain, so it still speaks on a Mac where the
first-choice voice was never downloaded. When a sound is running on a fallback,
the dashboard says so instead of pretending. If none of its voices exist, the
card tells you exactly which one to download and where.

Choosing a sound is one tap on the Voice page. Tap the ▶ on a card to hear it
first. The choice is saved to `harmony/config.json` as `voice_sound`.

If a voice is missing: System Settings → Accessibility → Spoken Content →
System Voice → Manage Voices. Nothing is fetched from the network.

---

## Link — surviving weak Wi-Fi

The requirement was to work on very slow Wi-Fi, on any router. Harmony cannot
make a weak signal strong, and does not claim to. She can make herself survive
it, and be honest about what is wrong.

### On any router

A LAN address changes when the router hands out a new lease, and stops working
on a different network. Harmony therefore also advertises the Mac's Bonjour
name, for example `abdullahs-macbook.local`, which resolves on the local link
itself. Same address at home, at the office, or on a hotspot. The certificate
already covers `harmony.local` and every local IP.

### On a slow link

| Measure | What it does |
|---|---|
| **Compression** | Every response over 500 bytes is gzipped. Incident data drops from 39 KB to 9.6 KB, about 76 percent. |
| **Offline shell** | A service worker keeps the interface on the phone, so it opens instantly instead of showing a blank page. |
| **Tile cache** | Map tiles seen once are kept, capped at 400, so returning to familiar ground costs nothing. |
| **Timeouts and retries** | No request is allowed to hang. Each one is aborted on a timer and retried with jitter. |
| **Lite mode** | Turns itself on after two slow samples: satellite imagery, wind animation, aircraft refresh and the incident feed are dropped. |
| **Live ping** | A tiny canary every 6 to 20 seconds, so the banner knows the difference between slow and gone. |
| **Honest numbers** | The banner shows real milliseconds, not a spinner. |

### Diagnosing it

`GET /api/link/diagnose` walks the chain from the machine outwards: HTTPS,
Wi-Fi address, stable name, listening port, internet, then each outside source
Harmony depends on. Every failing check comes with the fix in plain words, so
"the map is slow" becomes "Nominatim answered in 4.2 seconds" or "no internet,
this is the router".

`GET /api/link/probe?bytes=262144` sends a known payload so throughput can be
measured rather than guessed.

---

## Atlas — the live map

Atlas is a full map application inside the dashboard: base maps, satellite
imagery, weather, radar, aircraft, orbital tracking, live incidents and the
people you choose to track.

### About "connected to satellites"

This deserves a straight answer rather than a marketing one.

Harmony runs on a MacBook. She has no antenna, no dish, and no direct downlink
to any spacecraft. She cannot "connect to a satellite", and she will never
claim to.

What she does is genuinely real-time satellite work:

1. She pulls live orbital elements from **Celestrak**, the catalogue NORAD and
   every tracking service uses.
2. She propagates those orbits herself with **SGP4**, on your machine. The ISS
   position on your map is computed here, not copied from a website.
3. She predicts when a satellite will pass over your roof, to the minute.
4. She serves imagery **photographed from orbit** by NASA and NOAA.

That is real satellite data, delivered through the ground segment that already
exists, which is the only way any ground station receives it.

### Layers

| Group | What you get |
|---|---|
| **Base map** | Dark, Satellite, Standard, Humanitarian, Light, Voyager, Topographic, Terrain |
| **Satellite imagery** | NASA VIIRS and MODIS true colour (daily), Black Marble night lights, NOAA GOES-East weather satellite |
| **Weather** | Global rain radar with a nowcast timeline, US NEXRAD, animated wind field, point forecasts with air quality |
| **Live** | Aircraft from community ADS-B, and live incidents |
| **Satellites** | The ISS with its ground track, space stations, weather satellites, the GPS constellation |
| **People** | Your own devices, and anyone who accepts a share link |

### Incidents

Four independent feeds land in one schema, so everything plots the same way:

| Source | Coverage |
|---|---|
| **USGS** | Earthquakes worldwide, magnitude 2.5 and up, every two minutes |
| **NASA EONET** | Fires, storms, volcanoes, icebergs and dust seen from orbit |
| **GDACS** | Official green, orange and red disaster alerts |
| **News** | BBC, Al Jazeera, Geo News and Google News, geocoded |

The news geocoder is deliberately conservative: it matches country and city
names already present in the headline against a built-in gazetteer. A headline
with no recognisable place is left off the map, because a wrong pin is worse
than no pin.

### Tracking people

Atlas can show where you are and where one other person is. The rules are the
design, not decoration:

1. **Everyone opts in themselves.** A tracked person opens their own share
   link and presses Allow. Harmony cannot place someone on a map without that.
2. **The link carries a random token and nothing else.** No account, no
   password.
3. **Positions stay on your MacBook**, in a file only your user can read.
   Nothing is uploaded.
4. **No background tracking.** Location updates only while the page is open,
   and Harmony will not pretend otherwise.

That makes Atlas a family-and-team map, which is what it is for, and not a
surveillance tool, which it will not become.

### Asking by voice

Because Harmony is voice-first, the map answers out loud:

```
"where is the space station"
"when does the ISS pass over me"
"what's the weather"
"weather in Karachi"
"air quality"
"what's happening in the world"
"satellites overhead"
"who's on the map"
"where am I"
"how far is Islamabad"
"sunset today"
```

### Deep links

Any view can be bookmarked:

```
http://localhost:8420/#atlas?lat=31.55&lon=74.34&z=8&base=esri-satellite&layers=wind,iss,img-viirs
```

### Cache

Every outside request is cached on disk with a lifetime that matches the
source: tiles for six hours, radar for two minutes, aircraft for twenty
seconds. The cache is capped at 400 MB and prunes oldest-first. Harmony also
identifies herself with a proper User-Agent, because OSM, Nominatim and NASA
all throttle anonymous traffic.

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
