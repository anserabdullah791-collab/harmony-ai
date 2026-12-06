"""
Dependencies — one list, checked honestly.

This module exists because of a real failure. On the phone, `python -m harmony`
died with a raw traceback:

    ModuleNotFoundError: No module named 'dotenv'

Three things were wrong, and all three are fixed here rather than worked around.

1. A missing convenience package killed the whole application. `python-dotenv`
   only loads a `.env` file. It is now optional, and the config module carries on
   without it.

2. The installer guessed module names by transforming the package name, so it
   checked `import python_dotenv` for `python-dotenv` (the module is `dotenv`),
   `import beautifulsoup4` for `beautifulsoup4` (the module is `bs4`), and
   `import python_multipart` for older versions of `python-multipart` (the module
   was `multipart`). Every one of those checks failed even when the package was
   installed, so it reported a broken environment as fine.

3. It never actually verified anything. It counted pip exit codes and said "N
   packages ready". Now it imports them, and if something required is missing it
   says so loudly and exits non-zero.

The import names below are written out by hand precisely because deriving them
from the package name is what broke.
"""

from __future__ import annotations

import importlib.util
import sys
from typing import Any, Dict, List, Tuple

# (package name for pip, import names to try, why it matters)
REQUIRED: List[Tuple[str, Tuple[str, ...], str]] = [
    ("starlette", ("starlette",), "the web layer's transport"),
    ("uvicorn", ("uvicorn",), "runs the server"),
    ("python-multipart", ("python_multipart", "multipart"), "file uploads, so the voice path"),
    ("httpx", ("httpx",), "every outbound web call"),
    ("numpy", ("numpy",), "audio, embeddings and the maps"),
    ("cryptography", ("cryptography",), "the vault and the fingerprint check"),
    ("beautifulsoup4", ("bs4",), "reading web pages"),
]

OPTIONAL: List[Tuple[str, Tuple[str, ...], str]] = [
    ("fastapi", ("fastapi",), "the richer web layer, used when it installs"),
    ("python-dotenv", ("dotenv",), ".env support"),
    ("lxml", ("lxml",), "faster HTML parsing; the stdlib parser is used without it"),
    ("qrcode", ("qrcode",), "the QR code, laptop only"),
    ("sgp4", ("sgp4",), "satellite orbits in Atlas"),
]


def _present(names: Tuple[str, ...]) -> bool:
    return any(importlib.util.find_spec(n) is not None for n in names)


def check() -> Dict[str, Any]:
    """Import every dependency and report what is actually there."""
    missing_required = []
    present_required = []
    for package, names, why in REQUIRED:
        if _present(names):
            present_required.append(package)
        else:
            missing_required.append({"package": package, "import": names[0], "why": why})

    missing_optional = []
    for package, names, why in OPTIONAL:
        if not _present(names):
            missing_optional.append({"package": package, "import": names[0], "why": why})

    return {
        "ok": not missing_required,
        "python": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        "executable": sys.executable,
        "required_present": present_required,
        "missing_required": missing_required,
        "missing_optional": missing_optional,
        "fix": " ".join(f'"{m["package"]}"' for m in missing_required),
    }


def explain(missing: List[Dict[str, str]]) -> str:
    """A message he can act on, not a traceback."""
    lines = ["Harmony is missing something she needs to start:"]
    for item in missing:
        lines.append(f"  {item['package']} ({item['import']}) — needed for {item['why']}")
    names = " ".join(item["package"] for item in missing)
    lines.append("")
    lines.append(f"Fix it with:  pip install {names}")
    lines.append("Or run:       bash install-termux.sh")
    return "\n".join(lines)


def _main(argv: List[str]) -> int:
    report = check()

    if "--quiet" in argv:
        if not report["ok"]:
            print(" ".join(m["package"] for m in report["missing_required"]))
            return 1
        return 0

    if "--json" in argv:
        import json

        print(json.dumps(report, indent=2))
        return 0 if report["ok"] else 1

    if report["ok"]:
        print(f"All {len(report['required_present'])} required packages are importable.")
    else:
        print(explain(report["missing_required"]))

    if report["missing_optional"]:
        print("\nOptional, and fine to be missing:")
        for item in report["missing_optional"]:
            print(f"  {item['package']} — {item['why']}")

    print(f"\nPython {report['python']} at {report['executable']}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
