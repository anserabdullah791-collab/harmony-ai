"""
Camera capture — seeing things only when he says so.

Three rules are baked into this module rather than promised in a README.

1. Nothing captures without a command. There is no timer here, no scheduler
   hook, no "keep an eye on things" mode. `capture()` must be called, and the
   only callers are the camera skill and an explicit dashboard press.

2. Every capture is recorded before it happens and again after, with what was
   captured and why. If the log has a gap, that is a bug worth finding.

3. Nothing leaves the machine. Files land in ~/Harmony/Camera, mode 0600, and
   are never uploaded anywhere. A photograph of the boss's room is not
   telemetry.

The honest limit: on macOS the camera belongs to the *process*, and macOS will
show its own green light and ask once for permission. Harmony cannot hide that,
and would not if she could. On Linux the same applies through v4l2. In the
browser she uses getUserMedia, which the browser gates per site.
"""

from __future__ import annotations

import base64
import json
import os
import platform
import shutil
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

CAMERA_DIR = Path.home() / "Harmony" / "Camera"
STATE_FILE = Path("harmony/data/camera_state.json")

# A single photo. Nothing longer, because a longer open shutter is a different
# kind of thing and should need a different kind of yes.
PHOTO_TIMEOUT = 12
VIDEO_MAX_SECONDS = 30
VIDEO_TIMEOUT = 45


@dataclass
class Capture:
    """One thing the camera saw."""

    ok: bool
    path: str = ""
    kind: str = "photo"
    message: str = ""
    backend: str = ""
    seconds: float = 0.0
    size: int = 0

    def as_dict(self) -> Dict[str, Any]:
        return {
            "ok": self.ok,
            "path": self.path,
            "kind": self.kind,
            "message": self.message,
            "backend": self.backend,
            "seconds": self.seconds,
            "size": self.size,
        }


# --------------------------------------------------------------------------
# Consent state. Written before and after every capture so the dashboard can
# show a live indicator and the audit log can prove when the lens was open.
# --------------------------------------------------------------------------

def _write_state(payload: Dict[str, Any]) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    os.replace(tmp, STATE_FILE)
    try:
        os.chmod(STATE_FILE, 0o600)
    except OSError:
        pass


def read_state() -> Dict[str, Any]:
    if not STATE_FILE.exists():
        return {"capturing": False, "last": None, "captures": 0}
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"capturing": False, "last": None, "captures": 0}


# --------------------------------------------------------------------------
# Backends
# --------------------------------------------------------------------------

def _which(name: str) -> Optional[str]:
    return shutil.which(name)


def _platform() -> str:
    system = platform.system().lower()
    if system == "darwin":
        return "macos"
    if system == "linux":
        return "linux"
    if system == "windows":
        return "windows"
    return system or "unknown"


def available() -> Dict[str, Any]:
    """
    What can actually capture here? Answered honestly, because a Connect button
    that cannot work is worse than a clear no.
    """
    system = _platform()
    ffmpeg = _which("ffmpeg")
    imagesnap = _which("imagesnap")

    backend = ""
    if system == "macos":
        if ffmpeg:
            backend = "ffmpeg-avfoundation"
        elif imagesnap:
            backend = "imagesnap"
    elif system == "linux":
        if ffmpeg and Path("/dev/video0").exists():
            backend = "ffmpeg-v4l2"
    elif system == "windows":
        if ffmpeg:
            backend = "ffmpeg-dshow"

    return {
        "platform": system,
        "backend": backend,
        "can_capture": bool(backend),
        "browser_fallback": True,
        "ffmpeg": bool(ffmpeg),
        "imagesnap": bool(imagesnap),
        "devices_route": "/dev/video0" if system == "linux" else "",
        "note": _availability_note(system, backend),
    }


def _availability_note(system: str, backend: str) -> str:
    if backend:
        return f"Ready on {system} through {backend}."
    if system == "macos":
        return ("No capture tool found. Install ffmpeg with 'brew install ffmpeg', "
                "or imagesnap with 'brew install imagesnap'.")
    if system == "linux":
        if not _which("ffmpeg"):
            return "ffmpeg is not installed, so nothing can read the camera."
        return ("ffmpeg is here but /dev/video0 does not exist, so there is no "
                "camera attached to this machine.")
    if system == "windows":
        return "Install ffmpeg and add it to PATH."
    return f"Camera capture is not implemented for {system}."


def _timestamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def _target(kind: str) -> Path:
    day = CAMERA_DIR / datetime.now().strftime("%Y-%m-%d")
    day.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(day, 0o700)
    except OSError:
        pass
    suffix = "jpg" if kind == "photo" else "mp4"
    return day / f"{_timestamp()}.{suffix}"


def _input_args(system: str, index: int) -> List[str]:
    if system == "macos":
        return ["-f", "avfoundation", "-framerate", "30", "-i", f"{index}:none"]
    if system == "linux":
        return ["-f", "v4l2", "-i", f"/dev/video{index}"]
    if system == "windows":
        return ["-f", "dshow", "-i", f"video={index}"]
    return []


def capture_photo(index: int = 0) -> Capture:
    """
    Take one still. Short, logged, and refused if nothing can actually capture.
    """
    system = _platform()
    target = _target("photo")
    info = available()

    if not info["can_capture"]:
        return Capture(False, message=info["note"], backend="none")

    _write_state({"capturing": True, "kind": "photo", "started": datetime.now().isoformat(),
                  "last": read_state().get("last"),
                  "captures": int(read_state().get("captures", 0))})

    started = datetime.now()
    try:
        if info["backend"] == "imagesnap":
            command = [info["imagesnap"] or "imagesnap", "-q", str(target)]
        else:
            command = [info["ffmpeg"] or "ffmpeg", "-y", "-loglevel", "error"]
            command += _input_args(system, index)
            command += ["-frames:v", "1", "-q:v", "2", str(target)]

        proc = subprocess.run(command, capture_output=True, text=True,
                              timeout=PHOTO_TIMEOUT)
        seconds = (datetime.now() - started).total_seconds()

        if proc.returncode != 0 or not target.exists():
            error = (proc.stderr or "").strip()[:300]
            return Capture(
                False,
                message=_explain_failure(error, system),
                backend=info["backend"],
                seconds=round(seconds, 2),
            )

        try:
            os.chmod(target, 0o600)
        except OSError:
            pass

        size = target.stat().st_size
        _note_capture(target, "photo", size)

        return Capture(True, path=str(target), kind="photo", backend=info["backend"],
                       seconds=round(seconds, 2), size=size,
                       message=f"Photo saved, {size // 1024} KB.")
    except subprocess.TimeoutExpired:
        return Capture(False, message="The camera did not answer in time.",
                       backend=info["backend"])
    except Exception as exc:  # noqa: BLE001
        return Capture(False, message=f"Camera failed: {exc}", backend=info["backend"])
    finally:
        state = read_state()
        state["capturing"] = False
        _write_state(state)


def capture_video(seconds: float = 5.0, index: int = 0) -> Capture:
    """
    Record a short clip. Capped, because an unbounded recording is surveillance
    rather than a command.
    """
    seconds = max(1.0, min(float(seconds or 5.0), VIDEO_MAX_SECONDS))
    system = _platform()
    info = available()

    if not info["can_capture"]:
        return Capture(False, kind="video", message=info["note"], backend="none")
    if not info["ffmpeg"]:
        return Capture(False, kind="video", backend=info["backend"],
                       message="Video needs ffmpeg. Install it with 'brew install ffmpeg'.")

    target = _target("video")
    _write_state({"capturing": True, "kind": "video", "started": datetime.now().isoformat(),
                  "last": read_state().get("last"),
                  "captures": int(read_state().get("captures", 0))})

    started = datetime.now()
    try:
        command = [info["ffmpeg"], "-y", "-loglevel", "error"]
        command += _input_args(system, index)
        command += ["-t", str(seconds), "-c:v", "libx264", "-preset", "veryfast", str(target)]

        proc = subprocess.run(command, capture_output=True, text=True, timeout=VIDEO_TIMEOUT)
        elapsed = (datetime.now() - started).total_seconds()

        if proc.returncode != 0 or not target.exists():
            return Capture(False, kind="video", backend=info["backend"],
                           seconds=round(elapsed, 2),
                           message=_explain_failure((proc.stderr or "").strip()[:300], system))

        try:
            os.chmod(target, 0o600)
        except OSError:
            pass

        size = target.stat().st_size
        _note_capture(target, "video", size)
        return Capture(True, path=str(target), kind="video", backend=info["backend"],
                       seconds=round(elapsed, 2), size=size,
                       message=f"{seconds:.0f} second clip saved, {size // 1024} KB.")
    except subprocess.TimeoutExpired:
        return Capture(False, kind="video", backend=info["backend"],
                       message="Recording timed out.")
    except Exception as exc:  # noqa: BLE001
        return Capture(False, kind="video", backend=info["backend"],
                       message=f"Recording failed: {exc}")
    finally:
        state = read_state()
        state["capturing"] = False
        _write_state(state)


def _note_capture(path: Path, kind: str, size: int) -> None:
    state = read_state()
    state.update({
        "capturing": False,
        "last": {
            "path": str(path),
            "kind": kind,
            "size": size,
            "at": datetime.now().isoformat(timespec="seconds"),
        },
        "captures": int(state.get("captures", 0)) + 1,
    })
    _write_state(state)


def _explain_failure(error: str, system: str) -> str:
    """
    Turn ffmpeg noise into something he can act on. macOS permission failures
    are the common one and they are not obvious from the raw text.
    """
    lowered = (error or "").lower()

    if "not authorized" in lowered or "permission" in lowered or "tcc" in lowered:
        return ("macOS blocked the camera. Open System Settings, Privacy and Security, "
                "Camera, and allow Terminal, then try again.")
    if "no such file" in lowered or "cannot open" in lowered or "input/output error" in lowered:
        return ("No camera answered. Check that nothing else is using it, and that the "
                "device index is right.")
    if "already in use" in lowered or "busy" in lowered:
        return "The camera is busy in another app. Close it and ask me again."
    if not error:
        return "The camera returned nothing."
    return f"Camera error: {error}"


# --------------------------------------------------------------------------
# Browser capture. The phone has a camera too, and on a phone this is the
# better path: getUserMedia is gated by the browser per site.
# --------------------------------------------------------------------------

def save_upload(data_url: str, kind: str = "photo") -> Capture:
    """
    Accept a frame the browser captured and store it the same way, with the
    same permissions and the same logging.
    """
    if not data_url or "," not in data_url:
        return Capture(False, message="No image data arrived.", backend="browser")

    header, _, encoded = data_url.partition(",")
    if "base64" not in header:
        return Capture(False, message="Image data was not base64.", backend="browser")

    try:
        raw = base64.b64decode(encoded, validate=False)
    except Exception:  # noqa: BLE001
        return Capture(False, message="Image data could not be decoded.", backend="browser")

    if len(raw) > 12 * 1024 * 1024:
        return Capture(False, message="That image is too large to keep.", backend="browser")

    target = _target("photo" if kind == "photo" else "video")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    try:
        os.chmod(target, 0o600)
    except OSError:
        pass

    _note_capture(target, "photo", len(raw))
    return Capture(True, path=str(target), kind="photo", backend="browser",
                   size=len(raw), message=f"Captured from your browser, {len(raw) // 1024} KB.")


# --------------------------------------------------------------------------
# Reading the gallery
# --------------------------------------------------------------------------

def list_captures(limit: int = 40) -> List[Dict[str, Any]]:
    if not CAMERA_DIR.exists():
        return []

    files: List[Path] = []
    for path in CAMERA_DIR.rglob("*"):
        if path.is_file() and path.suffix.lower() in {".jpg", ".jpeg", ".png", ".mp4", ".mov"}:
            files.append(path)

    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)

    rows = []
    for path in files[:limit]:
        try:
            stat = path.stat()
        except OSError:
            continue
        rows.append({
            "name": path.name,
            "path": str(path),
            "kind": "video" if path.suffix.lower() in {".mp4", ".mov"} else "photo",
            "size": stat.st_size,
            "at": datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds"),
        })
    return rows


def latest_photo() -> Optional[Path]:
    for row in list_captures(20):
        if row["kind"] == "photo":
            return Path(row["path"])
    return None


def delete_capture(name: str) -> bool:
    """
    Delete one capture by filename. Deliberately narrow: a name only, resolved
    inside the camera directory, so a path cannot reach outside it.
    """
    safe = Path(name).name
    for row in list_captures(500):
        if Path(row["path"]).name == safe:
            try:
                Path(row["path"]).unlink()
                return True
            except OSError:
                return False
    return False
