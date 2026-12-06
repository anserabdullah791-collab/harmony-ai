"""
Dependencies — checked by importing them, not by looking them up.

This module has now been wrong twice, in two different ways, and both times it
told him everything was fine while she would not start.

First it derived import names from package names, so it checked `import
python_dotenv` for python-dotenv and `import beautifulsoup4` for beautifulsoup4.
Every check failed on a working environment.

Then it used `importlib.util.find_spec`, which only asks whether the module is
somewhere on disk. On his phone, numpy was on disk and could not load:

    ImportError: dlopen failed: cannot locate symbol
    "_ZNSt6__ndk113__hash_memoryEPKvm" referenced by multiarray_umath...so

find_spec said yes, the check passed, and the traceback landed on him. A file
existing is not the same as a module working, and only importing can tell the
difference.

So: every dependency is imported for real. A failure is classified, because the
two kinds need different fixes. "missing" means pip can install it. "broken"
means it is installed and unusable, which on Termux is almost always a shared
library mismatch that `pkg upgrade` repairs and pip cannot.
"""

from __future__ import annotations

import importlib
import sys
from typing import Any, Dict, List, Optional, Tuple

# (package name, import names to try, why it matters, how to fix a broken one)
REQUIRED: List[Tuple[str, Tuple[str, ...], str, str]] = [
    ("starlette", ("starlette",), "the web layer's transport", "pip"),
    ("uvicorn", ("uvicorn",), "runs the server", "pip"),
    ("python-multipart", ("python_multipart", "multipart"), "file uploads, so the voice path", "pip"),
    ("httpx", ("httpx",), "every outbound web call", "pip"),
    ("numpy", ("numpy",), "audio, embeddings and the maps", "pkg"),
    ("cryptography", ("cryptography",), "the vault and the fingerprint check", "pkg"),
    ("beautifulsoup4", ("bs4",), "reading web pages", "pip"),
]

OPTIONAL: List[Tuple[str, Tuple[str, ...], str, str]] = [
    ("fastapi", ("fastapi",), "the richer web layer, used when it installs", "pip"),
    ("pydantic", ("pydantic",), "request models for FastAPI; the built-in stand-in replaces it on the phone", "pip"),
    ("python-dotenv", ("dotenv",), ".env support", "pip"),
    ("lxml", ("lxml",), "faster HTML parsing; the stdlib parser is used without it", "pip"),
    ("qrcode", ("qrcode",), "the QR code, laptop only", "pip"),
    ("sgp4", ("sgp4",), "satellite orbits in Atlas", "pip"),
]

# Termux package names, for the ones Termux builds itself.
TERMUX_PACKAGE = {
    "numpy": "python-numpy",
    "cryptography": "python-cryptography",
}


def _import_one(names: Tuple[str, ...]) -> Tuple[bool, Optional[BaseException]]:
    """Actually import it. Returns (worked, last error)."""
    last: Optional[BaseException] = None
    for name in names:
        try:
            importlib.import_module(name)
            return True, None
        except BaseException as exc:  # noqa: BLE001 - a broken .so can raise anything
            last = exc
    return False, last


def _classify(exc: Optional[BaseException]) -> str:
    """Missing, or present and unusable."""
    if exc is None:
        return "missing"
    text = f"{type(exc).__name__} {exc}".lower()
    if any(s in text for s in ("dlopen", "cannot locate symbol", "undefined symbol", "cannot open shared object")):
        return "broken"
    if isinstance(exc, ModuleNotFoundError):
        return "missing"
    return "broken"


def _detail(exc: Optional[BaseException]) -> str:
    if exc is None:
        return ""
    text = str(exc).replace("\n", " ").strip()
    return text[:180]


def check() -> Dict[str, Any]:
    missing_required: List[Dict[str, str]] = []
    broken_required: List[Dict[str, str]] = []
    present_required: List[str] = []

    for package, names, why, fix in REQUIRED:
        ok, exc = _import_one(names)
        if ok:
            present_required.append(package)
            continue
        kind = _classify(exc)
        record = {
            "package": package,
            "import": names[0],
            "why": why,
            "kind": kind,
            "detail": _detail(exc),
            "fix": fix,
            "termux_package": TERMUX_PACKAGE.get(package, ""),
        }
        (broken_required if kind == "broken" else missing_required).append(record)

    missing_optional: List[Dict[str, str]] = []
    for package, names, why, fix in OPTIONAL:
        ok, exc = _import_one(names)
        if not ok:
            missing_optional.append({"package": package, "why": why, "kind": _classify(exc)})

    return {
        "ok": not missing_required and not broken_required,
        "python": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        "executable": sys.executable,
        "required_present": present_required,
        "missing_required": missing_required,
        "broken_required": broken_required,
        "missing_optional": missing_optional,
    }


def explain(report: Dict[str, Any]) -> str:
    """A message he can act on, in the order that actually fixes it."""
    missing = report.get("missing_required", [])
    broken = report.get("broken_required", [])
    lines: List[str] = []

    if broken:
        lines.append("Installed, but will not load:")
        for item in broken:
            lines.append(f"  {item['package']} — {item['why']}")
            if item.get("detail"):
                lines.append(f"    {item['detail']}")
        termux = [i["termux_package"] for i in broken if i.get("termux_package")]
        if termux:
            lines.append("")
            lines.append("These are built by Termux, not by pip, and they are failing because the")
            lines.append("shared C++ library on the phone no longer matches the one they were")
            lines.append("built against. pip cannot repair that. Upgrade Termux's libraries:")
            lines.append("")
            lines.append("  pkg upgrade -y")
            lines.append(f"  pkg install -y --reinstall {' '.join(termux)}")
            lines.append("")
            lines.append("Then check again with:  python -m harmony.deps")

    if missing:
        if lines:
            lines.append("")
        lines.append("Not installed at all:")
        for item in missing:
            lines.append(f"  {item['package']} ({item['import']}) — needed for {item['why']}")
        names = " ".join(i["package"] for i in missing)
        lines.append("")
        lines.append(f"Fix it with:  pip install {names}")

    if not broken and not missing:
        lines.append(f"All {len(report['required_present'])} required packages import.")
        lines.append("")
        lines.append("Web layer: FastAPI" if _has("fastapi") else "Web layer: built-in stand-in (Starlette)")

    return "\n".join(lines)


def _has(package: str) -> bool:
    for name, names, _why, _fix in REQUIRED + OPTIONAL:
        if name == package:
            ok, _exc = _import_one(names)
            return ok
    return False


def _main(argv: List[str]) -> int:
    report = check()

    if "--quiet" in argv:
        names = [i["package"] for i in report["missing_required"] + report["broken_required"]]
        if names:
            print(" ".join(names))
            return 1
        return 0

    if "--json" in argv:
        import json

        print(json.dumps(report, indent=2))
        return 0 if report["ok"] else 1

    print(explain(report))

    if report["missing_optional"]:
        print("\nOptional, and fine to be missing:")
        for item in report["missing_optional"]:
            print(f"  {item['package']} — {item['why']}")

    print(f"\nPython {report['python']} at {report['executable']}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
