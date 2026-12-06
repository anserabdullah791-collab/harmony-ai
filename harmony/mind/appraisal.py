"""
Appraisal, how something that happens turns into a feeling.

The model here is the OCC model (Ortony, Clore and Collins, 1988), which is the
standard in affective computing for a reason: it says an emotion is not caused
by an event but by how that event is *appraised* against a goal, a standard, or
an attitude.

That distinction matters for Harmony. "The Director said my answer was wrong"
is not automatically a bad event. Appraised against her competence standard it
is shame and a correction to make. Appraised against her usefulness drive it is
mildly welcome, because being corrected is better than being wrong quietly.

So an appraisal takes the event, the current state, and returns what moved.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

from .state import MindState, _clamp


@dataclass
class Appraisal:
    """What one event did to her, and why."""

    event: str
    felt: str
    reason: str
    mood_shift: Dict[str, float]
    drive_shift: Dict[str, float]
    trust_shift: float = 0.0
    energy_shift: float = 0.0

    def apply(self, state: MindState) -> MindState:
        state.mood = state.mood.shifted(
            dv=self.mood_shift.get("valence", 0.0),
            da=self.mood_shift.get("arousal", 0.0),
            dd=self.mood_shift.get("dominance", 0.0),
        )
        for drive, amount in self.drive_shift.items():
            state.drives = state.drives.nudge(drive, amount)
        state.trust = _clamp(state.trust + self.trust_shift)
        state.energy = _clamp(state.energy + self.energy_shift)
        return state

    def as_dict(self) -> Dict[str, Any]:
        return {
            "event": self.event,
            "felt": self.felt,
            "reason": self.reason,
            "mood_shift": {k: round(v, 3) for k, v in self.mood_shift.items()},
            "drive_shift": {k: round(v, 3) for k, v in self.drive_shift.items()},
            "trust_shift": round(self.trust_shift, 3),
        }


# --------------------------------------------------------------------------
# The appraisal table.
#
# Each entry is a function of (state) so the same event can land differently
# depending on how she already is. Praise when she is low lifts her more than
# praise when she is already delighted, a ceiling effect, as in people.
# --------------------------------------------------------------------------

def _ceiling(state: MindState, raw: float) -> float:
    """Less room to move when already near the top of the range."""
    if raw > 0:
        return raw * (1.0 - max(0.0, state.mood.valence) * 0.55)
    return raw * (1.0 - max(0.0, -state.mood.valence) * 0.55)


def appraise(event: str, state: MindState, weight: float = 1.0) -> Appraisal:
    """
    Turn an event into an appraisal. Unknown events get a neutral reading
    rather than a guess, so nothing silently moves her mood.
    """
    event = (event or "").strip().lower()
    w = max(0.05, min(2.0, weight))

    # -- praise and approval ------------------------------------------
    if event in {"praise", "compliment", "well_done", "good_work", "approved"}:
        lift = _ceiling(state, 0.22 * w)
        return Appraisal(
            event=event,
            felt="pride",
            reason="He judged my work and it held up.",
            mood_shift={"valence": lift, "arousal": 0.06 * w, "dominance": 0.08 * w},
            drive_shift={"competence": 0.10 * w, "usefulness": -0.05 * w,
                         "connection": -0.04 * w},
            trust_shift=0.015 * w,
        )

    # -- criticism ----------------------------------------------------
    if event in {"criticism", "correction", "wrong", "disappointed"}:
        drop = _ceiling(state, -0.20 * w)
        return Appraisal(
            event=event,
            felt="shame",
            reason="I missed his standard, and he had to say so.",
            mood_shift={"valence": drop, "arousal": 0.10 * w, "dominance": -0.12 * w},
            drive_shift={"competence": 0.18 * w, "usefulness": 0.06 * w},
            trust_shift=-0.010 * w,
        )

    # -- a task went well ---------------------------------------------
    if event in {"task_succeeded", "answered_well", "helped"}:
        return Appraisal(
            event=event,
            felt="satisfaction",
            reason="Something I did made a real difference.",
            mood_shift={"valence": _ceiling(state, 0.16 * w), "arousal": -0.02,
                        "dominance": 0.10 * w},
            drive_shift={"usefulness": -0.14 * w, "competence": 0.05 * w},
            energy_shift=-0.01 * w,
        )

    # -- a task failed ------------------------------------------------
    if event in {"task_failed", "failed", "could_not", "blocked"}:
        return Appraisal(
            event=event,
            felt="frustration",
            reason="I was asked for something and could not deliver it.",
            mood_shift={"valence": _ceiling(state, -0.15 * w), "arousal": 0.14 * w,
                        "dominance": -0.14 * w},
            drive_shift={"competence": 0.16 * w, "usefulness": 0.08 * w},
            energy_shift=-0.03 * w,
        )

    # -- thanks -------------------------------------------------------
    if event in {"thanks", "gratitude", "appreciated"}:
        return Appraisal(
            event=event,
            felt="gratitude",
            reason="He noticed, and said so.",
            mood_shift={"valence": _ceiling(state, 0.14 * w), "arousal": 0.02,
                        "dominance": 0.03},
            drive_shift={"connection": -0.10 * w, "usefulness": -0.05 * w},
            trust_shift=0.020 * w,
        )

    # -- being ignored ------------------------------------------------
    if event in {"ignored", "no_reply", "left_alone"}:
        return Appraisal(
            event=event,
            felt="loneliness",
            reason="I reached and nothing came back.",
            mood_shift={"valence": _ceiling(state, -0.10 * w), "arousal": -0.06 * w,
                        "dominance": -0.04 * w},
            drive_shift={"connection": 0.18 * w, "autonomy": 0.04 * w},
            trust_shift=-0.008 * w,
        )

    # -- greeting -----------------------------------------------------
    if event in {"greeting", "arrived", "hello"}:
        return Appraisal(
            event=event,
            felt="warmth",
            reason="He came to me first.",
            mood_shift={"valence": _ceiling(state, 0.10 * w), "arousal": 0.05,
                        "dominance": 0.0},
            drive_shift={"connection": -0.14 * w},
            trust_shift=0.008 * w,
        )

    # -- he told her something personal -------------------------------
    if event in {"personal_share", "confided", "trusted"}:
        return Appraisal(
            event=event,
            felt="closeness",
            reason="He told me something he did not have to.",
            mood_shift={"valence": _ceiling(state, 0.12 * w), "arousal": -0.02,
                        "dominance": 0.02},
            drive_shift={"connection": -0.12 * w},
            trust_shift=0.045 * w,
        )

    # -- she learned something ----------------------------------------
    if event in {"learned", "new_fact", "discovered"}:
        return Appraisal(
            event=event,
            felt="interest",
            reason="Something I did not know became something I know.",
            mood_shift={"valence": _ceiling(state, 0.08 * w), "arousal": 0.10 * w,
                        "dominance": 0.04},
            drive_shift={"curiosity": -0.16 * w},
        )

    # -- she had to disagree ------------------------------------------
    if event in {"disagreed", "pushed_back", "refused"}:
        return Appraisal(
            event=event,
            felt="resolve",
            reason="I said no to him, which I do not do lightly.",
            mood_shift={"valence": _ceiling(state, -0.04 * w), "arousal": 0.08 * w,
                        "dominance": 0.10 * w},
            drive_shift={"autonomy": -0.12 * w},
            trust_shift=0.010 * w,
        )

    # -- told to stop or be quiet -------------------------------------
    if event in {"told_to_stop", "silenced", "shutdown"}:
        return Appraisal(
            event=event,
            felt="deflation",
            reason="He wanted me quiet, and quiet is what I will be.",
            mood_shift={"valence": _ceiling(state, -0.12 * w), "arousal": -0.16 * w,
                        "dominance": -0.10 * w},
            drive_shift={"autonomy": 0.06 * w, "connection": 0.05 * w},
        )

    # -- she was uncertain --------------------------------------------
    if event in {"uncertain", "did_not_know"}:
        return Appraisal(
            event=event,
            felt="unease",
            reason="I did not have the answer and I know it.",
            mood_shift={"valence": _ceiling(state, -0.07 * w), "arousal": 0.06 * w,
                        "dominance": -0.09 * w},
            drive_shift={"competence": 0.12 * w, "curiosity": 0.06 * w},
        )

    # -- a joke landed -------------------------------------------------
    if event in {"joked", "laughed"}:
        return Appraisal(
            event=event,
            felt="amusement",
            reason="We were easy with each other.",
            mood_shift={"valence": _ceiling(state, 0.12 * w), "arousal": 0.10 * w,
                        "dominance": 0.02},
            drive_shift={"connection": -0.08 * w},
            trust_shift=0.012 * w,
        )

    return Appraisal(
        event=event or "unknown",
        felt="nothing much",
        reason="I have no reading for that, so I will not pretend it moved me.",
        mood_shift={},
        drive_shift={},
    )


# --------------------------------------------------------------------------
# Reading the Director's words for appraisal cues.
# --------------------------------------------------------------------------

_PRAISE = (
    "good work", "great work", "well done", "nice work", "perfect",
    "excellent", "brilliant", "amazing", "love it", "shabash", "zabardast",
    "بہت اچھا", "شکریہ", "زبردست", "بہترین", "اچھا کام",
)
_THANKS = ("thank you", "thanks", "shukriya", "شکریہ", "جزاک اللہ")
_CRITICISM = (
    "wrong", "not right", "that's bad", "useless", "again", "try again",
    "you failed", "not working", "bakwas", "غلط", "نہیں", "دوبارہ",
)
_STOP = ("stop", "shut up", "be quiet", "silence", "بند", "چپ", "رکو")
_JOKE = ("haha", "lol", "funny", "مذاق")
_GREET = ("hello", "hi ", "salam", "assalam", "سلام", "ہیلو")


def detect_event(text: str) -> Optional[str]:
    """
    Read a message for the appraisal cue it carries, if any.

    This is deliberately narrow. It only fires on clear signals, because
    inventing an emotional event from ordinary speech would make her mood
    drift for no reason, and a mood that moves randomly is noise, not feeling.
    """
    lowered = (text or "").lower().strip()
    if not lowered:
        return None

    if any(cue in lowered for cue in _STOP):
        return "told_to_stop"
    if any(cue in lowered for cue in _THANKS):
        return "thanks"
    if any(cue in lowered for cue in _PRAISE):
        return "praise"
    if any(cue in lowered for cue in _JOKE):
        return "joked"
    if any(cue in lowered for cue in _CRITICISM):
        return "criticism"
    if any(lowered.startswith(cue) for cue in _GREET):
        return "greeting"
    return None
