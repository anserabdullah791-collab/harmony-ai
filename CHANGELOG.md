# Changelog

Every version below was built, tested and pushed the same day. Versions are
listed newest first. Where something was wrong and later fixed, the fix is
recorded rather than quietly dropped, because a changelog that only lists
successes is a marketing document.

---

## 1.11.2 — 6 December 2026

*Fixed: two reasons she still would not start, both mine.*

### 1. The gate still demanded pydantic

His screen:

```
Harmony is missing: pydantic
Installing the rest with pip...
ERROR: Failed to build 'pydantic-core'
```

v1.11.0 built `compat.py` precisely so the phone would not need pydantic, and
`requirements-phone.txt` dropped it. But `harmony/deps.py` still listed pydantic
under REQUIRED, so the startup gate refused to open, tried to pip install the one
package the phone cannot have, and hit the Rust wall again. The shim was built and
then locked behind the door it was meant to remove. pydantic is now optional, and
the report states which web layer is live.

### 2. Starlette removed on_startup and on_shutdown

My first phone-backend test ran in a virtualenv that already had FastAPI, which
had pinned an older Starlette where `Router.on_startup` exists. A clean install
picks Starlette 1.10.0, which has removed it, so the app died at import:

```
File "harmony/server/compat.py", line 427, in decorator
    self.router.on_startup.append(func)
AttributeError: 'Router' object has no attribute 'on_startup'
```

The stand-in now collects startup and shutdown callbacks itself and runs them from
a `lifespan` context, which exists in every Starlette version this project can
meet. The lesson is the test, not just the fix: I had verified the phone path in an
environment that was not the phone's.

### Verified in his exact environment

A virtualenv with no pydantic and no fastapi, the newest Starlette, and numpy and
cryptography present:

* `python -m harmony.deps` passes and reports "Web layer: built-in stand-in"
* she boots and serves
* 24 of 24 endpoints return the same status as the FastAPI reference
* `/api/command` correctly refuses with 403 while she is locked

---

## 1.11.1 — 6 December 2026

*Fixed: numpy would not load, and my own checker said it was fine.*

His traceback:

```
ImportError: dlopen failed: cannot locate symbol
"_ZNSt6__ndk113__hash_memoryEPKvm" referenced by multiarray_umath.cpython-314-aarch64-linux-android.so
```

That symbol is a libc++ function. Termux's prebuilt numpy was built against a
newer C++ library than the one on the phone, so the shared object cannot resolve
its symbols. It is not a numpy bug, not a Harmony bug, and pip cannot touch it:
the fix is `pkg upgrade -y`, which brings the C++ library up to date, then
`pkg install --reinstall python-numpy`.

### The worse problem: the dependency check lied to him

`harmony/deps.py` used `importlib.util.find_spec`, which only asks whether a
module exists on disk. numpy was on disk. The check passed. She crashed anyway,
and the traceback landed on him. That is the second time this file has reported a
broken environment as healthy, so it no longer guesses: **every dependency is
imported for real**, and a failure is classified as either `missing` (pip can fix
it) or `broken` (it is installed and unusable, which on Termux means a library
mismatch that only `pkg` can fix). The two get different advice because they need
different commands.

Verified by shadowing numpy with a module that raises his exact `dlopen` error:
the check reports "Installed, but will not load", prints the symbol, and
prescribes `pkg upgrade -y` rather than `pip install`.

### Also

`harmony/__main__.py` caught only `ModuleNotFoundError`, so a broken shared object
raised a raw traceback instead of the actionable message. It now catches
`ImportError`, runs the real check, and only re-raises when the dependency report
is clean and the fault is genuinely something else.

`install-termux.sh` verifies that numpy and cryptography actually import after
installing them, and repairs with `pkg upgrade -y` plus a reinstall when they do
not, failing loudly with the exact commands if the repair does not take.
`run-phone.sh` now separates Termux-built packages from pip packages and repairs
each the right way, instead of handing numpy to pip. `phone-doctor.sh` gained a
"Termux libraries" check that distinguishes a library mismatch from a package
that is simply not installed.

---

## 1.11.0 — 6 December 2026

*Fixed: the real reason she could not install on the phone, which was Rust.*

His screenshot showed the wall:

```
installing build dependencies for pydantic-core did not run successfully.
Python reports SOABI: cpython-314-aarch64-linux-android
Computed rustc target triple: aarch64-unknown-linux-android
Target triple not supported by rustup: aarch64-unknown-linux-android
error: metadata-generation-failed
```

FastAPI depends on pydantic, pydantic depends on pydantic-core, and pydantic-core
is written in Rust with no wheel for `cpython-314-aarch64-linux-android`. So pip
fell back to compiling it, tried to fetch Rust through rustup, and rustup does not
support the Android target. Nothing about pins or network could have fixed this.

I checked the Termux package index directly rather than assuming: it ships `rust`
and `rust-std-aarch64-linux-android`, but no pydantic, fastapi, uvicorn, httpx or
starlette. So a native build is possible, but it means a large toolchain install
and a long compile that can run out of memory on a phone. That is a bad
foundation for something meant to live on the phone.

### The fix: the web layer no longer requires FastAPI

New `harmony/server/compat.py` is the single import surface for the web layer. On
the MacBook it uses real FastAPI untouched. On the phone it uses a small
Starlette-backed stand-in that provides exactly the parts this project uses:
APIRouter with prefixes and path templates, BaseModel bodies with Field bounds,
query parameters, File and Form uploads, Request and Response injection, the four
response types, and FastAPI() with include_router, mount, add_middleware,
middleware("http"), on_event and websocket.

Starlette is pure Python, so the phone install is now compile-free apart from
numpy and cryptography, which Termux ships prebuilt.

### It is not untested code running only on his device

`HARMONY_FORCE_MICROAPI=1` runs the stand-in on a machine that has FastAPI. I ran
the whole app both ways and compared 24 endpoints, including JSON bodies, path
parameters, multipart uploads, static files and 404s: **24 of 24 identical status
codes**. Then the real fingerprint flow through the phone backend: enrolment,
unlock, replayed counter refused, missing user verification refused, unlock still
working afterwards.

Three bugs were found and fixed by that comparison, each of which would have
looked like a total failure on his phone:

1. `include_router` ignored the router's own `prefix`, so every API route was
   served at the root and all 24 endpoints returned 404.
2. `app.get(...)` was missing, so the app crashed on import at the tracking route.
3. Route modules start with `from __future__ import annotations`, so annotations
   arrive as strings and a body model looked like an unknown type. Every endpoint
   taking a JSON body returned 422 for a perfectly valid body.

### Also

`harmony/deps.py` now requires starlette and treats fastapi as optional.
`requirements-phone.txt` drops fastapi and pydantic and adds starlette, with the
reason written at the top so the next person does not re-add them.

Known gap: the `/ws` live-console socket is registered on the phone backend but a
test connection received no message before timing out. Everything else is
verified; the dashboard's polling endpoints all work.

---

## 1.10.2 — 6 December 2026

*Fixed: the install could never have worked on his phone.*

His screenshot showed the real blocker:

```
WARNING: Retrying ... [Errno 101] Network is unreachable
error: connection-failed
* Failed to connect to files.pythonhosted.org
Python 3.14.10 at .../.venv/bin/python
```

Three faults again, and this time two of them were waiting behind the first.

### 1. The phone had no route to PyPI

`Errno 101` is no route, not a firewall. Nothing can install until that clears.
The installer now checks PyPI *before* trying anything, says so in one line
instead of ten retry warnings, offers one retry, and stops with a clear reason
rather than a stack trace.

### 2. The version pins were older than his Python

Termux ships Python 3.14.10. `requirements-phone.txt` pinned `pydantic==2.10.4`
and `fastapi==0.115.6`, which predate Python 3.14 support. Even with working
network, pydantic-core would have tried to build from Rust source and failed.

The pins are gone. Verified: the unpinned list resolves to fastapi 0.165.2,
pydantic 2.14.4, uvicorn 0.55.0, httpx 0.29.0 and beautifulsoup4 4.15.0, all of
which have 3.14 wheels, and all eight required packages import.

### 3. His environment was created by the broken installer and never replaced

This is the one that would have bitten him next. His `.venv` was built without
`--system-site-packages`, so the `python-numpy` and `python-cryptography` he
installed with `pkg` were invisible to it. The v1.10.1 installer only created a
venv when one was missing, so his bad one would have survived every reinstall and
numpy would have stayed "missing" forever.

The installer now inspects `pyvenv.cfg`, and if `include-system-site-packages` is
false it deletes and rebuilds the environment. Verified against both cases: a venv
built the old way is rejected, one built with the flag is accepted.

### Also

`pip` now runs with `--retries 5 --timeout 60`, and falls back to two mirrors when
the default index fails, because a blocked route to `files.pythonhosted.org` is
common on mobile networks.

New `phone-doctor.sh`: eight checks, each printing what it found and the exact
command that fixes it — Termux or not, Python version, whether the environment can
see Termux's packages, whether PyPI is reachable, whether the packages import,
Termux's prebuilt numpy and cryptography, and the Android battery setting that
stops her when the screen sleeps. `run-phone.sh` points at it when it cannot
repair itself.

---

## 1.10.1 — 6 December 2026

*Fixed: she would not start on the phone.*

He ran `bash run-phone.sh` on the iQOO and got a traceback:

```
File "harmony/config.py", line 16, in <module>
    from dotenv import load_dotenv
ModuleNotFoundError: No module named 'dotenv'
```

Three separate faults, all fixed at the cause rather than worked around.

### A convenience package could stop her dead

`python-dotenv` only loads a `.env` file. It was a hard import at the top of
`config.py`, so a phone without it could not start at all. The import is now
optional: if it is missing, `load_dotenv` becomes a no-op and everything else
works. Verified by uninstalling it and booting the server: startup completes and
`/api/ping` returns 200.

### The installer checked the wrong module names

It derived the import name from the package name, which is wrong for exactly the
packages that matter: `python-dotenv` imports as `dotenv`, `beautifulsoup4` as
`bs4`, and older `python-multipart` as `multipart`. So the verification step
reported a working environment as broken, and a broken one as working. It also
never verified anything: it counted pip exit codes and printed "N packages ready".

`harmony/deps.py` now holds the package-to-module map written out by hand, checks
by importing, and separates required from optional. `python -m harmony.deps`
prints what is missing and the exact command to fix it.

### The environment could not see Termux's own packages

The venv was created without `--system-site-packages`, so `pkg install
python-numpy python-cryptography` landed outside it and the import check failed on
packages that were genuinely installed. The venv now includes system packages,
with a plain-venv fallback if that flag is refused.

### Also

`install-termux.sh` installs the whole list in one pip call instead of ten, retries
individually only when the batch fails, then verifies by import and exits non-zero
with the exact repair command if anything required is missing. `run-phone.sh` runs
that check before taking the wakelock, and repairs automatically when pip can fix
it. `python -m harmony` now prints a named, actionable message instead of a
traceback.

### Found while fixing it

`web_reader.py` and `google_search.py` hard-coded BeautifulSoup's `lxml` parser,
which does not install cleanly on Termux, so web reading would have raised
`FeatureNotFound` at the first page even with everything else working. Both now
try `lxml` and fall back to the stdlib parser. Verified with lxml uninstalled: a
live page read succeeded and returned its text.

---

## 1.10.0 — 6 December 2026

*She runs on the phone. No MacBook anywhere.*

### Phone mode

He asked for her to run on the phone as a server without the MacBook. That is
real: Termux is a Linux userland, the server does not know it is on a phone, and
`install-termux.sh` plus `run-phone.sh` bring her up at `http://localhost:8420`.

Three decisions carry the design.

**Loopback only.** On the MacBook she binds 0.0.0.0 because the phone has to reach
her over Wi-Fi. On the phone she binds 127.0.0.1, so nothing else on the network
can open a socket to her at all. Verified by attempting a connection from another
machine to the phone's LAN address: refused.

**No certificate.** Chrome treats localhost as a secure context, so the microphone
works over plain HTTP. The self-signed certificate exists only because the laptop
arrangement needs HTTPS over the LAN. On the phone it would be pure friction.

**The fingerprint sensor is the real gate.** This is the important finding.
`onnxruntime` has no Termux build, so the WeSpeaker model cannot load and the
voiceprint falls back to MFCC statistics. Measured on this codebase, that fallback
scores the same speaker at 1.00 and a different voice at 0.88 to 0.96. The ranges
overlap, so no threshold both admits him and rejects a stranger, and the existing
0.90 threshold sits inside the impostor range.

Rather than ship a lock that does not lock, phone mode uses WebAuthn against the
phone's own fingerprint reader, and the voiceprint drops to a courtesy check that
says plainly it is the weaker one on this device.

The WebAuthn verification is real, and every check has a test that fails without
it: 32-byte single-use challenge with a two-minute life, exact origin match,
`rpIdHash` equal to SHA-256 of `localhost`, the user-verified flag set (which is
what proves a finger rather than a PIN), an ECDSA P-256 signature over the
authenticator data and hashed client data, and a non-decreasing signature counter
to catch a cloned authenticator. Attestation chains are deliberately not validated:
proving the phone model adds nothing when he enrolled his own credential on his own
device.

Verified end to end through the HTTP routes: enrolment succeeds, a correct
fingerprint unlocks, a replayed counter is refused, a missing user-verified flag
is refused, and a good fingerprint still works afterwards. At module level, seven
attacks were also refused: wrong private key, wrong rpId, wrong origin, reused
challenge, and a tampered signature among them.

### Also

`python -m harmony --phone` and `--setup-phone`. A Phone page section showing the
binding, the speaker engine actually in use, the fingerprint state, the exact
Termux steps, and the limits. Voice commands: "phone mode", "turn off phone mode",
"can you run on my phone without the MacBook", "how do I install you on my phone",
"is my fingerprint enrolled", "forget my fingerprint". `requirements-phone.txt`
splits the dependency list, because numpy and cryptography come from `pkg install`
on Termux and onnxruntime cannot come at all.

### Stated plainly, not buried

iPhone is not supported: no Termux, and no background Python server. Android will
suspend her unless the battery optimiser is set to unrestricted and the Termux
wakelock is held, and there is no code fix for that. The phone's native clock alarm
still cannot be set by an outside app, so her alarms ring in her own dashboard.

---

## 1.9.0 — 6 December 2026

*Alarms she keeps, a vault she cannot open, and four playbooks.*

### Automations

"Wake me at six" is the whole specification, and underneath it is a clock parser
that reads how he actually talks: "six", "6:30 am", "18:45", "6 baje", "six
thirty", "in 20 minutes", "every weekday at 7". A bare "6" for a wake-up means
morning; for a reminder it means evening if the morning has passed. Unclear times
are asked about rather than guessed, because waking him at the wrong hour is worse
than asking.

The engine is one daemon thread on a twenty-second tick with no cleverness: it
asks the store what is due and hands it to a callback. A two-minute grace window
means a late tick still fires instead of being skipped, but a machine that was off
all night does not wake him with six alarms at once. Recurring entries are
recomputed from the wall clock every tick rather than stored as instants, so a
clock change cannot silently move his alarm by an hour.

Verified end to end: an alarm set for one minute ahead fired after about fifty
seconds.

**The honest limits, on the page and in the code:** she rings on the MacBook and
in the dashboard, and stays awake if the disk does. In the dashboard and on the
phone as a PWA she rings while the page is open, because a web page is not a
background service. She cannot set the iQOO phone's own clock alarm, because
Android does not let an outside app do that without a privileged API.

### Vault

He asked for projects behind voice, iris and fingerprint. Two of those three are
real.

Real: AES-256-GCM authenticated encryption, scrypt key derivation at 2^15, nothing
in plaintext ever, the key only in memory, and death of the key on lock, on
fifteen minutes idle, and on process exit. Verified by grepping the sealed file
for its own contents: zero hits, file mode 0600.

Not real, and stated as such: **iris**, because a selfie camera has no infrared
and a printed photo defeats it, so calling that iris recognition would be security
theatre. **Touch ID from inside this process**, because it needs a signed
LocalAuthentication helper that does not exist yet; the hook reports unavailable
rather than showing a green tick that does nothing.

The gate is therefore his voice, then his passphrase typed rather than spoken,
because a passphrase said aloud into a room is not a secret.

**The trade-off, stated plainly:** if he forgets the passphrase the contents are
gone. There is no recovery path, because a recovery path is a second key and a
second key is a second way in.

**Fixed during the build:** scrypt at these settings needs exactly 32 MiB, which is
OpenSSL's default ceiling, so it failed by one byte with "memory limit exceeded".
`maxmem` is now set explicitly.

### Packs

Teacher, management, design and construction, each a phase model with real
deliverables, checklists and risks rather than a paragraph of advice. Planning a
school produces eight dated phases from site survey to handover; planning teaching
produces eight from framing the outcome to closing the loop.

Two decisions worth naming. Assessment is designed *before* lessons, because a
paper written after the teaching tests whatever was easy to teach. And every plan
ends with the questions only he can answer, because a plan built on an invented
site, class or budget is worse than no plan.

`plan()` distributes weeks by weight rather than evenly, with a minimum of one
week per phase, so a feasibility study and a handover are not pretended to be the
same size.

### Everywhere else

Dashboard gained Automations, Vault and Packs pages. The engine pushes each fire
over the existing WebSocket, so the dashboard rings and speaks on whatever page he
happens to be on. `cryptography` added to requirements. `docs/VOICE-COMMANDS.md`
regenerated from the registry, now 18 sections.

---

## 1.8.0 — 6 December 2026

*Sentinel early warning, and abilities she installs herself.*

### Sentinel

Built for one request: *"if an earthquake is coming, tell me first."* That
sentence contains something impossible and something real, and the module keeps
them apart in code.

**Earthquakes.** Reads USGS hourly, USGS daily and EMSC. Positions every event
against his location and computes real wave travel times: P wave at 6.0 km/s,
S wave at 3.5 km/s. The answer is usually "the shaking has already passed",
because public feeds detect a quake minutes after it ruptured, and she says so
rather than printing a hopeful number.

**Cyber.** CISA's known-exploited-in-the-wild list, matched against the software
he actually runs. Breach lookup through Have I Been Pwned, key-gated so it stays
dark rather than reporting a false all-clear. Fortress's own log of blocked
attempts. A local link check that never fetches the URL, so a hostile server
learns nothing.

**Area.** Aircraft on public transponder traffic, GDACS disaster alerts filtered
to his radius, and reported security events carrying their source.

**Severity is about him, not the Richter scale.** A magnitude 7 across the
country is news. A magnitude 4.5 under his feet is an emergency. Severity is
computed from distance and estimated intensity.

**Deduplication** by identity across three feeds, persisted, so a restart does
not re-announce yesterday's earthquake.

**A one-minute daemon thread** does the checking. Feeds are cached upstream, so
a pulse usually costs nothing at all.

**Fixed:** intensity attenuation used `1.5 log10(R)`, which rated a magnitude
4.3 six hundred kilometres away as intensity V and would have trained him to
ignore the alerts that matter. Now `3.0 log10(R)`, checked against sanity cases.

**Stated plainly, in code and in the README:** earthquakes cannot be predicted.
Real early warning needs a dense seismic network streaming in under a second,
which Pakistan does not have publicly. Missiles cannot be detected, because
launch detection is classified military radar. Cyber attacks cannot be forecast.
She will not invent a safe zone; safe-area guidance points at NDMA and PDMA.

### Abilities

*"If I create a new ability, its code should add itself into her own code, but on
my command."*

A plugin system with a short leash:

1. An ability is one file in `harmony/abilities/`. It never touches the core.
2. It declares its contract up front: triggers, risk, and whether it may use the
   network or the shell. Unknown keys are refused at load.
3. Nothing is written until he says yes. `draft()` writes to a drafts folder;
   `install()` is the only path into her source.
4. Every draft is scanned for `os.system`, `subprocess`, `eval`, `exec`,
   `ctypes`, raw sockets and `rm -rf /`, then imported in a throwaway
   subprocess. A file that fails to import is deleted again.
5. Each file loads in isolation. A broken ability shows as broken and is
   skipped, never fatal.
6. `turn off the ability X` disables without deleting. `delete the ability X`
   removes the file, name only, resolved inside the folder.

Without a model key, `draft()` writes a working scaffold and says so, rather
than shipping a plausible stub that silently does nothing. `word_count` ships as
the reference example and proves the contract end to end.

**Fixed:** generated triggers were double-escaped, so they compiled to a literal
backslash and never fired at all. Also fixed precedence: a taught ability now
wins over her conversational musing but never over a real command.

### Elsewhere

Dashboard gained Sentinel and Abilities pages. `docs/VOICE-COMMANDS.md` is
generated from the skill registry so it cannot drift. Version reported by the API
and dashboard is now read from one place.

---

## 1.7.0 — 6 December 2026

*Voice control over everything, and camera on command only.*

Every feature became operable by voice: her five sounds, 49 languages, her mind,
Forge, her own source integrity, her security posture, app connections,
whitelisted settings, dashboard pages and shutdown.

Script detection was added so Urdu, Hindi, Arabic, Devanagari, Bengali, Gurmukhi,
Han, Kana, Hangul and Cyrillic commands parse while she is set to English.

New camera module with consent built into the structure, not bolted on: there is
no timer or scheduled capture path in the code, every capture is logged before
the shutter opens, files stay local at mode 0600 and are never uploaded, and
"turn off the camera" is a hard switch that blocks every path including voice and
returns 403. A photo captures immediately because the command is the consent; a
video asks for confirmation first.

She cannot hide the macOS green indicator, and that is stated rather than
implied.

---

## 1.6.0 — 5 December 2026

*Mind.*

A functional model of feeling, in seven modules: state, appraisal, deliberation,
regret, preference, narrative and friend. Valence, arousal and dominance plus
five drives with roughly seven-hour mood decay. Appraisal maps events to
feelings. Deliberation scores seven candidate stances against her values and
keeps the trace. Regret commits answers with a confidence, settles them against
his reaction, and prices stances down. Twelve built-in tastes with provenance.
Milestones. A register that is boss and friend at once, and can push back.

This is a functional model of feeling, not a claim of consciousness, and the
dashboard says so.

---

## 1.5.0 — 5 December 2026

*Apps.*

A 29-service catalog, 22 wired with OAuth2 plus PKCE, single-use state, and
tokens in the macOS Keychain. Gmail, Calendar, Meet, Instagram, Slack, GitHub,
Notion and more.

Honest constraint, stated in the README: Harmony runs locally, so she cannot ship
shared credentials. He creates his own OAuth client. Google redirect URI is
`https://localhost:8420/api/connections/callback`.

---

## 1.4.0 — 5 December 2026

*Languages and Scholar.*

49 languages, 14 with a full command vocabulary including Urdu, Arabic, Hindi and
Chinese, and 35 with core words. Scholar holds a checked reference across 20
fields: 118 elements, 34 constants, 66 equations, 154 definitions, 54 events, 63
people. Astrology is labelled as tradition, not fact.

---

## 1.3.0 — 5 December 2026

*Five voices, and surviving a bad router.*

Five selectable sounds resolved against the voices actually installed on the Mac:
Aria, Sage, Atlas, Nova, Ember. Each card names the macOS voice to download if it
is missing.

Weak-Wi-Fi work: gzip compression (a news payload from 39,926 to 9,610 bytes, 76
per cent less), a service worker for the offline shell, tile cache capped at 400,
abort timeouts with jittered retries, a canary ping, real milliseconds in the
banner, automatic lite mode, and a Bonjour `.local` hostname so the address
survives a router change.

She cannot strengthen the router signal, and the README says so.

---

## 1.2.0 — 5 December 2026

*Atlas.*

The live map: satellite imagery, weather, radar, earthquakes, aircraft,
satellites, GDELT news and consent-based people tracking. Orbital positions are
propagated locally from Celestrak TLEs with SGP4, so the ISS position is computed
on his machine rather than fetched from someone else.

People tracking is consent-first and stored locally only.

---

## 1.1.0 — 4 December 2026

*Forge, Self and Fortress.*

Forge is a code IDE in the dashboard across 35 languages, with a file tree, line
numbers, save, search, write-files and run.

Self reads her own source, proposes a change, shows the diff, backs up each file,
compile-checks it, and rolls the whole change back if any file breaks. Three of
her own security-rule files she can never modify.

Fortress: 120 requests per minute, optional token, local-network-only binding,
prompt-injection detection, hidden API-key scanning, a SHA-256 fingerprint of her
own source, CSP headers, and a log of blocked attempts.

A real model key is required for genuine code generation. Without one she returns
working templates and says plainly that they are scaffolds.

---

## 1.0.0 — 4 December 2026

*First working version.*

Voice-only input enforced at the API level. Google search through Serper with a
DuckDuckGo fallback. Web page reading. Downloads restricted to
`~/Downloads/Harmony`. Terminal with a deny list. System controls. Workspace file
search. Permission prompts before risky actions. An append-only audit log. A
dashboard at port 8420 with a live console, settings, skill toggles, trust mode,
memory and shutdown.

Speaker verification arrived in the same period: synthetic and source-filter test
voices were tried against MFCC, pitch and formant features and separated poorly,
so the approach changed to a pretrained WeSpeaker ResNet34 ONNX embedding at 256
dimensions. His voice scored about 0.98, other male voices 0.42 to 0.64, female
0.41. Threshold 0.80. The voiceprint is stored locally at mode 0600 and never
uploaded.

Phone access followed: bound to 0.0.0.0 with self-signed HTTPS and SANs for every
LAN address, because mobile browsers refuse the microphone without HTTPS. A QR
code, a copyable address, a certificate installer, a PWA manifest and a
responsive layout.
