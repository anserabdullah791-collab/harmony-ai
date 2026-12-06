"""
Packs — the four domains he asked for, as working playbooks.

He asked for teacher, management, design and construction skill packs, with the
example "planning a school A to Z". A pack that answers with three generic
paragraphs would be worse than nothing, because it looks like help.

So a pack here is a phase model with real deliverables, real checklists and real
risks, and `plan()` turns it into a dated schedule against his actual timeline.
The output is a plan he can hand to someone, not a motivational summary.

What a pack is not: it is not an expert. It encodes how the work is sequenced and
what usually goes wrong. It cannot see his site, his class, his budget or his
client, so every plan ends with the questions only he can answer.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Dict, List, Optional


@dataclass
class Phase:
    """One stage of a real project."""

    name: str
    weight: float          # share of the total timeline
    purpose: str
    deliverables: List[str] = field(default_factory=list)
    checklist: List[str] = field(default_factory=list)
    risks: List[str] = field(default_factory=list)


@dataclass
class Pack:
    """A domain playbook."""

    name: str
    description: str
    phases: List[Phase]
    questions: List[str]
    standards: List[str] = field(default_factory=list)
    triggers: List[str] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "phases": len(self.phases),
            "phase_names": [p.name for p in self.phases],
            "questions": self.questions,
            "standards": self.standards,
        }


def plan(pack: Pack, goal: str, weeks: int = 12, start: Optional[date] = None,
         team: int = 1) -> Dict[str, Any]:
    """
    Turn a pack into a dated plan.

    Weeks are distributed by weight rather than evenly, because a feasibility
    study and a handover are not the same size, and pretending they are is how
    plans become fiction. Every phase gets at least one week so nothing is
    squeezed to zero and quietly dropped.
    """
    weeks = max(2, min(104, int(weeks or 12)))
    start = start or date.today()

    raw = [(p, max(1, round(p.weight * weeks))) for p in pack.phases]

    # Correct rounding drift so the schedule ends on the timeline he asked for.
    total = sum(w for _p, w in raw)
    if total != weeks:
        raw = [(p, max(1, w + (weeks - total if i == 0 else 0)))
               for i, (p, w) in enumerate(raw)]
        total = sum(w for _p, w in raw)
        if total != weeks:
            raw[0] = (raw[0][0], max(1, raw[0][1] + (weeks - total)))

    schedule = []
    cursor = start
    for phase, length in raw:
        end = cursor + timedelta(weeks=length) - timedelta(days=1)
        schedule.append({
            "phase": phase.name,
            "purpose": phase.purpose,
            "weeks": length,
            "start": cursor.isoformat(),
            "end": end.isoformat(),
            "deliverables": phase.deliverables,
            "checklist": phase.checklist,
            "risks": phase.risks,
        })
        cursor = end + timedelta(days=1)

    return {
        "pack": pack.name,
        "goal": goal,
        "weeks": weeks,
        "team": team,
        "start": start.isoformat(),
        "finish": (start + timedelta(weeks=weeks) - timedelta(days=1)).isoformat(),
        "phases": schedule,
        "questions": pack.questions,
        "standards": pack.standards,
    }


def render(result: Dict[str, Any], verbose: bool = True) -> str:
    """A plan as text he can read on a phone."""
    lines = [
        f"{result['goal']}",
        f"{result['weeks']} weeks, {result['start']} to {result['finish']}",
        "",
    ]

    for i, phase in enumerate(result["phases"], 1):
        lines.append(f"{i}. {phase['phase']}  ({phase['weeks']}w, "
                     f"{phase['start']} to {phase['end']})")
        lines.append(f"   {phase['purpose']}")
        if verbose:
            for d in phase["deliverables"]:
                lines.append(f"   -> {d}")
            for c in phase["checklist"][:4]:
                lines.append(f"   [ ] {c}")
            for r in phase["risks"][:2]:
                lines.append(f"   ! {r}")
        lines.append("")

    if result["questions"]:
        lines.append("Before this is real, I need from you:")
        for q in result["questions"]:
            lines.append(f"  ? {q}")

    return "\n".join(lines)


def summarise(result: Dict[str, Any]) -> str:
    """One or two sentences for speaking aloud."""
    phases = result["phases"]
    first = phases[0]["phase"] if phases else "the start"
    return (f"{result['goal']}: {result['weeks']} weeks, {len(phases)} phases, "
            f"finishing {result['finish']}. It starts with {first}.")


# --------------------------------------------------------------------------
# Registry
# --------------------------------------------------------------------------

def all_packs() -> Dict[str, Pack]:
    from . import construction, design, management, teacher

    packs = [teacher.PACK, management.PACK, design.PACK, construction.PACK]
    return {p.name: p for p in packs}


def get(name: str) -> Optional[Pack]:
    key = (name or "").strip().lower()
    packs = all_packs()
    if key in packs:
        return packs[key]
    for pack_name, pack in packs.items():
        if key and (key in pack_name or key in pack.description.lower()):
            return pack
    return None


def match(text: str) -> Optional[Pack]:
    """
    Which pack is he talking about.

    Trigger words rather than an intent model, because there are four packs and
    a wrong guess costs him a whole plan to read before he notices.
    """
    lowered = (text or "").lower()
    best: Optional[Pack] = None
    score = 0

    for pack in all_packs().values():
        hits = sum(1 for t in pack.triggers if t in lowered)
        if hits > score:
            best, score = pack, hits

    return best
