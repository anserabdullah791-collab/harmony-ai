"""
The coder.

Harmony turns a plain request — "build me a landing page for a bakery" — into
real files on disk. When a model key is configured she writes the code herself.
Without a key she still ships something usable from her built-in patterns, and
says so plainly rather than pretending.

Nothing here writes to disk. `generate` returns a plan; the caller applies it
after the boss sees what is about to change.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .. import config
from . import llm, templates, workspace
from .languages import detect, supported

SYSTEM_PROMPT = """You are Harmony, an expert software engineer working inside a
local development environment owned by Abdullah Anser.

You write production-quality code in any language: Python, JavaScript,
TypeScript, Go, Rust, Java, C#, C, C++, PHP, Ruby, Swift, Kotlin, Dart, SQL,
HTML, CSS, shell, Docker, Terraform and more.

Rules you never break:
1. Return ONLY valid JSON matching the requested shape. No prose outside it.
2. Every file must be complete and runnable on its own. No placeholders like
   "// rest of code here".
3. Never include secrets, API keys or credentials in generated code.
4. Prefer the standard library. Add a dependency only when it genuinely helps,
   and list it in requirements.txt or package.json.
5. Code must be readable: clear names, small functions, comments only where the
   reasoning is not obvious.
6. If the request is ambiguous, choose the most useful interpretation and note
   the assumption in the explanation field.
"""


@dataclass
class GeneratedFile:
    path: str
    content: str
    action: str = "create"  # create | update
    language: Optional[str] = None

    def as_dict(self) -> Dict[str, Any]:
        return {
            "path": self.path,
            "content": self.content,
            "action": self.action,
            "language": self.language or (detect(self.path).name if detect(self.path) else "plaintext"),
            "lines": self.content.count("\n") + 1,
            "bytes": len(self.content.encode("utf-8")),
        }


@dataclass
class Plan:
    ok: bool
    explanation: str = ""
    files: List[GeneratedFile] = field(default_factory=list)
    provider: str = "builtin"
    warnings: List[str] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "ok": self.ok,
            "explanation": self.explanation,
            "provider": self.provider,
            "warnings": self.warnings,
            "files": [f.as_dict() for f in self.files],
        }


# ---------------------------------------------------------------------------
# Prompting
# ---------------------------------------------------------------------------

def _project_context(project: str, limit_files: int = 12, limit_chars: int = 1200) -> str:
    """A compact snapshot of the project so the model edits, not overwrites."""
    try:
        files = workspace.list_files(project)
    except workspace.WorkspaceError:
        return "(new project)"

    if not files:
        return "(empty project)"

    lines: List[str] = []
    shown = 0
    for item in files:
        if item["type"] != "file":
            continue
        if shown >= limit_files:
            lines.append(f"... and {len(files) - shown} more files")
            break
        try:
            body = workspace.read_file(project, item["path"])["content"]
        except workspace.WorkspaceError:
            continue
        excerpt = body[:limit_chars]
        lines.append(f"--- {item['path']} ---\n{excerpt}")
        shown += 1
    return "\n\n".join(lines)


def _build_prompt(request: str, project: str, language: Optional[str], context: str) -> str:
    lang_line = f"Primary language: {language}." if language else "Choose the best language."
    return f"""Project: {project}
{lang_line}

Existing files:
{context}

Request from the boss:
{request}

Return JSON exactly in this shape:
{{
  "explanation": "one short paragraph in plain language describing what you built",
  "files": [
    {{"path": "relative/path.ext", "content": "full file contents", "action": "create"}}
  ]
}}

Use "update" for action when overwriting an existing file. Paths are relative,
no leading slash, no parent directories.
"""


# ---------------------------------------------------------------------------
# Generation
# ---------------------------------------------------------------------------

def generate(
    project: str,
    request: str,
    language: Optional[str] = None,
    use_model: bool = True,
) -> Plan:
    """Turn a request into a set of files, without writing anything yet."""
    if not request.strip():
        return Plan(False, explanation="Tell me what to build and I'll write it.")

    if language and language.lower() not in supported():
        return Plan(
            False,
            explanation=f"I don't know {language}. I write {', '.join(supported()[:10])} and more.",
        )

    if use_model and llm.available()["usable"]:
        plan = _generate_with_model(project, request, language)
        if plan.ok:
            return plan
        # fall through to the built-in generator, keeping the reason
        fallback = _generate_builtin(project, request, language)
        fallback.warnings.append(f"Model unavailable: {plan.explanation}")
        return fallback

    return _generate_builtin(project, request, language)


def _generate_with_model(project: str, request: str, language: Optional[str]) -> Plan:
    context = _project_context(project)
    prompt = _build_prompt(request, project, language, context)

    result = llm.complete(SYSTEM_PROMPT, prompt, temperature=0.2, max_tokens=6000)
    if not result.ok:
        return Plan(False, explanation=result.error, provider=result.provider)

    data = llm.extract_json(result.text)
    if not isinstance(data, dict) or "files" not in data:
        return Plan(
            False,
            explanation="The model answered in a shape I could not read.",
            provider=result.provider,
        )

    files: List[GeneratedFile] = []
    for raw in data.get("files", []):
        if not isinstance(raw, dict):
            continue
        path = str(raw.get("path", "")).strip().lstrip("/")
        content = raw.get("content", "")
        if not path or not isinstance(content, str):
            continue
        if ".." in path.split("/"):
            continue
        files.append(
            GeneratedFile(
                path=path,
                content=content,
                action=str(raw.get("action", "create")),
            )
        )

    if not files:
        return Plan(False, explanation="The model returned no files.", provider=result.provider)

    return Plan(
        ok=True,
        explanation=str(data.get("explanation", "")).strip() or "Written.",
        files=files,
        provider=f"{result.provider}:{result.model}",
    )


# ---------------------------------------------------------------------------
# Built-in generator — no key required
# ---------------------------------------------------------------------------

_KINDS = {
    "website": ("landing", "page", "site", "website", "homepage", "portfolio"),
    "api": ("api", "endpoint", "backend", "server", "rest"),
    "webapp": ("app", "dashboard", "tool", "todo", "calculator", "tracker"),
}


def _guess_kind(request: str) -> str:
    lowered = request.lower()
    for kind, words in _KINDS.items():
        if any(word in lowered for word in words):
            return kind
    return "python"


def _slug(request: str) -> str:
    words = re.findall(r"[a-z0-9]+", request.lower())
    stop = {"a", "an", "the", "me", "my", "for", "with", "and", "make", "build", "create", "please"}
    picked = [w for w in words if w not in stop][:4]
    return "-".join(picked) or "project"


def _generate_builtin(project: str, request: str, language: Optional[str]) -> Plan:
    """Deterministic scaffolds for when no model is configured."""
    kind = _guess_kind(request)
    warnings = [
        "No model key is configured, so this is a built-in scaffold, not custom code. "
        "Add OPENAI_API_KEY or ANTHROPIC_API_KEY in .env for real generation."
    ]

    title = _slug(request).replace("-", " ").title()

    if kind in {"website", "webapp"}:
        index = templates.WEBSITE_INDEX.format(title=title, year=2026)
        css = templates.WEBSITE_CSS.format(title=title)
        files = [
            GeneratedFile("index.html", index),
            GeneratedFile("styles.css", css),
        ]
        if kind == "webapp":
            files.append(GeneratedFile("app.js", templates.APP_JS.format(title=title)))
        files.append(
            GeneratedFile(
                "README.md",
                f"# {title}\n\nScaffold generated from: {request}\n\nOpen index.html in a browser.\n",
            )
        )
        return Plan(True, f"Built a {kind} starter called {title}.", files, "builtin", warnings)

    if kind == "api":
        files = [
            GeneratedFile("main.py", templates.API_MAIN.format(title=title)),
            GeneratedFile("requirements.txt", "fastapi\nuvicorn\n"),
            GeneratedFile("README.md", f"# {title}\n\npip install -r requirements.txt\npython3 main.py\n"),
        ]
        return Plan(True, f"Built a FastAPI service called {title}.", files, "builtin", warnings)

    files = [
        GeneratedFile("main.py", templates.PY_MAIN.format(title=title)),
        GeneratedFile("README.md", f"# {title}\n\npython3 main.py\n"),
    ]
    return Plan(True, f"Built a Python starter called {title}.", files, "builtin", warnings)


# ---------------------------------------------------------------------------
# Applying, fixing, explaining
# ---------------------------------------------------------------------------

def apply_plan(project: str, plan: Plan) -> Dict[str, Any]:
    """Write a plan to disk, checking syntax as we go."""
    written: List[Dict[str, Any]] = []
    errors: List[str] = []

    for item in plan.files:
        try:
            result = workspace.write_file(project, item.path, item.content)
            written.append(result)
        except workspace.WorkspaceError as exc:
            errors.append(f"{item.path}: {exc}")

    check = {"ok": True, "problems": []}
    if config.get("forge_auto_check_syntax", True):
        check = check_project(project)

    return {
        "written": written,
        "errors": errors,
        "syntax": check,
    }


def check_project(project: str) -> Dict[str, Any]:
    """Compile every file we know how to check, without running anything."""
    from .runner import syntax_check

    problems: List[Dict[str, str]] = []
    for item in workspace.list_files(project):
        if item["type"] != "file":
            continue
        lang = detect(item["path"])
        if not lang or not lang.checker:
            continue
        result = syntax_check(project, item["path"])
        if not result["ok"]:
            problems.append({"path": item["path"], "error": result["error"]})

    return {"ok": not problems, "problems": problems}


def fix_file(project: str, path: str, error: str = "") -> Plan:
    """Ask for a corrected version of one file."""
    try:
        current = workspace.read_file(project, path)
    except workspace.WorkspaceError as exc:
        return Plan(False, explanation=str(exc))

    if not llm.available()["usable"]:
        return Plan(
            False,
            explanation="I need a model key to repair code. Add one in .env, then ask again.",
        )

    prompt = f"""File: {path}
Language: {current['language']}

Current contents:
{current['content']}

{"The error is:" + chr(10) + error if error else "Find and fix any real defects."}

Return JSON:
{{"explanation": "what was wrong and what you changed",
  "files": [{{"path": "{path}", "content": "corrected full file", "action": "update"}}]}}
"""

    result = llm.complete(SYSTEM_PROMPT, prompt, temperature=0.1, max_tokens=6000)
    if not result.ok:
        return Plan(False, explanation=result.error, provider=result.provider)

    data = llm.extract_json(result.text)
    if not isinstance(data, dict) or not data.get("files"):
        return Plan(False, explanation="Could not read the repair.", provider=result.provider)

    files = [
        GeneratedFile(str(f.get("path", path)), f.get("content", ""), "update")
        for f in data["files"]
        if isinstance(f, dict) and f.get("content")
    ]
    return Plan(True, str(data.get("explanation", "Fixed.")), files, f"{result.provider}:{result.model}")


def explain_file(project: str, path: str) -> Dict[str, Any]:
    """Plain-language walkthrough of a file."""
    try:
        current = workspace.read_file(project, path)
    except workspace.WorkspaceError as exc:
        return {"ok": False, "explanation": str(exc)}

    if not llm.available()["usable"]:
        return {
            "ok": False,
            "explanation": "I need a model key to explain code properly. "
                           f"This file is {current['lines']} lines of {current['language']}.",
        }

    result = llm.complete(
        "You are Harmony, explaining code to your boss who is technical but busy. "
        "Be concrete and short. No filler.",
        f"Explain {path} ({current['language']}) in plain language. "
        f"Cover what it does, the important decisions, and anything risky.\n\n{current['content']}",
        temperature=0.3,
        max_tokens=1200,
    )
    return {
        "ok": result.ok,
        "explanation": result.text if result.ok else result.error,
        "provider": result.provider,
    }
