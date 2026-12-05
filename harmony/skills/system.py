"""
System control skill for macOS.

Volume, mute, lock, sleep, screenshots, opening apps, and simple system info.
All commands are fixed strings — nothing is interpolated from user input except
an allow-listed application name.
"""

from __future__ import annotations

import platform
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

from .. import config
from .base import Risk, Skill, SkillResult, SkillSpec

ALLOWED_ACTIONS = {
    "volume_up", "volume_down", "volume_set", "mute", "unmute",
    "lock", "sleep", "screenshot", "open_app", "info", "time",
    "battery", "wifi",
}

ALLOWED_APPS = {
    "safari", "chrome", "google chrome", "firefox", "notes", "mail",
    "calendar", "finder", "terminal", "code", "visual studio code",
    "spotify", "music", "slack", "whatsapp", "messages", "photos",
    "preview", "activity monitor", "system settings", "app store",
}


def _run(cmd: list[str], timeout: int = 15) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


class SystemSkill(Skill):
    spec = SkillSpec(
        name="system",
        description="Control macOS: volume, mute, lock, sleep, screenshots, apps.",
        risk=Risk.MEDIUM,
        examples=["turn the volume up", "take a screenshot", "lock my mac"],
    )

    def run(self, action: str = "", value: int | None = None, app: str = "", **_: Any) -> SkillResult:
        action = (action or "").strip().lower()

        if action not in ALLOWED_ACTIONS:
            return SkillResult(
                False,
                f"I don't have a system action called '{action}', Boss.",
            )

        if platform.system() != "Darwin":
            return SkillResult(
                False,
                "System control is macOS only, Boss. I'm not on a Mac right now.",
            )

        try:
            if action == "volume_up":
                _run(["osascript", "-e", "set volume output volume ((output volume of (get volume settings)) + 10)"])
                return SkillResult(True, "Volume up.", spoken="Volume up, Boss.")

            if action == "volume_down":
                _run(["osascript", "-e", "set volume output volume ((output volume of (get volume settings)) - 10)"])
                return SkillResult(True, "Volume down.", spoken="Volume down, Boss.")

            if action == "volume_set":
                level = max(0, min(100, int(value if value is not None else 50)))
                _run(["osascript", "-e", f"set volume output volume {level}"])
                return SkillResult(True, f"Volume set to {level}.", spoken=f"Volume at {level}, Boss.")

            if action == "mute":
                _run(["osascript", "-e", "set volume output muted true"])
                return SkillResult(True, "Muted.", spoken="Muted, Boss.")

            if action == "unmute":
                _run(["osascript", "-e", "set volume output muted false"])
                return SkillResult(True, "Unmuted.", spoken="Sound back on, Boss.")

            if action == "lock":
                _run([
                    "osascript", "-e",
                    'tell application "System Events" to keystroke "q" using {command down, control down}',
                ])
                return SkillResult(True, "Locked.", spoken="Locking your Mac, Boss.")

            if action == "sleep":
                _run(["pmset", "sleepnow"])
                return SkillResult(True, "Sleeping.", spoken="Putting your Mac to sleep, Boss.")

            if action == "screenshot":
                out_dir = Path(config.get("workspace_dir")).expanduser()
                out_dir.mkdir(parents=True, exist_ok=True)
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                target = out_dir / f"screenshot_{stamp}.png"
                _run(["screencapture", "-x", str(target)], timeout=20)
                return SkillResult(
                    True,
                    f"Screenshot saved to {target}.",
                    data={"path": str(target)},
                    spoken="Screenshot taken, Boss.",
                )

            if action == "open_app":
                name = (app or "").strip().lower()
                if name not in ALLOWED_APPS:
                    return SkillResult(
                        False,
                        f"'{app}' isn't on my allowed app list, Boss.",
                    )
                _run(["open", "-a", app])
                return SkillResult(True, f"Opened {app}.", spoken=f"Opening {app}, Boss.")

            if action == "info":
                uname = platform.uname()
                return SkillResult(
                    True,
                    f"{uname.system} {uname.release} on {uname.machine}.",
                    data={
                        "system": uname.system,
                        "release": uname.release,
                        "machine": uname.machine,
                        "node": uname.node,
                    },
                    spoken=f"You're on {uname.system} {uname.release}, {uname.machine}.",
                )

            if action == "time":
                now = datetime.now().strftime("%A, %d %B %Y at %I:%M %p")
                return SkillResult(True, now, spoken=f"It's {now}, Boss.")

            if action == "battery":
                res = _run(["pmset", "-g", "batt"])
                return SkillResult(True, res.stdout.strip()[:400], spoken=res.stdout.strip()[:200])

            if action == "wifi":
                res = _run(["/System/Library/PrivateFrameworks/Apple80211.framework/Versions/Current/Resources/airport", "-I"])
                text = res.stdout.strip() or "Wi-Fi details unavailable, Boss."
                return SkillResult(True, text[:400], spoken=text[:200])

        except subprocess.TimeoutExpired:
            return SkillResult(False, "That system call timed out, Boss.")
        except Exception as exc:
            return SkillResult(False, f"System action failed, Boss: {exc}")

        return SkillResult(False, "I didn't complete that, Boss.")
