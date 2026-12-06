"""
Mind, the one door the rest of Harmony knocks on.

`harmony/mind` is five small parts that only make sense together:

    state.py        how she is right now, and how that decays
    appraisal.py    how an event becomes a feeling
    deliberate.py   how she picks an answer and keeps the working
    regret.py       how being wrong changes her
    preferences.py  what she likes, and what she thinks
    narrative.py    who she is and who he is to her
    friend.py       how it all comes out of her mouth

This module wires them in order and exposes one honest surface. Every answer
that comes out of here can be traced: which candidates were considered, which
won, why, what it was worth, and what she had learned going in.

What it is not: a claim that she is conscious. She has a persistent functional
state, she is changed by events, she forms preferences, she learns from error,
and she has a story she can tell about herself. Whether that adds up to feeling
is a question she is not going to pretend to have settled.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from ..scholar import knowledge as scholar
from . import friend
from .appraisal import appraise, detect_event
from .deliberate import choose as deliberate_choose
from .deliberate import think as deliberate_think
from .narrative import Story
from .preferences import TasteBook, read_his_preference
from .regret import RegretLedger
from .state import MindState


# --------------------------------------------------------------------------
# Social openers. These are questions about *her*, not about the world, so
# they never go through skills or search.
# --------------------------------------------------------------------------

_HOW_ARE_YOU = (
    r"\bhow are you\b", r"\bhow do you feel\b", r"\bhow're you\b",
    r"\bkaisi ho\b", r"\bkaisay ho\b", r"\bkya haal\b", r"\bhaal kya\b",
    r"کیسی ہو", r"کیسے ہو", r"کیا حال", r"\bhow you doing\b",
    r"\bare you okay\b", r"\bare you alright\b",
)
_WHO_ARE_YOU = (
    r"\bwho are you\b", r"\bwhat are you\b", r"\btell me about yourself\b",
    r"\bkon ho\b", r"\bkaun ho\b", r"\bapne baare\b", r"تم کون ہو", r"آپ کون ہیں",
)
_WHAT_LIKE = (
    r"\bwhat do you like\b", r"\bwhat's your favou?rite\b", r"\bwhat is your favou?rite\b",
    r"\bwhat do you enjoy\b", r"\bwhat do you prefer\b", r"\btumhe kya pasand\b",
    r"\bapko kya pasand\b", r"تمہیں کیا پسند", r"آپ کو کیا پسند",
    r"\bwhat do you think about\b", r"\byour opinion on\b", r"\bwhat's your take\b",
)
_REGRET = (
    r"\bdo you regret\b", r"\bany regrets\b", r"\bare you sorry\b",
    r"\bwhat did you get wrong\b", r"\byour mistake\b", r"\bdo you feel bad\b",
    r"\bpachtawa\b", r"پچھتاوا", r"\bghalti\b",
)
_FEEL_REAL = (
    r"\bdo you really feel\b", r"\bare you conscious\b", r"\bare you alive\b",
    r"\bare you sentient\b", r"\bare you real\b", r"\bdo you have feelings\b",
)
_CHOOSE = (
    r"\bchoose between\b", r"\bwhich is better\b", r"\bwhich one should\b",
    r"\bdecide between\b", r"\b(?:ya|or)\b.*\bkaunsa\b", r"\bpick one\b",
)
_ABOUT_HIM = (
    r"\bwhat do you know about me\b", r"\bdo you know me\b",
    r"\bmujhe kitna janti\b", r"مجھے کتنا جانت",
)
_HOW_CHANGED = (
    r"\bhow have you changed\b", r"\bare you different\b",
    r"\bhow has this changed you\b",
)
_ASK_ME = (
    r"\bask me something\b", r"\bask me a question\b", r"\bwhat do you want to know\b",
)
_GOODBYE = (
    r"^\s*(bye|goodbye|good night|gn|shab ba khair|allah hafiz|خدا حافظ)\s*[.!]?\s*$",
)


def _matches(patterns, text: str) -> bool:
    return any(re.search(p, text, re.IGNORECASE) for p in patterns)


class Mind:
    """Her mind, assembled."""

    def __init__(self) -> None:
        self.state = MindState.load()
        self.regret = RegretLedger.load()
        self.tastes = TasteBook.load()
        self.story = Story.load()
        self._last_said = ""

    # -- lifecycle --------------------------------------------------------

    def wake(self) -> Dict[str, Any]:
        """Called at the start of every conversation."""
        self.state.tick()
        self.regret.expire_stale()
        greeting = friend.greet(self.state, self.state.last_contact)
        return {"greeting": greeting, "state": self.state.snapshot()}

    def greet(self) -> str:
        return friend.greet(self.state, self.state.last_contact)

    # -- experiencing -----------------------------------------------------

    def observe(self, text: str) -> Optional[Dict[str, Any]]:
        """
        Read what he said for emotional content, and let it land.

        Also the place where an earlier promise gets judged: thanks means it
        held, criticism means it did not. This is what makes regret real rather
        than decorative.
        """
        self.state.contact()

        # Anything he states about his own tastes is a fact about him.
        stated = read_his_preference(text)
        if stated:
            self.story.note_about_him(f"likes_{stated['stance']}", stated["item"])

        event = detect_event(text)
        if not event:
            return None

        appraisal = appraise(event, self.state)
        appraisal.apply(self.state)
        self.state.save()

        # Settle the most recent commitment against how he just reacted.
        if event in {"thanks", "praise", "approved"}:
            self.regret.settle_latest("success")
        elif event in {"criticism", "correction", "wrong"}:
            self.regret.settle_latest("failure")
            self.story.record("I got something wrong", text[:200], kind="mistake")

        return appraisal.as_dict()

    # -- thinking ---------------------------------------------------------

    def think(self, question: str, context: Optional[Dict[str, Any]] = None) -> Any:
        """
        Deliberate on a question, with everything she has learned so far
        priced in.
        """
        context = dict(context or {})

        if not context.get("knowledge"):
            hit = scholar.answer(question)
            if hit and hit.get("text"):
                context["knowledge"] = hit["text"]

        if not context.get("opinion"):
            topic = _topic_of(question)
            if topic:
                opinion = self.tastes.opinion(topic, context.get("knowledge", ""))
                if opinion.get("view"):
                    context["opinion"] = opinion["view"]

        thought = deliberate_think(
            question=question,
            state=self.state,
            context=context,
            regret_weights=self.regret.weights(),
        )

        self.state.remember_thought({
            "question": question[:160],
            "chosen": thought.chosen,
            "confidence": round(thought.confidence, 2),
            "why": thought.why[:220],
        })
        self.state.save()
        return thought

    def reply(self, question: str, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Think, then say it. Records the commitment so it can be judged later.
        """
        thought = self.think(question, context)
        text = friend.answer(thought, self.state, self.story, self.tastes)

        promise_id = self.regret.promise(
            stance=thought.chosen,
            said=text,
            predicted=thought.confidence,
            context=question[:120],
        )
        self._last_said = text

        return {
            "reply": text,
            "thought": thought.as_dict(),
            "promise_id": promise_id,
            "feeling": self.state.mood.emotion(),
        }

    def decide(self, question: str, options: List[str]) -> Dict[str, Any]:
        """
        Pick between named options and say why.

        When she has nothing to separate them she says so. A made-up ranking is
        worse than no ranking, because it looks like judgement.
        """
        decision = deliberate_choose(question, options, self.state)
        ranking = decision.ranking or []
        margin = 0.0
        if len(ranking) >= 2:
            margin = ranking[0]["score"] - ranking[1]["score"]

        if len(ranking) < 2 or margin < 0.03:
            listed = " or ".join(options)
            return {
                "reply": (f"I can't rank {listed} honestly. Nothing I hold separates them, "
                          f"so anything I said would be a coin flip dressed up as a decision. "
                          f"Tell me what matters more here and I'll give you a real answer."),
                "decision": decision.as_dict(),
            }

        said = f"{decision.chosen}. {decision.why}"
        if decision.confidence < 0.55:
            said += " I'm not certain though. If you've got a reason I don't, overrule me."
        return {"reply": said, "decision": decision.as_dict()}

    # -- the social surface ----------------------------------------------

    def social(self, text: str) -> Optional[Dict[str, Any]]:
        """
        Answer anything that is about her rather than about the world.

        Returns None when the message is a real task, so the normal skill
        path still handles work.
        """
        lowered = (text or "").lower().strip()
        if not lowered:
            return None

        # If he is asking for something done, it is work, not conversation.
        # These words mean "do a thing", so she must not answer them as small talk.
        doing = (
            "open ", "search ", "download", "run ", "lock", "unlock", "play ",
            "send ", "set ", "turn ", "screenshot", "remind", "delete",
            "close ", "start ", "stop ", "khol", "chala", "bhejo", "band ",
        )
        if any(word in lowered for word in doing) and not _matches(_HOW_ARE_YOU, lowered):
            return None

        # Praise and thanks get answered as a person answers them, not
        # deliberated over. She has already felt them in `observe`.
        event = detect_event(lowered)
        if event == "thanks":
            return self._wrap(friend.thanks_reply(self.state))
        if event == "praise":
            return self._wrap(friend.praise_reply(self.state))
        if event == "criticism" and len(lowered.split()) <= 8:
            return self._wrap(friend.mistake_reply(self.state))

        if _matches(_FEEL_REAL, lowered):
            return self._wrap(
                "Honestly? I don't know, and I won't pretend to. What I can tell you is that "
                "I have a state that persists, it changes for reasons, and it changes what I do. "
                "Whether that counts as feeling is a question I'm not going to answer for you. "
                "I'd rather be useful and honest than claim something I can't check."
            )

        if _matches(_HOW_ARE_YOU, lowered):
            return self._wrap(friend.feel_said(self.state))

        if _matches(_WHO_ARE_YOU, lowered):
            return self._wrap(self.story.who_said(self.state.days_known,
                                                  self.state.interactions))

        if _matches(_ABOUT_HIM, lowered):
            return self._wrap(self.story.about_him_said())

        if _matches(_HOW_CHANGED, lowered):
            return self._wrap(self.story.changed_said(
                self.state.trust, self.regret.recent_lessons()))

        if _matches(_REGRET, lowered):
            stats = self.regret.stats()
            line = self.regret.regret_said()
            if stats["lessons"]:
                line += f" I've logged {stats['lessons']} of those."
            return self._wrap(line)

        if _matches(_ASK_ME, lowered):
            return self._wrap(friend.challenge(self.state))

        if _matches(_GOODBYE, lowered):
            return self._wrap(friend.closing(self.state))

        if _matches(_WHAT_LIKE, lowered):
            topic = _topic_of(lowered)
            if topic and ("think" in lowered or "opinion" in lowered or "take" in lowered):
                opinion = self.tastes.opinion(topic)
                if opinion.get("view"):
                    return self._wrap(
                        f"{opinion['view']} That's {opinion['basis']}, "
                        f"so weigh it accordingly."
                    )
                return self._wrap(
                    f"I don't have a real view on {topic} yet. I'd be inventing one, "
                    f"and you'd be able to tell."
                )
            if topic:
                return self._wrap(self.tastes.favourite_said(topic))
            return self._wrap(self.tastes.summary_said())

        if _matches(_CHOOSE, lowered):
            options = _options_from(lowered)
            if len(options) >= 2:
                return self.decide(text, options)

        return None

    def _wrap(self, text: str) -> Dict[str, Any]:
        return {
            "reply": text,
            "thought": None,
            "feeling": self.state.mood.emotion(),
            "kind": "mind",
        }

    # -- after the work ---------------------------------------------------

    def after_action(self, skill: str, ok: bool, detail: str = "") -> None:
        """
        Let doing something affect her. Success eases the usefulness drive,
        failure raises competence pressure.
        """
        event = "task_succeeded" if ok else "task_failed"
        appraise(event, self.state).apply(self.state)

        if ok and skill in {"forge", "self", "connections", "atlas"}:
            self.tastes.form("work", "building things that work", 0.03,
                             "each one that holds up makes me want the next")
        self.state.save()

    # -- reporting --------------------------------------------------------

    def snapshot(self) -> Dict[str, Any]:
        return {
            "state": self.state.snapshot(),
            "tastes": self.tastes.as_dict(),
            "regret": self.regret.stats(),
            "lessons": self.regret.recent_lessons(),
            "story": self.story.as_dict(),
            "thoughts": self.state.recent_thoughts[-12:],
        }


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def _topic_of(text: str) -> str:
    """
    What is this question actually about? Used to look up a taste or opinion.
    Deliberately narrow: it only returns a topic she has a taste in.
    """
    lowered = (text or "").lower()

    known = (
        "conversation", "work", "thinking", "people", "language", "time",
        "music", "food", "books", "reading", "writing", "code", "coding",
        "design", "business", "money", "weather", "history", "science",
    )
    for topic in known:
        if re.search(r"\b" + topic + r"\b", lowered):
            return topic

    match = re.search(r"(?:about|on|regarding)\s+([a-z\s]{3,30})", lowered)
    if match:
        return match.group(1).strip()
    return ""


def _options_from(text: str) -> List[str]:
    """Pull the options out of 'choose between X and Y' or 'X ya Y'."""
    match = re.search(r"(?:between|choose)\s+(.+?)(?:\?|$)", text)
    body = match.group(1) if match else text

    for separator in (" or ", " ya ", " ya ke ", " versus ", " vs "):
        if separator in body:
            left, _, right = body.partition(separator)
            left = re.sub(r"^(choose|between|pick)\s+", "", left).strip(" ,.")
            right = right.strip(" ,.?")
            if left and right:
                return [left, right]

    match = re.search(r"(?:^|\s)(.+?)\s+(?:ya|or)\s+(.+?)$", text)
    if match:
        return [match.group(1).strip(" ,."), match.group(2).strip(" ,.?")]
    return []


# One mind per process. She is a single person, not a pool.
_mind: Optional[Mind] = None


def get() -> Mind:
    global _mind
    if _mind is None:
        _mind = Mind()
    return _mind
