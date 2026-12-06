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

    from .server.app import run

    run()


if __name__ == "__main__":
    main()
