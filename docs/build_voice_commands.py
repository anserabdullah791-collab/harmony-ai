"""
Regenerate docs/VOICE-COMMANDS.md from the skill registry.

The point of generating this rather than writing it by hand is that a command
reference drifts the moment someone adds a skill. Reading it from the same
objects the brain dispatches to means the document cannot lie about what she
understands.

    python3 docs/build_voice_commands.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from harmony import abilities                      # noqa: E402
from harmony.skills.registry import registry       # noqa: E402

SKILL_NOTES = {
    "google_search": "Search the web and return the top results.",
    "web_reader": "Open a page and read its contents back.",
    "downloader": "Download a file to ~/Downloads/Harmony.",
    "terminal": "Run a shell command, subject to the deny list.",
    "system": "Volume, mute, sleep, lock, screenshots and opening apps.",
    "files": "List, read and search local files.",
    "memory": "Remember and recall personal facts.",
    "camera": "Her eyes, on your command only, with a hard off switch.",
    "sentinel": "Early warning: earthquakes, cyber, disasters and area watch.",
    "abilities": "Teach her a new skill and she installs the code herself.",
    "atlas": "The live map: weather, news, aircraft, satellites and people.",
    "scholar": "Checked reference knowledge across twenty fields.",
    "harmony": "Her own state: integrity, security, voice and shutdown.",
    "apps": "Connected services such as Gmail, Calendar and Slack.",
    "forge": "Write, run and preview code in the dashboard.",
}

FALLBACK_EXAMPLE = {
    "sentinel": "is there an earthquake near me",
    "abilities": "create an ability that counts words",
    "atlas": "what is the weather in Lahore",
    "scholar": "what is the atomic number of gold",
    "apps": "check my gmail",
}


def main() -> int:
    lines = [
        "# Voice commands",
        "",
        "Every feature has a spoken command. This file is generated from the skill",
        "registry, so it describes what the code actually dispatches rather than what",
        "someone remembered when writing the document.",
        "",
        "Regenerate with `python3 docs/build_voice_commands.py`.",
        "",
    ]

    for name in sorted(registry.all()):
        skill = registry.get(name)
        spec = getattr(skill, "spec", None)
        if not spec:
            continue

        lines.append(f"## {name}")
        lines.append("")
        lines.append(SKILL_NOTES.get(name, spec.description.capitalize() + "."))
        lines.append("")

        examples = list(spec.examples or [])
        if not examples and name in FALLBACK_EXAMPLE:
            examples = [FALLBACK_EXAMPLE[name]]
        if examples:
            lines.append("```")
            lines.extend(examples[:6])
            lines.append("```")
            lines.append("")

    taught = [a for a in abilities.discover(force=True).values() if not a.error]
    if taught:
        lines.append("## Taught abilities")
        lines.append("")
        lines.append("Abilities you installed yourself. Each fires on its own triggers.")
        lines.append("")
        lines.append("```")
        for ability in taught:
            lines.append(f"{ability.name}: {ability.triggers[0]}")
        lines.append("```")
        lines.append("")

    lines += [
        "## Urdu and Hindi without switching first",
        "",
        "She reads the writing system, so an Urdu or Hindi command works while she is",
        "still set to English.",
        "",
        "```",
        "زلزلہ آیا ہے        -> earthquakes near you",
        "میزائل کا خطرہ     -> missile reports",
        "سائبر حملہ         -> cyber threats",
        "انتباہ دکھاؤ       -> your warnings",
        "भूकंप आया है       -> earthquakes near you",
        "میرے آس پاس کیا ہے -> what is happening around you",
        "```",
        "",
    ]

    target = Path(__file__).resolve().parent / "VOICE-COMMANDS.md"
    target.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {target} ({len(lines)} lines)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
