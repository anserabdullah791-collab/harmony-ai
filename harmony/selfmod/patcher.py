"""
Self-update.

Harmony can read her own source, propose a change to it, test that change, and
keep it — or throw it away. The rules are deliberately strict:

    1. every change is backed up first
    2. every touched Python file is compiled before it is kept
    3. one failure rolls the whole change back
    4. nothing is pushed to GitHub without the boss saying so

She is not allowed to edit her own safety rules. That is the one boundary that
does not move.
"""

from __future__ import annotations

import json
import os
import py_compile
import shutil
import subprocess
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from .. import config
from ..forge import llm
from . import integrity

PACKAGE_ROOT = integrity.PACKAGE_ROOT
PROJECT_ROOT = PACKAGE_ROOT.parent
BACKUP_ROOT = Path(config.get("data_dir", PACKAGE_ROOT / "data")) / "backups"

# Files Harmony must never rewrite on her own.
# Paths are relative to the `harmony` package root.
PROTECTED = {
    "selfmod/patcher.py",
    "security/guard.py",
    "security/hardening.py",
}

MAX_PATCH_BYTES = 400_000


class SelfUpdateError(Exception):
    """The change is not allowed, or it failed its checks."""


@dataclass
class Change:
    path: str
    content: str
    reason: str = ""


@dataclass
class Proposal:
    id: str
    instruction: str
    explanation: str
    changes: List[Change] = field(default_factory=list)
    provider: str = "builtin"
    created_at: float = field(default_factory=time.time)
    applied: bool = False

    def as_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "instruction": self.instruction,
            "explanation": self.explanation,
            "provider": self.provider,
            "applied": self.applied,
            "created_at": self.created_at,
            "changes": [
                {
                    "path": c.path,
                    "reason": c.reason,
                    "lines": c.content.count("\n") + 1,
                    "bytes": len(c.content.encode("utf-8")),
                }
                for c in self.changes
            ],
        }


_PROPOSALS: Dict[str, Proposal] = {}
PROPOSAL_DIR = Path(config.get("data_dir", PACKAGE_ROOT / "data")) / "proposals"


def _save_proposal(proposal: Proposal) -> None:
    PROPOSAL_DIR.mkdir(parents=True, exist_ok=True)
    path = PROPOSAL_DIR / f"{proposal.id}.json"
    path.write_text(
        json.dumps(
            {
                "id": proposal.id,
                "instruction": proposal.instruction,
                "explanation": proposal.explanation,
                "provider": proposal.provider,
                "created_at": proposal.created_at,
                "applied": proposal.applied,
                "changes": [
                    {"path": c.path, "content": c.content, "reason": c.reason}
                    for c in proposal.changes
                ],
            }
        ),
        encoding="utf-8",
    )


def load_proposal(proposal_id: str) -> Proposal:
    """Fetch a proposal, from memory or from disk."""
    if proposal_id in _PROPOSALS:
        return _PROPOSALS[proposal_id]

    path = PROPOSAL_DIR / f"{proposal_id}.json"
    if not path.exists():
        raise SelfUpdateError("That proposal is gone. Ask me again.")

    data = json.loads(path.read_text(encoding="utf-8"))
    proposal = Proposal(
        id=data["id"],
        instruction=data.get("instruction", ""),
        explanation=data.get("explanation", ""),
        provider=data.get("provider", ""),
        created_at=data.get("created_at", 0.0),
        applied=data.get("applied", False),
        changes=[Change(c["path"], c["content"], c.get("reason", "")) for c in data.get("changes", [])],
    )
    _PROPOSALS[proposal_id] = proposal
    return proposal

SYSTEM_PROMPT = """You are Harmony, editing your own Python source code.

You are a careful senior engineer working on a live system. Rules:

1. Return ONLY valid JSON: {"explanation": "...", "changes": [{"path": "...", "content": "...", "reason": "..."}]}
2. `path` is relative to the `harmony` package root, for example "core/brain.py".
3. `content` is the complete new file. Never a fragment, never a diff.
4. Keep the existing public functions and their signatures working.
5. Never remove or weaken safety checks, permission prompts or audit logging.
6. Never add network calls that send the boss's data anywhere.
7. Keep the code style of the file you are editing.
8. If the request cannot be done safely, return {"explanation": "...", "changes": []}.
"""


def _read_own(rel: str) -> Optional[str]:
    path = (PACKAGE_ROOT / rel).resolve()
    if PACKAGE_ROOT not in path.parents:
        return None
    if not path.exists() or not path.is_file():
        return None
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _source_map(limit_files: int = 40) -> str:
    """A compact map of her own source so the model knows where things live."""
    lines: List[str] = []
    count = 0
    for path in sorted(PACKAGE_ROOT.rglob("*.py")):
        if "__pycache__" in path.parts or "data" in path.parts:
            continue
        rel = path.relative_to(PACKAGE_ROOT).as_posix()
        try:
            body = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        head = "\n".join(
            line for line in body.splitlines()
            if line.startswith(("class ", "def ", "    def "))
        )
        lines.append(f"--- {rel} ({len(body.splitlines())} lines) ---\n{head[:900]}")
        count += 1
        if count >= limit_files:
            break
    return "\n\n".join(lines)


def propose(instruction: str, target: Optional[str] = None) -> Proposal:
    """Work out what to change. Nothing is written."""
    if not config.get("self_update_enabled", True):
        raise SelfUpdateError("Self-update is switched off in settings.")

    if not instruction.strip():
        raise SelfUpdateError("Tell me what to change.")

    if not llm.available()["usable"]:
        raise SelfUpdateError(
            "I need a model key to rewrite my own code safely. Add OPENAI_API_KEY "
            "or ANTHROPIC_API_KEY to .env, then ask again."
        )

    if target:
        body = _read_own(target)
        if body is None:
            raise SelfUpdateError(f"I don't have a file at {target}.")
        context = f"--- {target} ---\n{body}"
    else:
        context = _source_map()

    prompt = f"""My source tree:

{context}

Change I want:
{instruction}

Return the JSON described in your instructions."""

    result = llm.complete(SYSTEM_PROMPT, prompt, temperature=0.1, max_tokens=8000)
    if not result.ok:
        raise SelfUpdateError(result.error)

    data = llm.extract_json(result.text)
    if not isinstance(data, dict):
        raise SelfUpdateError("The model answered in a shape I could not read.")

    changes: List[Change] = []
    for raw in data.get("changes", []):
        if not isinstance(raw, dict):
            continue
        rel = str(raw.get("path", "")).strip().lstrip("/")
        content = raw.get("content", "")
        if not rel or not isinstance(content, str):
            continue
        if ".." in rel.split("/"):
            continue
        if rel in PROTECTED:
            raise SelfUpdateError(
                f"I won't rewrite {rel}. My safety code stays under your hand, not mine."
            )
        if len(content.encode("utf-8")) > MAX_PATCH_BYTES:
            raise SelfUpdateError(f"{rel} is too large for a self-update.")
        changes.append(Change(rel, content, str(raw.get("reason", ""))))

    proposal = Proposal(
        id=uuid.uuid4().hex[:12],
        instruction=instruction,
        explanation=str(data.get("explanation", "")).strip() or "No change proposed.",
        changes=changes,
        provider=f"{result.provider}:{result.model}",
    )
    _PROPOSALS[proposal.id] = proposal
    _save_proposal(proposal)
    return proposal


def diff(proposal: Proposal) -> List[Dict[str, Any]]:
    """A readable before/after for each file."""
    import difflib

    out: List[Dict[str, Any]] = []
    for change in proposal.changes:
        before = _read_own(change.path) or ""
        after = change.content
        delta = list(
            difflib.unified_diff(
                before.splitlines(),
                after.splitlines(),
                fromfile=f"a/{change.path}",
                tofile=f"b/{change.path}",
                lineterm="",
                n=2,
            )
        )
        out.append(
            {
                "path": change.path,
                "reason": change.reason,
                "added": sum(1 for line in delta if line.startswith("+") and not line.startswith("+++")),
                "removed": sum(1 for line in delta if line.startswith("-") and not line.startswith("---")),
                "diff": "\n".join(delta[:400]),
            }
        )
    return out


def _backup(paths: List[str]) -> Path:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    folder = BACKUP_ROOT / stamp
    folder.mkdir(parents=True, exist_ok=True)
    for rel in paths:
        source = PACKAGE_ROOT / rel
        if not source.exists():
            continue
        target = folder / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    (folder / "manifest.json").write_text(
        json.dumps({"files": paths, "created_at": time.time()}, indent=2),
        encoding="utf-8",
    )
    return folder


def _compiles(path: Path) -> Optional[str]:
    try:
        py_compile.compile(str(path), doraise=True)
        return None
    except py_compile.PyCompileError as exc:
        return str(exc)
    except OSError as exc:
        return str(exc)


def apply(proposal: Proposal) -> Dict[str, Any]:
    """Write the change, prove it compiles, and keep it — or roll back."""
    if not proposal.changes:
        raise SelfUpdateError("There is nothing to apply.")
    if proposal.applied:
        raise SelfUpdateError("That change was already applied.")

    paths = [c.path for c in proposal.changes]
    backup_dir = _backup(paths)
    written: List[str] = []

    try:
        for change in proposal.changes:
            target = (PACKAGE_ROOT / change.path).resolve()
            if PACKAGE_ROOT not in target.parents:
                raise SelfUpdateError(f"{change.path} is outside my source tree.")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(change.content, encoding="utf-8")
            written.append(change.path)

        if config.get("self_update_require_tests", True):
            for rel in written:
                if not rel.endswith(".py"):
                    continue
                problem = _compiles(PACKAGE_ROOT / rel)
                if problem:
                    raise SelfUpdateError(f"{rel} does not compile:\n{problem}")

        proposal.applied = True
        _save_proposal(proposal)
        integrity.save_manifest()

        return {
            "ok": True,
            "proposal_id": proposal.id,
            "written": written,
            "backup": str(backup_dir),
            "restart_required": True,
            "message": "Change applied and compiled. Restart Harmony to load it.",
        }

    except Exception as exc:
        for rel in written:
            saved = backup_dir / rel
            target = PACKAGE_ROOT / rel
            if saved.exists():
                shutil.copy2(saved, target)
            elif target.exists():
                target.unlink()
        raise SelfUpdateError(f"Rolled back: {exc}") from exc


def rollback(backup_name: str) -> Dict[str, Any]:
    """Restore a previous backup."""
    folder = (BACKUP_ROOT / backup_name).resolve()
    if BACKUP_ROOT not in folder.parents or not folder.exists():
        raise SelfUpdateError("No such backup.")

    meta_path = folder / "manifest.json"
    if not meta_path.exists():
        raise SelfUpdateError("That backup has no manifest.")

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    restored: List[str] = []
    for rel in meta.get("files", []):
        source = folder / rel
        if not source.exists():
            continue
        target = PACKAGE_ROOT / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        restored.append(rel)

    integrity.save_manifest()
    return {"ok": True, "restored": restored, "restart_required": True}


def backups() -> List[Dict[str, Any]]:
    if not BACKUP_ROOT.exists():
        return []
    out: List[Dict[str, Any]] = []
    for folder in sorted(BACKUP_ROOT.iterdir(), reverse=True):
        if not folder.is_dir():
            continue
        meta_path = folder / "manifest.json"
        files: List[str] = []
        if meta_path.exists():
            try:
                files = json.loads(meta_path.read_text(encoding="utf-8")).get("files", [])
            except (json.JSONDecodeError, OSError):
                pass
        out.append({"name": folder.name, "files": files})
    return out


# ---------------------------------------------------------------------------
# Git
# ---------------------------------------------------------------------------

def _git(*args: str, timeout: int = 60) -> Dict[str, Any]:
    try:
        completed = subprocess.run(
            ["git", *args],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except FileNotFoundError:
        return {"ok": False, "output": "git is not installed.", "code": 127}
    except subprocess.TimeoutExpired:
        return {"ok": False, "output": "git timed out.", "code": 124}

    return {
        "ok": completed.returncode == 0,
        "output": ((completed.stdout or "") + (completed.stderr or "")).strip()[-4000:],
        "code": completed.returncode,
    }


def git_status() -> Dict[str, Any]:
    branch = _git("rev-parse", "--abbrev-ref", "HEAD")
    status = _git("status", "--porcelain")
    remote = _git("remote", "get-url", "origin")
    log = _git("log", "--oneline", "-5")

    return {
        "ok": status["ok"],
        "branch": branch["output"] if branch["ok"] else "",
        "clean": status["ok"] and not status["output"],
        "changes": status["output"].splitlines() if status["output"] else [],
        "remote": remote["output"] if remote["ok"] else "",
        "recent": log["output"].splitlines() if log["output"] else [],
    }


def git_commit(message: str, push: bool = False) -> Dict[str, Any]:
    """Stage everything, commit, and optionally push."""
    if not message.strip():
        raise SelfUpdateError("A commit needs a message.")

    added = _git("add", "-A")
    if not added["ok"]:
        return {"ok": False, "stage": added["output"], "message": "Could not stage changes."}

    status = _git("status", "--porcelain")
    if not status["output"]:
        return {"ok": True, "committed": False, "message": "Nothing to commit."}

    commit = _git("commit", "-m", message)
    if not commit["ok"]:
        return {"ok": False, "output": commit["output"], "message": "Commit failed."}

    result: Dict[str, Any] = {
        "ok": True,
        "committed": True,
        "output": commit["output"],
        "message": "Committed.",
    }

    if push:
        pushed = _git("push", "origin", "HEAD", timeout=180)
        result["pushed"] = pushed["ok"]
        result["push_output"] = pushed["output"]
        result["message"] = "Committed and pushed." if pushed["ok"] else "Committed, but the push failed."

    return result
