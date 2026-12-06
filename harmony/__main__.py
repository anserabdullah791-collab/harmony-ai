"""
Start Harmony.

    python -m harmony            laptop mode: reachable over Wi-Fi, voiceprint gate
    python -m harmony --phone    phone mode: loopback only, fingerprint gate
    python -m harmony --setup-phone   write the phone-mode settings and exit

Phone mode exists because he asked for her to run on the phone with no MacBook
anywhere. The flag is what makes the difference, and it is a flag rather than an
auto-detect so that the laptop arrangement cannot change underneath him.
"""

from __future__ import annotations

import sys


def main() -> None:
    args = [a for a in sys.argv[1:]]

    if "--help" in args or "-h" in args:
        print(__doc__.strip())
        return

    if "--setup-phone" in args:
        from . import phone

        result = phone.enable()
        print(result["message"])
        report = result["report"]
        print(f"  binding : {report['host']}")
        print(f"  https   : {report['https']}")
        print(f"  engine  : {report['voiceprint_engine']}")
        return

    if "--phone" in args:
        from . import config, phone

        phone.enable()
        config.save_config({"phone_mode": True, "host": "127.0.0.1", "https": False})

    try:
        from .server.app import run
    except ImportError as exc:
        # Covers both cases that have actually happened: a package that is not
        # there (ModuleNotFoundError) and a package that is there but cannot load
        # (ImportError from dlopen). A raw traceback tells him nothing he can act
        # on, so the real dependency check runs and names the fix.
        from . import deps

        report = deps.check()
        if report["ok"]:
            # Something else broke. Do not pretend it was a dependency.
            raise
        print(deps.explain(report), file=sys.stderr)
        print("", file=sys.stderr)
        print(f"(the failing import was {exc.__class__.__name__}: {exc})", file=sys.stderr)
        raise SystemExit(1) from None

    run()


if __name__ == "__main__":
    main()
