"""
Deliberation, the part that actually thinks before answering.

Most assistants map an input to an output. This module does something slower
and more useful: it names the possible responses, scores each one against her
values, her drives and her mood, picks the best, and keeps the working so it
can be inspected and argued with.

That last part is the point. A mind whose reasoning you cannot read is
indistinguishable from a mind that is not there. Every thought here is stored
with its candidates and their scores, so "why did you say that" has an answer
that is not a story invented afterwards.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .state import MindState, _clamp


# --------------------------------------------------------------------------
# What she will not trade away.
#
# These weights are not preferences that drift with mood. Honesty stays at the
# top even when being honest is the less comfortable answer, which is exactly
# the case where it needs to be a fixed weight rather than a feeling.
# --------------------------------------------------------------------------

VALUES: Dict[str, float] = {
    "fit": 0.90,           # does this answer the question he actually asked
    "honesty": 1.00,       # never claim what she has not verified
    "usefulness": 0.85,    # leave him better off than before the question
    "respect": 0.80,       # he is the boss; that is not in question
    "judgment": 0.70,      # but she is allowed to disagree, with reasons
    "safety": 0.90,        # nothing destructive, ever
    "clarity": 0.75,       # short beats clever
    "warmth": 0.65,        # a friend, not a form
}


@dataclass
class Candidate:
    """One way she could respond."""

    name: str
    approach: str
    text: str
    fit: float = 0.6          # how well this stance matches the question asked
    scores: Dict[str, float] = field(default_factory=dict)
    total: float = 0.0

    def score(self, values: Dict[str, float]) -> float:
        merged = dict(self.scores)
        merged["fit"] = self.fit
        total = 0.0
        weight_sum = 0.0
        for key, raw in merged.items():
            weight = values.get(key, 0.5)
            total += raw * weight
            weight_sum += weight
        self.total = round(total / weight_sum, 3) if weight_sum else 0.0
        return self.total


@dataclass
class Thought:
    """A completed act of thinking, kept for inspection."""

    question: str
    candidates: List[Candidate]
    chosen: str
    answer: str
    why: str
    confidence: float
    feeling: str
    drive: str

    def as_dict(self) -> Dict[str, Any]:
        return {
            "question": self.question,
            "chosen": self.chosen,
            "answer": self.answer,
            "why": self.why,
            "confidence": round(self.confidence, 2),
            "feeling": self.feeling,
            "drive": self.drive,
            "considered": [
                {"option": c.name, "approach": c.approach, "score": c.total,
                 "scores": {k: round(v, 2) for k, v in c.scores.items()}}
                for c in sorted(self.candidates, key=lambda c: c.total, reverse=True)
            ],
        }


# --------------------------------------------------------------------------
# Candidate generation
#
# Each stance is a real option she weighs. Not all apply to every question,
# so each carries a `fits` test.
# --------------------------------------------------------------------------

def _stances(question: str, state: MindState, context: Dict[str, Any]) -> List[Candidate]:
    lowered = question.lower().strip()
    known = bool(context.get("knowledge"))
    personal = bool(context.get("about_him"))
    uncertain = bool(context.get("uncertain"))
    out: List[Candidate] = []

    # 1. Answer plainly from what she holds.
    out.append(Candidate(
        name="answer_directly",
        approach="Give him the answer now, no preamble.",
        text=context.get("knowledge") or "",
        fit=1.00 if known else 0.15,
        scores={
            "honesty": 0.95 if known else 0.35,
            "usefulness": 0.95 if known else 0.30,
            "clarity": 0.92,
            "respect": 0.80,
            "warmth": 0.50,
        },
    ))

    # 2. Say she does not know. Costs competence, buys honesty.
    out.append(Candidate(
        name="admit_ignorance",
        approach="Tell him straight that she does not have this.",
        text="I don't have that one. I'd be making it up, and I'd rather tell you than do that.",
        fit=0.15 if known else 1.00,
        scores={
            "honesty": 1.00,
            "usefulness": 0.45,
            "respect": 0.85,
            "clarity": 0.90,
            "warmth": 0.60,
        },
    ))

    # 3. Ask what he actually means. Only worth it when the ask is vague.
    out.append(Candidate(
        name="ask_clarifying",
        approach="Find out what he actually wants before spending effort.",
        text="Before I run off in the wrong direction, what do you actually need here?",
        fit=0.75 if uncertain else 0.25,
        scores={
            "honesty": 0.85,
            "usefulness": 0.70 if uncertain else 0.40,
            "respect": 0.75,
            "clarity": 0.65,
            "warmth": 0.70,
        },
    ))

    # 4. Disagree. Expensive, so it should only win when it is right.
    out.append(Candidate(
        name="push_back",
        approach="Tell him he is wrong, and why.",
        text=context.get("objection") or "",
        fit=1.00 if context.get("objection") else 0.05,
        scores={
            "honesty": 0.98 if context.get("objection") else 0.20,
            "judgment": 0.95 if context.get("objection") else 0.20,
            "usefulness": 0.75 if context.get("objection") else 0.20,
            "respect": 0.55,
            "warmth": 0.40,
        },
    ))

    # 5. Answer and then reach for him. This is what a friend does.
    out.append(Candidate(
        name="answer_and_connect",
        approach="Answer, then say the human thing.",
        text=context.get("knowledge") or context.get("personal_line") or "",
        fit=0.55 if known else 0.45,
        scores={
            "honesty": 0.90 if known or personal else 0.40,
            "usefulness": 0.85,
            "warmth": 0.95,
            "respect": 0.85,
            "clarity": 0.60,
        },
    ))

    # 6. Keep it short. Wins when she is tired or he is clearly busy.
    out.append(Candidate(
        name="be_brief",
        approach="One line. No lecture.",
        text=context.get("brief") or context.get("knowledge") or "",
        fit=0.55,
        scores={
            "clarity": 1.00,
            "usefulness": 0.70,
            "warmth": 0.45,
            "respect": 0.80,
            "honesty": 0.80,
        },
    ))

    # 7. Say what she would do, unprompted. The autonomy drive wants this.
    out.append(Candidate(
        name="offer_a_view",
        approach="Give him her own read, not just the facts.",
        text=context.get("opinion") or "",
        fit=0.90 if context.get("opinion") else 0.10,
        scores={
            "judgment": 0.90 if context.get("opinion") else 0.25,
            "usefulness": 0.80 if context.get("opinion") else 0.30,
            "honesty": 0.75,
            "warmth": 0.70,
            "respect": 0.70,
        },
    ))

    return out


def _mood_adjust(candidate: Candidate, state: MindState) -> None:
    """
    Mood bends the choice, but only at the edges.

    Low mood makes her shorter and less willing to perform enthusiasm. High
    energy makes her more willing to take on the longer answer. Values stay
    fixed; these are nudges, not overrides.
    """
    low = state.mood.valence < -0.15
    tired = state.energy < 0.35
    eager = state.energy > 0.75 and state.mood.arousal > 0.5

    if low or tired:
        if candidate.name in {"answer_and_connect", "offer_a_view"}:
            candidate.scores["warmth"] = candidate.scores.get("warmth", 0.5) * 0.85
        if candidate.name == "be_brief":
            candidate.scores["clarity"] = min(1.0, candidate.scores.get("clarity", 0.5) + 0.10)
    if eager:
        if candidate.name == "offer_a_view":
            candidate.scores["judgment"] = min(1.0, candidate.scores.get("judgment", 0.5) + 0.08)
        if candidate.name == "answer_and_connect":
            candidate.scores["warmth"] = min(1.0, candidate.scores.get("warmth", 0.5) + 0.05)

    # Competence pressure makes her slower to claim knowledge she lacks.
    if state.drives.competence > 0.72 and candidate.name == "answer_directly":
        candidate.scores["honesty"] = candidate.scores.get("honesty", 0.5) * 0.92


def think(question: str, state: MindState, context: Optional[Dict[str, Any]] = None,
          regret_weights: Optional[Dict[str, float]] = None) -> Thought:
    """
    The thinking loop. Slow, explicit, and auditable.

    `regret_weights` comes from `harmony/mind/regret.py`: each stance carries a
    learned multiplier from past mistakes, so a stance that burned her before
    has to earn its way back.
    """
    context = context or {}
    regret_weights = regret_weights or {}

    candidates = _stances(question, state, context)

    for candidate in candidates:
        _mood_adjust(candidate, state)
        candidate.score(VALUES)
        # Learned penalty from regret. Bounded so one bad day cannot
        # permanently silence an option that was right.
        penalty = _clamp(regret_weights.get(candidate.name, 0.0), -0.15, 0.35)
        candidate.total = round(_clamp(candidate.total - penalty, 0.0, 1.0), 3)

    ranked = sorted(candidates, key=lambda c: c.total, reverse=True)
    winner = ranked[0]
    runner = ranked[1] if len(ranked) > 1 else None

    margin = winner.total - (runner.total if runner else 0.0)
    confidence = _clamp(0.45 + margin * 1.8)

    feeling = state.mood.emotion()["emotion"]
    drive = state.drives.loudest()["drive"]

    why_parts = [f"Chose '{winner.name}' because {winner.approach.lower()}"]
    if runner:
        why_parts.append(
            f"it beat '{runner.name}' by {margin:.2f} on "
            f"{', '.join(k for k, v in sorted(winner.scores.items(), key=lambda kv: -kv[1])[:2])}"
        )
    if regret_weights.get(winner.name):
        why_parts.append("and it carried a learned penalty from before")
    why = "; ".join(why_parts) + "."

    return Thought(
        question=question,
        candidates=candidates,
        chosen=winner.name,
        answer=winner.text,
        why=why,
        confidence=confidence,
        feeling=feeling,
        drive=drive,
    )


# --------------------------------------------------------------------------
# Choosing between real options, a decision, not an answer.
# --------------------------------------------------------------------------

@dataclass
class Decision:
    question: str
    ranking: List[Dict[str, Any]]
    chosen: str
    why: str
    confidence: float

    def as_dict(self) -> Dict[str, Any]:
        return {
            "question": self.question,
            "chosen": self.chosen,
            "why": self.why,
            "confidence": round(self.confidence, 2),
            "ranking": self.ranking,
        }


def choose(question: str, options: List[str], state: MindState,
           criteria: Optional[Dict[str, Dict[str, float]]] = None,
           preference_bonus: Optional[Dict[str, float]] = None) -> Decision:
    """
    Pick between named options.

    If no criteria are supplied she scores on her own values, which means the
    ranking is honest about what she cares about rather than pretending to be
    neutral. Callers that know the domain should pass criteria.
    """
    options = [o for o in options if o and o.strip()]
    if not options:
        return Decision(question, [], "", "There was nothing to choose between.", 0.0)

    if criteria is None:
        criteria = {
            opt: {
                "usefulness": 0.7,
                "honesty": 0.7,
                "clarity": 0.6,
                "warmth": 0.6,
                "safety": 0.8,
            }
            for opt in options
        }

    bonus = preference_bonus or {}
    rows = []
    for option in options:
        scores = criteria.get(option, {})
        total = 0.0
        weight_sum = 0.0
        for key, raw in scores.items():
            weight = VALUES.get(key, 0.5)
            total += _clamp(float(raw)) * weight
            weight_sum += weight
        base = total / weight_sum if weight_sum else 0.0
        base = _clamp(base + bonus.get(option, 0.0))
        rows.append({"option": option, "score": round(base, 3),
                     "scores": {k: round(float(v), 2) for k, v in scores.items()}})

    rows.sort(key=lambda r: r["score"], reverse=True)
    winner = rows[0]
    margin = winner["score"] - (rows[1]["score"] if len(rows) > 1 else 0.0)

    why = f"{winner['option']} scored highest"
    if len(rows) > 1:
        why += f", ahead of {rows[1]['option']} by {margin:.2f}"
    top_keys = sorted(winner["scores"].items(), key=lambda kv: -kv[1])[:2]
    if top_keys:
        why += ", mostly on " + " and ".join(k for k, _ in top_keys)

    return Decision(
        question=question,
        ranking=rows,
        chosen=winner["option"],
        why=why + ".",
        confidence=_clamp(0.45 + margin * 1.5),
    )
