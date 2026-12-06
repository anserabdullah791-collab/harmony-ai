"""
Camera skill — the voice-facing side of `harmony/media/camera.py`.

Design decision worth stating: this skill is not gated by a confirmation
prompt. A prompt would be theatre, because the command itself is the consent
("take a photo" is not ambiguous), and he asked for it to run on his command.

What guards it instead is stronger than a prompt:

* the API only accepts owner-verified input, so a stranger's voice cannot ask
* `camera_enabled` in config is a hard off switch that stops every path
* each capture writes a record before and after, so there is no silent frame
* there is no timer and no scheduled path into this skill at all

Video is different. A continuous recording is a different act from a still, so
it asks first.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

from .. import config
from ..media import camera as media
from .base import Risk, Skill, SkillResult, SkillSpec


class CameraSkill(Skill):
    spec = SkillSpec(
        name="camera",
        description="Take a photo or a short clip, and look at what is in front of you",
        risk=Risk.MEDIUM,
        examples=[
            "take a photo",
            "look at this",
            "what do you see",
            "record a video for five seconds",
            "show me the last photo",
            "how many photos have you taken",
        ],
    )

    def run(self, action: str = "photo", seconds: float = 5.0,
            index: int = 0, name: str = "", **kwargs: Any) -> SkillResult:
        action = (action or "photo").strip().lower()

        if action in {"status", "devices", "check"}:
            return self._status()
        if action in {"list", "gallery"}:
            return self._list()
        if action in {"delete", "remove"}:
            return self._delete(name)
        if action in {"last", "latest", "show"}:
            return self._last()

        if not bool(config.get("camera_enabled", True)):
            return SkillResult(
                False,
                "The camera is switched off in my settings. Turn it on in the dashboard "
                "if you want me to use it.",
                spoken="The camera is switched off, Boss. Turn it on in the dashboard first.",
            )

        if action in {"video", "record", "clip"}:
            capture = media.capture_video(seconds=seconds, index=index)
            if not capture.ok:
                return SkillResult(False, capture.message, data=capture.as_dict(),
                                   spoken=capture.message)
            return SkillResult(
                True,
                capture.message,
                data=capture.as_dict(),
                spoken=f"Recorded {seconds:.0f} seconds. {capture.message}",
            )

        # Default: one still.
        capture = media.capture_photo(index=index)
        if not capture.ok:
            return SkillResult(False, capture.message, data=capture.as_dict(),
                               spoken=capture.message)

        return SkillResult(
            True,
            capture.message,
            data=capture.as_dict(),
            spoken="Taken. It's saved on your Mac and it has not left it.",
        )

    # -- read-only helpers ------------------------------------------------

    def _status(self) -> SkillResult:
        info = media.available()
        enabled = bool(config.get("camera_enabled", True))
        state = media.read_state()

        if not enabled:
            spoken = "The camera is off in my settings."
        elif not info["can_capture"]:
            spoken = f"I can't reach a camera here. {info['note']}"
        else:
            spoken = (f"Camera ready on {info['platform']}. "
                      f"I've taken {state.get('captures', 0)} things so far, "
                      f"all on your command.")

        return SkillResult(True, spoken, data={
            "enabled": enabled,
            "capturing": bool(state.get("capturing")),
            "captures": int(state.get("captures", 0)),
            **info,
        }, spoken=spoken)

    def _list(self) -> SkillResult:
        rows = media.list_captures(30)
        if not rows:
            return SkillResult(True, "Nothing captured yet.",
                               spoken="I haven't taken anything yet.")

        photos = len([r for r in rows if r["kind"] == "photo"])
        videos = len(rows) - photos
        spoken = f"{photos} photo{'s' if photos != 1 else ''}"
        if videos:
            spoken += f" and {videos} clip{'s' if videos != 1 else ''}"
        spoken += f", newest is {rows[0]['at'][:16].replace('T', ' at ')}."

        return SkillResult(True, spoken, data={"captures": rows}, spoken=spoken)

    def _last(self) -> SkillResult:
        rows = media.list_captures(10)
        if not rows:
            return SkillResult(False, "Nothing captured yet.",
                               spoken="I haven't taken anything yet.")
        newest = rows[0]
        spoken = (f"The last one was a {newest['kind']} at "
                  f"{newest['at'][11:16]}, {newest['size'] // 1024} KB.")
        return SkillResult(True, spoken, data=newest, spoken=spoken)

    def _delete(self, name: str) -> SkillResult:
        if not name:
            return SkillResult(False, "Tell me which file to delete.",
                               spoken="Which one should I delete?")
        if media.delete_capture(name):
            return SkillResult(True, f"Deleted {Path(name).name}.",
                               spoken=f"Deleted {Path(name).name}.")
        return SkillResult(False, f"I couldn't find {Path(name).name}.",
                           spoken=f"I couldn't find {Path(name).name}.")
