"""
Abilities — letting him teach her something new, and letting her install it.

The request was: "if I create a new ability, its code should add itself into
her own code, but on my command."

That is a plugin system with a very short leash, and the leash is the whole
design. An assistant that can write code into itself on request is one bad
prompt away from being something else entirely, so the rules here are structural
rather than advisory:

  * An ability is a single file in `harmony/abilities/`, never touching the core.
  * It declares what it needs up front: its triggers, its risk, and whether it
    may touch the network or the shell.
  * Nothing is written until he says yes. `author()` produces a draft;
    `install()` writes it, and only runs after his confirmation.
  * Every draft is scanned by Fortress and imported in a throwaway subprocess
    before it is trusted. A file that fails to import never gets installed.
  * Deleting an ability is one command, and a bad one cannot break the rest
    because each is loaded in isolation and a failure is skipped, not fatal.

The honest limit: without an LLM key, `author()` cannot write arbitrary logic
from a sentence. It writes a working scaffold and says so, rather than shipping
a plausible-looking stub that silently does nothing.
"""

from __future__ import annotations

import importlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

ABILITIES_DIR = Path(__file__).resolve().parent
DRAFTS_DIR = Path("harmony/data/ability_drafts")

ALLOWED_RISK = {"low", "medium", "high"}

# What an ability may declare. Anything else is refused at load time.
CONTRACT_KEYS = {"name", "description", "triggers", "risk", "examples",
                 "network", "shell", "version"}


class AbilityError(Exception):
    """A draft or file that is not safe to run."""


@dataclass
class Ability:
    """One installed ability, as the rest of Harmony sees it."""

    name: str
    description: str
    triggers: List[str]
    risk: str = "low"
    network: bool = False
    shell: bool = False
    version: str = "1.0"
    path: str = ""
    module: Any = None
    error: str = ""

    def matches(self, text: str) -> bool:
        lowered = (text or "").lower()
        for pattern in self.triggers:
            try:
                if re.search(pattern, lowered):
                    return True
            except re.error:
                continue
        return False

    def as_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "triggers": self.triggers,
            "risk": self.risk,
            "network": self.network,
            "shell": self.shell,
            "version": self.version,
            "path": self.path,
            "ok": not self.error,
            "error": self.error,
        }


_cache: Dict[str, Ability] = {}
_loaded_at: float = 0.0


# --------------------------------------------------------------------------
# Loading
# --------------------------------------------------------------------------

def _module_name(path: Path) -> str:
    return f"harmony.abilities.{path.stem}"


def _read_spec(module: Any, path: Path) -> Ability:
    spec = getattr(module, "SPEC", None)
    if not isinstance(spec, dict):
        raise AbilityError("No SPEC dict.")

    unknown = set(spec) - CONTRACT_KEYS
    if unknown:
        raise AbilityError(f"Unknown SPEC keys: {', '.join(sorted(unknown))}")

    name = str(spec.get("name") or path.stem)
    if not re.match(r"^[a-z][a-z0-9_]{1,40}$", name):
        raise AbilityError("Name must be lowercase letters, digits and underscores.")

    triggers = spec.get("triggers") or []
    if not isinstance(triggers, list) or not triggers:
        raise AbilityError("Needs at least one trigger pattern.")

    for pattern in triggers:
        try:
            re.compile(pattern)
        except re.error as exc:
            raise AbilityError(f"Bad trigger {pattern!r}: {exc}") from exc

    risk = str(spec.get("risk") or "low").lower()
    if risk not in ALLOWED_RISK:
        raise AbilityError(f"Risk must be one of {', '.join(sorted(ALLOWED_RISK))}.")

    if not callable(getattr(module, "run", None)):
        raise AbilityError("No run() function.")

    return Ability(
        name=name,
        description=str(spec.get("description") or ""),
        triggers=[str(t) for t in triggers],
        risk=risk,
        network=bool(spec.get("network", False)),
        shell=bool(spec.get("shell", False)),
        version=str(spec.get("version") or "1.0"),
        path=str(path),
        module=module,
    )


def _load_file(path: Path) -> Ability:
    """
    Import one ability file.

    Loaded under its own module name so a broken file cannot poison the rest.
    Anything that raises becomes an Ability carrying its error, which the
    dashboard shows instead of hiding.
    """
    try:
        spec = importlib.util.spec_from_file_location(_module_name(path), path)
        if spec is None or spec.loader is None:
            raise AbilityError("Could not be loaded.")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return _read_spec(module, path)
    except Exception as exc:  # noqa: BLE001
        return Ability(
            name=path.stem, description="", triggers=[], path=str(path),
            error=f"{type(exc).__name__}: {exc}",
        )


def discover(force: bool = False) -> Dict[str, Ability]:
    """Every ability file, loaded and validated. Cached for a few seconds."""
    global _loaded_at

    if not force and _cache and (time.time() - _loaded_at) < 5:
        return dict(_cache)

    found: Dict[str, Ability] = {}
    for path in sorted(ABILITIES_DIR.glob("*.py")):
        if path.name.startswith("_") or path.stem in {"author", "installer"}:
            continue
        ability = _load_file(path)
        found[ability.name] = ability

    _cache.clear()
    _cache.update(found)
    _loaded_at = time.time()
    return dict(found)


def get(name: str) -> Optional[Ability]:
    return discover().get((name or "").strip().lower())


def enabled_abilities() -> Dict[str, Ability]:
    from .. import config

    off = set(config.get("abilities_disabled") or [])
    return {n: a for n, a in discover().items() if n not in off and not a.error}


def match(text: str) -> Optional[Ability]:
    """The first enabled ability whose trigger fires on this sentence."""
    for ability in enabled_abilities().values():
        if ability.matches(text):
            return ability
    return None


def execute(name: str, text: str = "", **kwargs: Any) -> Dict[str, Any]:
    """
    Run one ability.

    Its return value is normalised rather than trusted, because an ability is
    user-written code and its shape is not guaranteed.
    """
    ability = get(name)
    if not ability:
        return {"ok": False, "message": f"There is no ability called {name}."}
    if ability.error:
        return {"ok": False, "message": f"{name} is broken: {ability.error}"}

    try:
        result = ability.module.run(text=text, **kwargs)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "message": f"{name} failed: {type(exc).__name__}: {exc}"}

    if isinstance(result, str):
        return {"ok": True, "message": result, "spoken": result}
    if isinstance(result, dict):
        message = str(result.get("message") or result.get("spoken") or "Done.")
        return {
            "ok": bool(result.get("ok", True)),
            "message": message,
            "spoken": str(result.get("spoken") or message),
            "data": result.get("data") or {},
        }
    return {"ok": True, "message": "Done.", "spoken": "Done."}


# --------------------------------------------------------------------------
# Validation, before anything is trusted
# --------------------------------------------------------------------------

FORBIDDEN_PATTERNS = (
    (r"\bos\.system\s*\(", "os.system"),
    (r"\bsubprocess\.(Popen|call|run|check_output)\s*\(", "subprocess"),
    (r"\b__import__\s*\(", "__import__"),
    (r"\beval\s*\(", "eval"),
    (r"\bexec\s*\(", "exec"),
    (r"\bshutil\.rmtree\s*\(", "shutil.rmtree"),
    (r"rm\s+-rf\s+/", "rm -rf /"),
    (r"\bsocket\.socket\s*\(", "raw socket"),
    (r"\bctypes\b", "ctypes"),
    (r"\bopen\s*\(\s*['\"]/etc/", "writing to /etc"),
)


def scan_code(code: str) -> List[str]:
    """
    Things an ability must not do.

    Deliberately blunt. An ability that genuinely needs the shell or raw sockets
    should be a skill, written by me and reviewed, not something generated from
    a sentence at midnight.
    """
    problems = []
    for pattern, label in FORBIDDEN_PATTERNS:
        if re.search(pattern, code):
            problems.append(f"Uses {label}, which abilities are not allowed to use.")
    return problems


def _smoke_import(path: Path) -> Dict[str, Any]:
    """
    Import the file in a throwaway interpreter.

    This catches syntax errors, missing imports and top-level crashes without
    risking the running server. Cheap, and it is the difference between
    "installed" and "installed and known to load".
    """
    probe = (
        "import importlib.util, json, sys\n"
        f"spec = importlib.util.spec_from_file_location('probe', {str(path)!r})\n"
        "module = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(module)\n"
        "spec_dict = getattr(module, 'SPEC', {})\n"
        "print(json.dumps({'ok': True, 'spec': spec_dict}))\n"
    )
    try:
        result = subprocess.run(
            [sys.executable, "-c", probe],
            capture_output=True, text=True, timeout=20,
            cwd=str(Path.cwd()),
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "Took too long to load."}

    if result.returncode != 0:
        error = (result.stderr or "").strip().splitlines()
        return {"ok": False, "error": error[-1] if error else "Failed to import."}

    try:
        payload = json.loads(result.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"ok": False, "error": "Load produced no spec."}

    return payload


# --------------------------------------------------------------------------
# Writing a new ability
# --------------------------------------------------------------------------

TEMPLATE = '''"""
{description}

Written by Harmony on {date}, at his command.
"""

from __future__ import annotations

from typing import Any, Dict

SPEC = {{
    "name": "{name}",
    "description": "{description}",
    "triggers": [{triggers}],
    "risk": "{risk}",
    "network": {network},
    "shell": False,
    "version": "1.0",
    "examples": [{examples}],
}}


def run(text: str = "", **kwargs: Any) -> Dict[str, Any]:
    """
    {description}

    TODO: this is the scaffold. Replace the body with the real logic.
    `text` is the whole sentence he said, so the useful part is usually
    whatever follows the trigger words.
    """
    return {{
        "ok": True,
        "message": "{name} is installed but its logic is still a scaffold.",
        "spoken": "I have {name}, but I still need its actual logic written.",
        "data": {{"text": text}},
    }}
'''


def _slug(description: str) -> str:
    words = re.findall(r"[a-z0-9]+", (description or "").lower())
    stop = {"a", "an", "the", "that", "to", "for", "me", "my", "when", "i",
            "ability", "create", "make", "add", "new", "and", "of", "in", "on",
            "gives", "give", "tells", "tell", "shows", "show", "does", "do",
            "helps", "help", "lets", "let", "makes", "says", "say", "returns"}
    kept = [w for w in words if w not in stop][:4]
    return "_".join(kept) or "new_ability"


def _triggers_from(description: str) -> List[str]:
    """
    Turn a sentence into plausible trigger patterns.

    Kept conservative: two narrow patterns rather than one greedy one, because a
    trigger that fires on everything makes her feel broken. Written with single
    escapes, because a pattern that is escaped twice matches a literal backslash
    and never fires at all, which is a bug that hides well.
    """
    words = [w for w in re.findall(r"[a-z0-9]+", (description or "").lower())
             if w not in {"a", "an", "the", "that", "to", "for", "me", "my",
                          "ability", "create", "make", "add", "new",
                          "gives", "give", "tells", "tell", "shows", "show",
                          "does", "do", "helps", "help", "lets", "let"}][:3]
    if not words:
        return [r"\bnew ability\b"]

    joined = r"\s+".join(words)
    return [rf"\b{joined}\b", rf"\b{'|'.join(words)}\b"]


def humanise(pattern: str) -> str:
    """
    Turn a trigger regex into something a person can hear.

    A trigger written as a pattern is unreadable out loud, and reading regex
    to him is how an assistant ends up sounding like a compiler.
    """
    text = pattern
    text = text.replace('\\b', ' ')
    text = text.replace('\\s+', ' ')
    text = text.replace('\\s*', ' ')
    text = text.replace('\\', '')
    text = text.replace('(?:', '')
    text = text.replace('(', '')
    text = text.replace(')', '')
    text = text.replace('|', ' or ')
    text = text.replace('+', ' ')
    text = text.replace('*', '')
    text = text.replace('?', '')
    text = text.replace('[', '')
    text = text.replace(']', '')
    text = text.replace('^', '')
    text = text.replace('$', '')
    text = " ".join(text.split())
    return text.strip(" .")

def draft(description: str, name: str = "", risk: str = "low") -> Dict[str, Any]:
    """
    Write the file text, but do not install it.

    If a model key is present, ask the model for the real logic and fall back to
    the scaffold if it returns something unusable. Without a key, say plainly
    that this is a scaffold rather than shipping a stub that pretends.
    """
    description = (description or "").strip()
    if not description:
        raise AbilityError("Tell me what the ability should do.")

    slug = (name or _slug(description)).strip().lower()
    slug = re.sub(r"[^a-z0-9_]", "_", slug)[:40] or "new_ability"

    if slug in discover(force=True):
        raise AbilityError(f"An ability called {slug} already exists.")

    triggers = _triggers_from(description)
    trigger_text = ", ".join(f"r'{t}'" for t in triggers)
    examples = ", ".join(f"'{(description[:60])}'")

    code = TEMPLATE.format(
        name=slug,
        description=description.replace('"', "'")[:120],
        triggers=trigger_text,
        examples=examples,
        risk=risk if risk in ALLOWED_RISK else "low",
        network="True" if re.search(r"\b(web|internet|fetch|api|url|http)\b",
                                    description.lower()) else "False",
        date=time.strftime("%Y-%m-%d"),
    )

    generated_by = "scaffold"
    model_code = _ask_model(description, slug, triggers)
    if model_code:
        code = model_code
        generated_by = "model"

    problems = scan_code(code)
    if problems:
        raise AbilityError("That code is not safe to install: " + " ".join(problems))

    DRAFTS_DIR.mkdir(parents=True, exist_ok=True)
    draft_path = DRAFTS_DIR / f"{slug}.py"
    draft_path.write_text(code, encoding="utf-8")

    return {
        "ok": True,
        "name": slug,
        "description": description,
        "code": code,
        "path": str(draft_path),
        "triggers": triggers,
        "triggers_spoken": [humanise(t) for t in triggers],
        "generated_by": generated_by,
        "note": (
            "Real logic written by the model."
            if generated_by == "model"
            else ("This is a working scaffold, not finished logic. Add an "
                  "OPENAI_API_KEY or ANTHROPIC_API_KEY and I can write the body "
                  "myself, or edit it in the dashboard.")
        ),
    }


def _ask_model(description: str, slug: str, triggers: List[str]) -> Optional[str]:
    """Ask the configured model to write the ability. Returns None on any doubt."""
    try:
        from ..forge import llm
    except Exception:  # noqa: BLE001
        return None

    if not getattr(llm, "available", lambda: False)():
        return None

    prompt = (
        "Write one Python file that defines SPEC and run() for a personal "
        "assistant ability.\n"
        f"Ability name: {slug}\n"
        f"It must do: {description}\n"
        f"Trigger regexes: {triggers}\n"
        "Rules: only the standard library; no os.system, no subprocess, no eval, "
        "no exec, no sockets, no ctypes; return a dict with ok, message, spoken. "
        "Output the file only, no prose, no code fences."
    )

    try:
        text = llm.complete(prompt, max_tokens=1200)
    except Exception:  # noqa: BLE001
        return None

    if not text:
        return None

    text = text.strip()
    text = re.sub(r"^```(?:python)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)

    if "SPEC" not in text or "def run" not in text:
        return None
    if scan_code(text):
        return None
    return text + "\n"


def install(draft_result: Dict[str, Any]) -> Dict[str, Any]:
    """
    Put the draft into her own source, then prove it loads.

    Order matters: write, smoke-import, and only then let it be discovered. If
    the import fails the file is removed again, so a failed install leaves no
    trace and no half-working ability.
    """
    slug = str(draft_result.get("name") or "").strip()
    code = draft_result.get("code") or ""

    if not slug or not code:
        raise AbilityError("Nothing to install.")

    target = ABILITIES_DIR / f"{slug}.py"
    if target.exists():
        raise AbilityError(f"{slug} already exists.")

    problems = scan_code(code)
    if problems:
        raise AbilityError("Not safe to install: " + " ".join(problems))

    target.write_text(code, encoding="utf-8")
    try:
        os.chmod(target, 0o644)
    except OSError:
        pass

    probe = _smoke_import(target)
    if not probe.get("ok"):
        try:
            target.unlink()
        except OSError:
            pass
        raise AbilityError(f"It did not load, so I removed it: {probe.get('error')}")

    discover(force=True)

    from ..security.audit import audit

    audit.record("ability_install", detail=f"installed {slug}", ok=True)

    return {
        "ok": True,
        "name": slug,
        "path": str(target),
        "spec": probe.get("spec") or {},
        "message": f"Installed {slug}. It is live now.",
    }


def remove(name: str) -> Dict[str, Any]:
    """Delete an ability by name. Narrow: name only, resolved inside the folder."""
    ability = get(name)
    if not ability:
        return {"ok": False, "message": f"There is no ability called {name}."}

    path = Path(ability.path)
    if path.parent.resolve() != ABILITIES_DIR.resolve():
        return {"ok": False, "message": "That file is not an ability."}

    try:
        path.unlink()
    except OSError as exc:
        return {"ok": False, "message": f"Could not delete it: {exc}"}

    discover(force=True)

    from ..security.audit import audit

    audit.record("ability_remove", detail=f"removed {name}", ok=True)

    return {"ok": True, "message": f"Deleted {ability.name}."}


def set_enabled(name: str, enabled: bool) -> Dict[str, Any]:
    """Turn one ability off without deleting it."""
    from .. import config

    ability = get(name)
    if not ability:
        return {"ok": False, "message": f"There is no ability called {name}."}

    off = set(config.get("abilities_disabled") or [])
    if enabled:
        off.discard(ability.name)
    else:
        off.add(ability.name)

    config.save_config({"abilities_disabled": sorted(off)})
    return {"ok": True, "message": f"{ability.name} is now "
                                   f"{'on' if enabled else 'off'}."}


def source(name: str) -> Dict[str, Any]:
    """The code of one ability, for reading or editing."""
    ability = get(name)
    if not ability:
        return {"ok": False, "message": f"There is no ability called {name}."}
    try:
        return {"ok": True, "name": ability.name,
                "code": Path(ability.path).read_text(encoding="utf-8")}
    except OSError as exc:
        return {"ok": False, "message": str(exc)}


def save_source(name: str, code: str) -> Dict[str, Any]:
    """
    Edit an ability in place, with the same checks as an install.

    A save that breaks the file is rolled back, because the alternative is an
    ability that silently stops existing after an edit.
    """
    ability = get(name)
    if not ability:
        return {"ok": False, "message": f"There is no ability called {name}."}

    problems = scan_code(code)
    if problems:
        return {"ok": False, "message": " ".join(problems)}

    path = Path(ability.path)
    backup = path.read_text(encoding="utf-8")

    path.write_text(code, encoding="utf-8")
    probe = _smoke_import(path)
    if not probe.get("ok"):
        path.write_text(backup, encoding="utf-8")
        return {"ok": False, "message": f"Did not load, so I kept the old version: "
                                        f"{probe.get('error')}"}

    discover(force=True)
    return {"ok": True, "message": f"Saved {ability.name}."}
