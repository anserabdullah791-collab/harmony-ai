"""
Forge workspaces — where projects live.

Every project sits under one root folder. Nothing outside that root can be
read or written, no matter what path a request asks for.
"""

from __future__ import annotations

import re
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from .. import config
from .languages import detect

NAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$")
MAX_FILE_BYTES = 2_000_000
IGNORED = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build"}


class WorkspaceError(Exception):
    """Something about the project or path is not allowed."""


def root() -> Path:
    base = Path(config.get("forge_dir", Path.home() / "HarmonyForge")).expanduser()
    base.mkdir(parents=True, exist_ok=True)
    return base.resolve()


def _safe_name(name: str) -> str:
    if not NAME_RE.match(name or ""):
        raise WorkspaceError(
            "Project names may use letters, numbers, dot, dash and underscore only."
        )
    return name


def project_path(name: str) -> Path:
    path = (root() / _safe_name(name)).resolve()
    if root() not in path.parents and path != root():
        raise WorkspaceError("That project is outside the workspace.")
    return path


def resolve(project: str, rel: str) -> Path:
    """
    Resolve a path inside a project.

    Rejects absolute paths, parent traversal and anything that escapes the
    project folder. This is the single choke point for file access.
    """
    base = project_path(project)
    rel = (rel or "").replace("\\", "/").strip()
    if rel.startswith("/") or re.match(r"^[a-zA-Z]:", rel):
        raise WorkspaceError("Absolute paths are not allowed.")
    if ".." in rel.split("/"):
        raise WorkspaceError("Parent traversal is not allowed.")

    target = (base / rel).resolve()
    if target != base and base not in target.parents:
        raise WorkspaceError("That path escapes the project.")
    return target


@dataclass
class Project:
    name: str
    path: Path
    created_at: float = field(default_factory=time.time)

    def as_dict(self) -> Dict[str, Any]:
        files = list_files(self.name)
        return {
            "name": self.name,
            "created_at": self.created_at,
            "file_count": len(files),
            "size_bytes": sum(f.get("size", 0) for f in files),
            "languages": sorted({f["language"] for f in files if f.get("language")}),
        }


def create(name: str, template: str = "empty") -> Project:
    path = project_path(name)
    if path.exists():
        raise WorkspaceError(f"A project called {name} already exists.")
    path.mkdir(parents=True)

    from . import templates

    templates.scaffold(name, template, path)
    return Project(name=name, path=path)


def open_project(name: str) -> Project:
    path = project_path(name)
    if not path.exists():
        raise WorkspaceError(f"No project called {name}.")
    return Project(name=name, path=path, created_at=path.stat().st_ctime)


def list_projects() -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for child in sorted(root().iterdir()):
        if child.is_dir() and not child.name.startswith("."):
            out.append(Project(child.name, child, child.stat().st_ctime).as_dict())
    return out


def delete_project(name: str) -> None:
    path = project_path(name)
    if not path.exists():
        raise WorkspaceError(f"No project called {name}.")
    shutil.rmtree(path)


def list_files(project: str, sub: str = "") -> List[Dict[str, Any]]:
    base = resolve(project, sub)
    if not base.exists():
        return []
    out: List[Dict[str, Any]] = []
    for item in sorted(base.rglob("*")):
        if any(part in IGNORED for part in item.parts):
            continue
        rel = item.relative_to(project_path(project)).as_posix()
        if item.is_dir():
            out.append({"path": rel, "type": "dir"})
        else:
            lang = detect(item.name)
            out.append({
                "path": rel,
                "type": "file",
                "size": item.stat().st_size,
                "language": lang.name if lang else None,
            })
    return out


def read_file(project: str, rel: str) -> Dict[str, Any]:
    path = resolve(project, rel)
    if not path.exists() or not path.is_file():
        raise WorkspaceError(f"{rel} does not exist.")
    if path.stat().st_size > MAX_FILE_BYTES:
        raise WorkspaceError("That file is too large to open here.")
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise WorkspaceError("That file is not text.")
    lang = detect(path.name)
    return {
        "path": rel,
        "content": text,
        "language": lang.name if lang else "plaintext",
        "size": path.stat().st_size,
        "lines": text.count("\n") + 1,
    }


def write_file(project: str, rel: str, content: str) -> Dict[str, Any]:
    if len(content.encode("utf-8")) > MAX_FILE_BYTES:
        raise WorkspaceError("That file is too large to write.")
    path = resolve(project, rel)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    lang = detect(path.name)
    return {
        "path": rel,
        "bytes": path.stat().st_size,
        "language": lang.name if lang else "plaintext",
    }


def delete_file(project: str, rel: str) -> None:
    path = resolve(project, rel)
    if path.is_dir():
        shutil.rmtree(path)
    elif path.exists():
        path.unlink()
    else:
        raise WorkspaceError(f"{rel} does not exist.")


def rename(project: str, old: str, new: str) -> None:
    src = resolve(project, old)
    dst = resolve(project, new)
    if not src.exists():
        raise WorkspaceError(f"{old} does not exist.")
    dst.parent.mkdir(parents=True, exist_ok=True)
    src.rename(dst)


def search(project: str, query: str, limit: int = 60) -> List[Dict[str, Any]]:
    hits: List[Dict[str, Any]] = []
    needle = query.lower()
    for item in list_files(project):
        if item["type"] != "file":
            continue
        try:
            text = resolve(project, item["path"]).read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for number, line in enumerate(text.splitlines(), 1):
            if needle in line.lower():
                hits.append({
                    "path": item["path"],
                    "line": number,
                    "text": line.strip()[:200],
                })
                if len(hits) >= limit:
                    return hits
    return hits
