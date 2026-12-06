"""
Sentinel — early warning, honestly labelled.

The package is built around one rule: never let a guess wear the clothes of a
measurement. Earthquakes are detected, never predicted. Cyber attacks are
observed after the fact, never forecast. Missiles are not visible to her at all,
and she says so rather than inventing a warning.

What is real, and why each is real:

    quake.py   public seismic feeds, real wave-travel maths, honest labelling
    cyber.py   CISA's exploited-in-the-wild list, breach lookup, local evidence
    watch.py   public aircraft, UN disaster alerts, reported events with sources
    alerts.py  dedupe, severity ranked by what it means for him, persistence
    pulse.py   a slow background check that costs nothing when nothing happens
"""

from . import alerts, cyber, pulse, quake, watch  # noqa: F401

__all__ = ["alerts", "cyber", "pulse", "quake", "watch"]


def capability_report() -> dict:
    """Everything she can and cannot do here, in one object."""
    return {
        "quake": quake.CAPABILITY,
        "cyber": cyber.CAPABILITY,
        "missile": watch.missile_stance(),
        "pulse": {"interval_seconds": 60, "deduplicated": True},
    }
