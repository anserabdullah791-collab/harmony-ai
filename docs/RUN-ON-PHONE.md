# Running Harmony on the phone, with no MacBook

Harmony can run entirely on an Android phone. Nothing on the MacBook is needed
after the repo is on the phone: she is a Python server, and Termux is a real
Linux environment.

This page is the honest version, including the three things that get worse when
you do it.

---

## The short version

On the phone, in Termux:

```bash
pkg update && pkg install python git
git clone https://github.com/anserabdullah791-collab/harmony-ai
cd harmony-ai
bash install-termux.sh
bash run-phone.sh
```

Then open **http://localhost:8420** in Chrome on the phone, and enrol your
fingerprint on the Phone page.

That is it. No certificate to install, no Wi-Fi address to copy, no MacBook.

---

## Why this works at all

Three things make it practical rather than a science project.

**Termux is a real Linux userland.** Python, pip, a virtual environment, and a
network stack. The server code does not know it is on a phone.

**localhost counts as secure.** Chrome treats `http://localhost` as a secure
context, so the microphone works without a certificate. This is the opposite of
the MacBook arrangement, where the phone has to reach her over the LAN and
therefore needs HTTPS. On the phone there is no LAN.

**The phone already has a fingerprint sensor.** Android exposes it to Chrome
through WebAuthn, verified by the phone's secure hardware, and Harmony checks the
signature herself.

---

## What changes, and what gets worse

### 1. The speaker model cannot run

`onnxruntime` has no Termux build. Building it from source needs hours and
usually fails. So on the phone the WeSpeaker model cannot load, and the voiceprint
falls back to MFCC statistics.

That fallback is not a lock. Measured on this codebase, the same speaker scores
about 1.00 and a different voice scores between 0.88 and 0.96, which means the
ranges overlap and no threshold both admits you and rejects a stranger.

So phone mode does not pretend. It uses the **fingerprint sensor** as the real
gate, through WebAuthn, and says so.

### 2. Nothing is exposed to the network

On the MacBook she binds `0.0.0.0` because the phone has to reach her over Wi-Fi.
On the phone she binds `127.0.0.1`, so nothing else on the network can open a
socket to her at all. Verified: a connection from another machine to the phone's
LAN address is refused.

This is strictly safer than the laptop arrangement, and it is why the fingerprint
gate is enough.

### 3. Android will stop her unless you say otherwise

Android suspends background processes. `run-phone.sh` holds a Termux wakelock, but
you also have to:

1. Settings, Apps, Termux, Battery, **Unrestricted**
2. Pull down the Termux notification and tap **Acquire wakelock**

Without both, alarms, reminders and early warnings stop when the screen sleeps.
This is not a Harmony bug and there is no code fix.

---

## The fingerprint gate

Enrol once, on the Phone page, in Chrome. Underneath:

- 32 random bytes as the challenge, single use, two minutes
- the client origin must match this server exactly
- `rpIdHash` must equal SHA-256 of `localhost`
- the **user-verified** flag must be set, which is what proves a finger was
  presented rather than a PIN typed
- an ECDSA P-256 signature over the authenticator data and hashed client data
- the signature counter must not go backwards, which catches a cloned
  authenticator

All six are enforced. Each one has a test that fails when it is removed: wrong
private key, replayed counter, missing user verification, wrong rpId, wrong
origin, reused challenge, and a tampered signature are all rejected.

Not implemented on purpose: attestation chain validation. It would prove which
model of phone you have, which adds nothing, because you enrolled your own
credential on your own device.

---

## What still does not work

| | Why |
|---|---|
| **iPhone** | No Termux, and iOS will not run a background Python server. Not possible. |
| **Speaker model on the phone** | `onnxruntime` does not build on Termux. |
| **Surviving a reboot automatically** | Termux has `termux-boot`, but Android's own rules make it unreliable. Start her by hand. |
| **The phone's native clock alarm** | Android does not let an outside app set it. She rings in her own dashboard instead. |

---

## Why FastAPI is not used on the phone

FastAPI needs pydantic, and pydantic-core is Rust. There is no wheel for
`cpython-314-aarch64-linux-android`, so pip tries to compile it, tries to install
Rust through rustup, and rustup does not support the Android target. Termux does
ship its own `rust`, so it can be built, but that is a large toolchain and a long
compile that can run out of memory.

So the web layer goes through `harmony/server/compat.py`, which uses FastAPI where
it installs and a Starlette-backed stand-in where it does not. Starlette is pure
Python. The phone install is therefore compile-free apart from numpy and
cryptography, which Termux ships prebuilt.

Set `HARMONY_FORCE_MICROAPI=1` to exercise the phone path on a machine that has
FastAPI.

## If it will not start

Run the doctor first. It checks eight things and names the fix for each:

```bash
bash phone-doctor.sh
```

**`Errno 101: Network is unreachable` while installing** means the phone has no
route to PyPI. That is not a firewall and not a Harmony problem: check that Wi-Fi
or mobile data is actually on, then re-run. If the browser works but Termux does
not, close and reopen Termux.

**`numpy` or `cryptography` still reported missing after `pkg install`** means the
Python environment was built without `--system-site-packages`, so it cannot see
Termux's own packages. `bash install-termux.sh` now detects this and rebuilds the
environment.

**A build error on `pydantic-core`** means the pinned version predates your
Python. Termux ships Python 3.14, so the pins are gone; pull the latest repo.



Run the dependency check first. It names what is missing instead of dumping a
traceback:

```bash
source .venv/bin/activate
python -m harmony.deps
```

**`ModuleNotFoundError: No module named 'dotenv'`** (or any other module)
means the environment is incomplete. Either reinstall:

```bash
bash install-termux.sh
```

or install just what is missing:

```bash
pip install -r requirements-phone.txt
```

If `numpy` or `cryptography` fail to build, take Termux's prebuilt versions
first, then the rest:

```bash
pkg install python-numpy python-cryptography
pip install -r requirements-phone.txt
```

`bash run-phone.sh` now performs this check itself before starting, and repairs
what pip can repair. If it still fails it prints the exact command to run.

## Switching modes

```bash
python -m harmony --phone         # loopback only, no certificate
python -m harmony                 # laptop mode, Wi-Fi, voiceprint
python -m harmony --setup-phone   # write phone settings and exit
```

Or by voice: *"phone mode"*, *"turn off phone mode"*, *"can you run on my phone
without the MacBook"*.

The mode is a flag rather than auto-detection, so the laptop arrangement cannot
change underneath you.
