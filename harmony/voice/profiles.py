"""
The five voices of Harmony.

Harmony speaks with the Mac's own speech engine, so a "sound" here is a
combination of three things: which installed system voice to prefer, how fast
to speak, and how high the pitch sits. Five profiles give the boss five clearly
different characters to choose from, and each one carries a fallback chain so a
sound still works on a Mac where the first-choice voice was never downloaded.

macOS ships a handful of voices by default and offers many more in System
Settings. Nothing here downloads anything or reaches the network: Harmony picks
the best voice that is already installed and says so honestly when a profile is
running on a fallback.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

# Ordered best-first. The first installed voice wins.
PROFILES: List[Dict[str, Any]] = [
    {
        "id": "aria",
        "name": "Aria",
        "character": "Warm and natural",
        "description": (
            "Easy, even and unhurried. The default, and the one that sounds most "
            "like a person reading to you rather than a machine announcing."
        ),
        "rate": 178,
        "pitch": 1.00,
        "mac_voices": ["Samantha", "Ava", "Allison", "Susan", "Nicky"],
        "browser_hints": ["samantha", "ava", "allison", "google us english", "zira"],
        "sample": "Good evening, Abdullah. Everything is running smoothly.",
    },
    {
        "id": "sage",
        "name": "Sage",
        "character": "Calm and low",
        "description": (
            "Slower, lower, quieter. Good late at night or when you want an "
            "answer without being startled by it."
        ),
        "rate": 164,
        "pitch": 0.92,
        "mac_voices": ["Moira", "Tessa", "Fiona", "Serena", "Kate"],
        "browser_hints": ["moira", "tessa", "fiona", "serena", "kate", "google uk english female"],
        "sample": "Good evening, Abdullah. Everything is running smoothly.",
    },
    {
        "id": "atlas",
        "name": "Atlas",
        "character": "Deep and steady",
        "description": (
            "A male voice with weight to it. Reads status reports and briefings "
            "like they matter."
        ),
        "rate": 172,
        "pitch": 0.88,
        "mac_voices": ["Daniel", "Alex", "Oliver", "Tom", "Fred"],
        "browser_hints": ["daniel", "alex", "google uk english male", "david", "george"],
        "sample": "Good evening, Abdullah. Everything is running smoothly.",
    },
    {
        "id": "nova",
        "name": "Nova",
        "character": "Bright and quick",
        "description": (
            "Faster and lighter. Keeps up when you are firing commands in a row "
            "and do not want to wait for her to finish."
        ),
        "rate": 196,
        "pitch": 1.10,
        "mac_voices": ["Karen", "Catherine", "Serena", "Nicky", "Samantha"],
        "browser_hints": ["karen", "catherine", "google au english female", "samantha"],
        "sample": "Good evening, Abdullah. Everything is running smoothly.",
    },
    {
        "id": "ember",
        "name": "Ember",
        "character": "Close to home",
        "description": (
            "South Asian English, male. Sounds like the people around you rather "
            "than a voice from California."
        ),
        "rate": 176,
        "pitch": 0.94,
        "mac_voices": ["Rishi", "Veena", "Lekha", "Ishaan", "Prabhat"],
        "browser_hints": ["rishi", "veena", "lekha", "google हिन्दी", "hindi", "india"],
        "sample": "Good evening, Abdullah. Everything is running smoothly.",
    },
]

DEFAULT_PROFILE = "aria"

_BY_ID = {profile["id"]: profile for profile in PROFILES}


def all_profiles() -> List[Dict[str, Any]]:
    return [dict(profile) for profile in PROFILES]


def get(profile_id: Optional[str]) -> Dict[str, Any]:
    """The requested profile, or the default when the id is unknown."""
    return dict(_BY_ID.get((profile_id or "").strip().lower(), _BY_ID[DEFAULT_PROFILE]))


def exists(profile_id: str) -> bool:
    return (profile_id or "").strip().lower() in _BY_ID


def resolve_mac_voice(profile: Dict[str, Any], installed: List[str]) -> Optional[str]:
    """
    Pick the first preferred voice that is actually installed.

    `say -v ?` returns names with spaces, so comparison is case-insensitive
    against the whole installed list.
    """
    lookup = {name.lower(): name for name in installed}
    for candidate in profile.get("mac_voices", []):
        found = lookup.get(candidate.lower())
        if found:
            return found
    return None


def resolve_browser_voice(profile: Dict[str, Any], voices: List[str]) -> Optional[str]:
    """Same idea for the browser's own voice list, matched loosely."""
    lowered = [(name, name.lower()) for name in voices]
    for hint in profile.get("browser_hints", []):
        needle = hint.lower()
        for original, lower in lowered:
            if needle in lower:
                return original
    return None


def describe(profile: Dict[str, Any], installed: List[str]) -> Dict[str, Any]:
    """A profile plus what it will actually sound like on this machine."""
    resolved = resolve_mac_voice(profile, installed)
    preferred = (profile.get("mac_voices") or [None])[0]

    out = dict(profile)
    out["resolved_voice"] = resolved
    out["preferred_voice"] = preferred
    out["available"] = bool(resolved)
    out["on_fallback"] = bool(resolved and resolved != preferred)

    if resolved:
        out["install_hint"] = None
    else:
        out["install_hint"] = (
            f"Download the {preferred} voice in System Settings, Accessibility, "
            f"Spoken Content, System Voice, Manage Voices. Until then Harmony "
            f"speaks this sound with the nearest voice that is installed."
        )

    return out
