"""
The answering engine.

Harmony is asked a question and this module decides what she actually knows.
The order of checks matters: a specific fact beats a general one, and a miss is
reported as a miss.

What this is, plainly: a curated reference of a few hundred carefully checked
facts, constants, elements, equations, definitions, dates and people. It is not
an encyclopaedia and it is not a model. It answers well inside its coverage and
says so outside it, which is the only honest way to build a scholar without
pretending to have read every book.

When a real language model is configured, `harmony/forge/llm.py` takes over for
anything this module cannot answer. That is the documented upgrade path, and the
reply says which one answered.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Optional

from . import domains as domain_data
from . import humanities, science

# Question shapes that mean "tell me about a thing".
_WHAT_IS = re.compile(
    r"^\s*(?:what(?:'s| is| are)|define|definition of|meaning of|explain|tell me about|who (?:is|was)|describe)\s+(.+)$",
    re.IGNORECASE,
)
_WHO = re.compile(r"^\s*who\s+(?:is|was|are|were)\s+(.+)$", re.IGNORECASE)
_HOW_MANY = re.compile(r"^\s*how (?:many|much)\s+(.+)$", re.IGNORECASE)
_WHEN = re.compile(r"^\s*when\s+(?:was|did|is)\s+(.+)$", re.IGNORECASE)
_FORMULA = re.compile(r"^\s*(?:formula|equation)\s+(?:for|of)?\s*(.+)$", re.IGNORECASE)


_ARTICLES = re.compile(r"^(?:a|an|the)\s+", re.IGNORECASE)


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip()).strip(" ?.!؟،").strip()


def _strip_article(text: str) -> str:
    """Drop a leading a/an/the so 'the speed of light' finds 'speed of light'."""
    return _ARTICLES.sub("", (text or "").strip()).strip()


def answer(question: str) -> Optional[Dict[str, Any]]:
    """
    Try to answer from the reference.

    Returns None when Harmony genuinely does not have it, so the caller can
    hand off to a language model or admit the gap. Never returns a guess.
    """
    raw = _clean(question)
    if not raw:
        return None

    lowered = raw.lower()

    # ── Explicit shapes first ──────────────────────────────────────────
    formula = _FORMULA.match(raw)
    if formula:
        found = science.find_equation(formula.group(1))
        if found:
            return _equation_result(found)

    who = _WHO.match(raw)
    if who:
        person = domain_data.find_figure(who.group(1))
        if person:
            return _figure_result(person)

    when = _WHEN.match(raw)
    if when:
        hits = humanities.search_events(_strip_article(_clean(when.group(1))), limit=1)
        if hits:
            return _event_result(hits[0])

    # ── Direct lookups, most specific first ────────────────────────────
    bare = _strip_article(lowered)

    element = science.element(bare)
    if element and _mentions(bare, element["name"]) or (element and len(bare) <= 12):
        return _element_result(element)

    constant = science.find_constant(bare)
    if constant and (_mentions(bare, constant["name"]) or constant["name"].lower().startswith(bare)):
        return _constant_result(constant)

    equation = science.find_equation(bare)
    if equation and _mentions(bare, equation["name"]):
        return _equation_result(equation)

    term = humanities.define(bare)
    if term and _mentions(bare, term["term"]):
        return _term_result(term)

    person = domain_data.find_figure(bare)
    if person and _mentions(bare, person["name"]):
        return _figure_result(person)

    sign = humanities.find_sign(bare)
    if sign and _mentions(bare, sign["sign"]):
        return _sign_result(sign)

    events = humanities.search_events(bare, limit=1)
    if events:
        return _event_result(events[0])

    # ── "What is X" against everything ─────────────────────────────────
    what = _WHAT_IS.match(raw)
    if what:
        subject = _strip_article(_clean(what.group(1)))

        term = humanities.define(subject)
        if term:
            return _term_result(term)

        element = science.element(subject)
        if element:
            return _element_result(element)

        constant = science.find_constant(subject)
        if constant:
            return _constant_result(constant)

        equation = science.find_equation(subject)
        if equation:
            return _equation_result(equation)

        person = domain_data.find_figure(subject)
        if person:
            return _figure_result(person)

        sign = humanities.find_sign(subject)
        if sign:
            return _sign_result(sign)

        domain = domain_data.find(subject)
        if domain:
            return _domain_result(domain)

    # ── A bare domain name ─────────────────────────────────────────────
    domain = domain_data.find(bare)
    if domain:
        return _domain_result(domain)

    return None


def _mentions(text: str, phrase: str) -> bool:
    return phrase.lower() in text


# ─────────────────────────────────────────────────────────────────────────────
# Result builders. Every one returns plain sentences, ready to be spoken.
# ─────────────────────────────────────────────────────────────────────────────

def _element_result(entry: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "ok": True,
        "kind": "element",
        "domain": "chemistry",
        "title": entry["name"],
        "text": science.format_element(entry),
        "data": entry,
        "source": "periodic table",
    }


def _constant_result(entry: Dict[str, Any]) -> Dict[str, Any]:
    text = science.format_constant(entry)
    if entry.get("note"):
        text += f" {entry['note']}"
    return {
        "ok": True,
        "kind": "constant",
        "domain": entry.get("domain", "physics"),
        "title": entry["name"],
        "text": text,
        "data": entry,
        "source": "CODATA",
    }


def _equation_result(entry: Dict[str, str]) -> Dict[str, Any]:
    text = f"{entry['name']}: {entry['formula']}."
    if entry.get("says"):
        text += f" {entry['says']}"
    return {
        "ok": True,
        "kind": "equation",
        "domain": entry.get("domain", "physics"),
        "title": entry["name"],
        "text": text,
        "data": entry,
        "source": "equation reference",
    }


def _term_result(entry: Dict[str, str]) -> Dict[str, Any]:
    return {
        "ok": True,
        "kind": "definition",
        "domain": entry.get("domain", ""),
        "title": entry["term"],
        "text": f"{entry['term'].capitalize()}: {entry['meaning']}",
        "data": entry,
        "source": "glossary",
    }


def _figure_result(entry: Dict[str, str]) -> Dict[str, Any]:
    return {
        "ok": True,
        "kind": "person",
        "domain": entry.get("domain", ""),
        "title": entry["name"],
        "text": f"{entry['name']}: {entry['known']}",
        "data": entry,
        "source": "biographical notes",
    }


def _event_result(entry: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "ok": True,
        "kind": "event",
        "domain": entry.get("domain", "history"),
        "title": entry["title"],
        "text": f"{entry['title']}, {entry['label']}. {entry['why']}",
        "data": entry,
        "source": "timeline",
    }


def _sign_result(entry: Dict[str, str]) -> Dict[str, Any]:
    return {
        "ok": True,
        "kind": "zodiac",
        "domain": "astrology",
        "title": entry["sign"],
        "text": (
            f"{entry['sign']} {entry['symbol']} covers {entry['dates']}, "
            f"{'an' if entry['element'][0] in 'AEIOU' else 'a'} "
            f"{entry['element']} sign, {entry['traits']}. "
            f"{humanities.ZODIAC_NOTE}"
        ),
        "data": entry,
        "source": "tradition",
    }


def _domain_result(entry: Dict[str, Any]) -> Dict[str, Any]:
    branches = ", ".join(entry.get("branches", [])[:5])
    text = f"{entry['name']} studies {entry['studies'].lower()} Main branches: {branches}."

    if entry.get("note"):
        text += f" {entry['note']}"

    return {
        "ok": True,
        "kind": "domain",
        "domain": entry["id"],
        "title": entry["name"],
        "text": text,
        "data": entry,
        "source": "domain map",
    }


# ─────────────────────────────────────────────────────────────────────────────
# Browse helpers used by the dashboard and the voice skill
# ─────────────────────────────────────────────────────────────────────────────

def stats() -> Dict[str, int]:
    return {
        "domains": domain_data.count(),
        "figures": len(domain_data.FIGURES),
        "constants": len(science.CONSTANTS),
        "elements": len(science.ELEMENTS),
        "equations": len(science.EQUATIONS),
        "events": humanities.count_events(),
        "terms": humanities.count_terms(),
        "zodiac": len(humanities.ZODIAC),
    }


def search(query: str, limit: int = 12) -> Dict[str, Any]:
    """Everything in the reference that mentions a word, for browsing."""
    needle = _clean(query).lower()
    if not needle:
        return {"query": query, "hits": [], "count": 0}

    hits: list = []

    for entry in science.ELEMENTS:
        if needle in entry["name"].lower() or needle == entry["symbol"].lower():
            hits.append({"kind": "element", "title": entry["name"], "text": science.format_element(entry)})

    for entry in science.CONSTANTS:
        if needle in entry["name"].lower() or needle == entry["symbol"].lower():
            hits.append({"kind": "constant", "title": entry["name"], "text": science.format_constant(entry)})

    for entry in science.EQUATIONS:
        if needle in entry["name"].lower() or needle in entry["formula"].lower():
            hits.append({"kind": "equation", "title": entry["name"], "text": f"{entry['formula']}. {entry.get('says') or ''}".strip()})

    for entry in humanities.GLOSSARY:
        if needle in entry["term"].lower() or needle in entry["meaning"].lower():
            hits.append({"kind": "definition", "title": entry["term"], "text": entry["meaning"]})

    for entry in domain_data.FIGURES:
        if needle in entry["name"].lower() or needle in entry["known"].lower():
            hits.append({"kind": "person", "title": entry["name"], "text": entry["known"]})

    for entry in humanities.TIMELINE:
        if needle in entry["title"].lower() or needle in entry["why"].lower():
            hits.append({"kind": "event", "title": entry["title"], "text": f"{entry['label']}. {entry['why']}"})

    for entry in humanities.ZODIAC:
        if needle in entry["sign"].lower():
            hits.append({"kind": "zodiac", "title": entry["sign"], "text": f"{entry['dates']}. {entry['traits']}."})

    for entry in domain_data.DOMAINS:
        if needle in entry["name"].lower() or needle in entry["studies"].lower():
            hits.append({"kind": "domain", "title": entry["name"], "text": entry["tagline"]})

    return {"query": query, "hits": hits[:limit], "count": len(hits)}
