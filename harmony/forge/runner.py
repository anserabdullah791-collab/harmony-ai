"""
Running and checking projects.

Harmony can execute what she writes, but only inside the project folder, only
with a timeout, and never through a shell that a stray string could escape.
"""

from __future__ import annotations

import os
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from .. import config
from . import workspace
from .languages import detect

# Entry files we look for, in order of preference.
# index.html comes first: a folder with a page in it is a site to preview,
# not a script to execute.
ENTRY_CANDIDATES = (
    "index.html",
    "main.py",
    "app.py",
    "server.py",
    "index.js",
    "server.js",
    "main.go",
    "main.rs",
    "main.dart",
)

# Interpreters Harmony is willing to launch. Anything else is refused.
ALLOWED_RUNNERS = {"python3", "python", "node", "npx", "bash", "php", "ruby", "dart", "lua", "Rscript"}


def _limit() -> int:
    return int(config.get("forge_max_run_seconds", 45))


def syntax_check(project: str, rel: str) -> Dict[str, Any]:
    """Compile one file without running it."""
    lang = detect(rel)
    if not lang or not lang.checker:
        return {"ok": True, "error": "", "skipped": True}

    path = workspace.resolve(project, rel)
    if not path.exists():
        return {"ok": False, "error": "File does not exist."}

    command = lang.checker.format(file=shlex.quote(str(path)))
    try:
        completed = subprocess.run(
            command,
            shell=True,
            cwd=str(workspace.project_path(project)),
            capture_output=True,
            text=True,
            timeout=30,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "The syntax check timed out."}

    if completed.returncode == 0:
        return {"ok": True, "error": "", "skipped": False}

    message = (completed.stderr or completed.stdout or "").strip()
    return {"ok": False, "error": message[:2000] or "Syntax error."}


def _pick_entry(project: str) -> Optional[str]:
    for candidate in ENTRY_CANDIDATES:
        try:
            path = workspace.resolve(project, candidate)
        except workspace.WorkspaceError:
            continue
        if path.exists() and path.is_file():
            return candidate
    return None


def _build_command(rel: str, path: Path) -> Optional[List[str]]:
    lang = detect(rel)
    if not lang or not lang.runner:
        return None

    command = lang.runner.format(file=str(path))
    parts = shlex.split(command)
    if not parts or parts[0] not in ALLOWED_RUNNERS:
        return None
    return parts


def run_project(project: str, entry: Optional[str] = None) -> Dict[str, Any]:
    """
    Execute a project's entry file and return its output.

    Static sites have nothing to execute — they are served for preview instead.
    """
    if not config.get("forge_allow_run", True):
        return {"ok": False, "output": "", "error": "Running code is switched off in settings."}

    entry = entry or _pick_entry(project)

    # A page alongside a script is still a page.
    if entry and entry.endswith(".js"):
        try:
            has_page = workspace.resolve(project, "index.html").exists()
        except workspace.WorkspaceError:
            has_page = False
        if has_page:
            entry = "index.html"
    if not entry:
        return {
            "ok": False,
            "output": "",
            "error": "No entry file found. Add main.py, index.js or index.html.",
        }

    path = workspace.resolve(project, entry)

    if entry.endswith((".html", ".htm")):
        return {
            "ok": True,
            "output": "Static site — open the preview to view it.",
            "error": "",
            "preview": f"/api/forge/projects/{project}/preview",
            "entry": entry,
            "seconds": 0.0,
        }

    command = _build_command(entry, path)
    if not command:
        return {
            "ok": False,
            "output": "",
            "error": f"I don't have a safe way to run {entry}.",
            "entry": entry,
        }

    environment = dict(os.environ)
    environment["PYTHONUNBUFFERED"] = "1"
    environment.pop("HARMONY_SECRET", None)

    try:
        completed = subprocess.run(
            command,
            cwd=str(workspace.project_path(project)),
            capture_output=True,
            text=True,
            timeout=_limit(),
            env=environment,
        )
    except subprocess.TimeoutExpired as exc:
        partial = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
        return {
            "ok": False,
            "output": partial[-4000:],
            "error": f"Stopped after {_limit()} seconds.",
            "entry": entry,
            "seconds": float(_limit()),
        }
    except FileNotFoundError:
        return {
            "ok": False,
            "output": "",
            "error": f"{command[0]} is not installed on this Mac.",
            "entry": entry,
        }

    output = (completed.stdout or "") + (completed.stderr or "")
    return {
        "ok": completed.returncode == 0,
        "output": output[-8000:],
        "error": "" if completed.returncode == 0 else f"Exit code {completed.returncode}",
        "entry": entry,
        "seconds": 0.0,
    }


def install_dependencies(project: str) -> Dict[str, Any]:
    """Install a project's declared dependencies, if it has any."""
    base = workspace.project_path(project)

    if (base / "requirements.txt").exists():
        command = [sys.executable, "-m", "pip", "install", "-q", "-r", "requirements.txt"]
        label = "pip"
    elif (base / "package.json").exists():
        command = ["npm", "install", "--silent"]
        label = "npm"
    else:
        return {"ok": True, "output": "Nothing to install.", "manager": None}

    try:
        completed = subprocess.run(
            command,
            cwd=str(base),
            capture_output=True,
            text=True,
            timeout=180,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "output": "", "error": "Install timed out.", "manager": label}
    except FileNotFoundError:
        return {"ok": False, "output": "", "error": f"{label} is not installed.", "manager": label}

    return {
        "ok": completed.returncode == 0,
        "output": ((completed.stdout or "") + (completed.stderr or ""))[-4000:],
        "error": "" if completed.returncode == 0 else f"Exit code {completed.returncode}",
        "manager": label,
    }
