"""
Harmony's brain — turns a spoken sentence into a concrete action.

Two modes:

  rule mode  : always available, no API key, fast and predictable.
  llm mode   : used when OPENAI_API_KEY or ANTHROPIC_API_KEY is configured.
               The model only *classifies*; the guard still decides execution.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

import httpx

from .. import config
from ..i18n import languages as i18n_languages
from ..i18n import lexicon
from ..scholar import knowledge as scholar
from . import personality


@dataclass
class Intent:
    kind: str                      # action | chat | confirm | cancel | unknown
    skill: str = ""                # skill name when kind == action
    args: Dict[str, Any] = field(default_factory=dict)
    reply: str = ""                # direct reply for chat/unknown
    description: str = ""          # human description of the action
    confidence: float = 1.0


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

URL_RE = re.compile(r"https?://[^\s]+", re.IGNORECASE)
DOMAIN_RE = re.compile(r"\b([a-z0-9-]+\.(?:com|org|net|io|dev|ai|co|edu|gov|pk|uk|app|xyz))\b", re.IGNORECASE)


def _extract_url(text: str) -> str:
    match = URL_RE.search(text)
    if match:
        return match.group(0).rstrip(".,;:)")
    match = DOMAIN_RE.search(text)
    if match:
        return "https://" + match.group(1)
    return ""


def _strip_leading_verbs(text: str) -> str:
    """Remove 'please', 'harmony', 'can you', etc. before parsing."""
    cleaned = text.strip()
    cleaned = re.sub(r"^(hey|hi|hello|ok|okay|harmony|please|kindly)\b[,\s]*", "", cleaned, flags=re.I)
    cleaned = re.sub(r"^(can|could|would|will)\s+you\s+", "", cleaned, flags=re.I)
    cleaned = re.sub(r"^(i\s+want\s+you\s+to|i\s+need\s+you\s+to|i'd\s+like\s+you\s+to)\s+", "", cleaned, flags=re.I)
    return cleaned.strip()


# ---------------------------------------------------------------------------
# Rule-based parser
# ---------------------------------------------------------------------------

SEARCH_PATTERNS = [
    r"^(?:google|search(?:\s+for)?|look\s+up|find\s+out\s+about|search\s+the\s+web\s+for)\s+(.+)$",
    r"^(?:what\s+is|who\s+is|tell\s+me\s+about)\s+(.+)$",
]

READ_PATTERNS = [
    r"^(?:read|open|fetch|visit|go\s+to|load|browse)\s+(?:the\s+)?(?:website\s+|page\s+|site\s+|url\s+)?(.+)$",
]

DOWNLOAD_PATTERNS = [
    r"^(?:download|grab|save|pull)\s+(.+)$",
]

TERMINAL_PATTERNS = [
    r"^(?:run|execute|type)\s+(?:the\s+)?(?:command\s+)?(.+)$",
    r"^(?:terminal|shell)\s*[:\-]?\s*(.+)$",
]

REMEMBER_PATTERNS = [
    r"^(?:remember|note|keep\s+in\s+mind)\s+(?:that\s+)?(.+)$",
]

RECALL_PATTERNS = [
    r"^(?:what\s+do\s+you\s+remember|recall|what\s+do\s+you\s+know\s+about\s+me)",
]

FORGET_PATTERNS = [
    r"^(?:forget|delete)\s+(?:memory\s+)?(.+)$",
]



# A lexicon intent is a language-independent idea. This maps it onto the skill
# and arguments that actually carry it out.
_INTENT_ACTIONS: Dict[str, tuple] = {
    "time": ("system", {"action": "time"}),
    "date": ("system", {"action": "time"}),
    "battery": ("system", {"action": "battery"}),
    "lock": ("system", {"action": "lock"}),
    "volume_up": ("system", {"action": "volume_up"}),
    "volume_down": ("system", {"action": "volume_down"}),
    "mute": ("system", {"action": "mute"}),
    "screenshot": ("system", {"action": "screenshot"}),
    "sleep": ("system", {"action": "sleep"}),
    "weather": ("atlas", {"action": "weather", "place": ""}),
    "search": ("google_search", {"query": ""}),
    "camera": ("camera", {"action": "photo"}),
    "voice_sound": ("harmony", {"action": "voice"}),
    "language": ("harmony", {"action": "language"}),
    "self_check": ("harmony", {"action": "self", "sub": "status"}),
    "security": ("harmony", {"action": "security"}),
    "shutdown": ("harmony", {"action": "shutdown"}),
    "sentinel_quake": ("sentinel", {"action": "quake"}),
    "sentinel_missile": ("sentinel", {"action": "missile"}),
    "sentinel_cyber": ("sentinel", {"action": "cyber"}),
    "sentinel_area": ("sentinel", {"action": "area"}),
    "sentinel_warnings": ("sentinel", {"action": "warnings"}),
}


def _language_intent(text: str, language: str) -> Optional[Intent]:
    """
    Match the utterance against the command vocabulary of the chosen language.

    English patterns are tried as well, because the boss mixes languages inside
    one sentence and a missed command is worse than a permissive match.
    """
    found = lexicon.detect_intent(text, language)
    if not found:
        return None

    if found in ("yes", "no", "thanks", "greet", "help", "status"):
        return Intent(
            kind="chat",
            reply=lexicon.reply(found, language, name=config.get("owner_name", "Boss")),
            description=f"{found} in {language}",
        )

    # These need a parameter pulled out of the sentence: which voice, which
    # language, on or off. The explicit English rules do that extraction, so an
    # English utterance must not be answered by the plain mapping here.
    parameterised = {"camera", "voice_sound", "language", "self_check",
                     "security", "shutdown"}
    if found in parameterised and text.isascii():
        return None

    if found in ("remember", "forget"):
        return Intent(
            kind="action", skill="memory",
            args={"action": found, "text": text},
            description=f"{found} in {language}",
        )

    mapped = _INTENT_ACTIONS.get(found)
    if not mapped:
        return None

    skill_name, args = mapped
    args = dict(args)

    if found == "search":
        stripped = _strip_leading_verbs(text)
        args["query"] = stripped or text

    return Intent(
        kind="action", skill=skill_name, args=args,
        description=f"{found} in {language}", confidence=0.9,
    )

def parse_rules(raw: str) -> Intent:
    """Deterministic intent parsing with no network calls."""
    text = raw.strip()
    if not text:
        return Intent(kind="unknown", reply=personality.unknown())

    lowered = text.lower()

    language = str(config.get("language", "en-US"))
    if lexicon.base(language) != "en":
        spoken_intent = _language_intent(raw, language)
        if spoken_intent:
            return spoken_intent
    else:
        # She is in English, but he may still speak Urdu. Read the writing
        # system and honour the command rather than pretending not to hear it.
        inferred = lexicon.detect_script_language(raw)
        if inferred:
            spoken_intent = _language_intent(raw, inferred)
            if spoken_intent:
                return spoken_intent

    # --- conversational, no action -------------------------------------
    if re.match(r"^(hi|hello|hey|good\s+(morning|afternoon|evening)|salaam|salam|assalam)", lowered):
        return Intent(kind="chat", reply=personality.greeting())

    if re.search(r"\b(who\s+are\s+you|what\s+is\s+your\s+name|introduce\s+yourself|what\s+are\s+you)\b", lowered):
        return Intent(kind="chat", reply=personality.introduction())

    if re.search(r"\b(who\s+(made|created|built)\s+you|who\s+is\s+your\s+(boss|owner|creator))\b", lowered):
        owner = config.get("owner_name", "Abdullah Anser")
        return Intent(
            kind="chat",
            reply=f"You did, Boss. {owner} created me, and you're the only one I answer to.",
        )

    if re.search(r"\b(what\s+can\s+you\s+do|your\s+(abilities|capabilities|skills)|help)\b", lowered):
        return Intent(kind="chat", reply=personality.capabilities())

    if re.search(r"\b(thank\s+you|thanks|shukriya)\b", lowered):
        return Intent(kind="chat", reply="Anytime, Boss.")

    if re.search(r"^(stop\s+listening|sleep|go\s+to\s+sleep|that's\s+all|thats\s+all)", lowered):
        return Intent(kind="chat", reply="Standing by, Boss. Call me when you need me.")

    if re.search(r"^(what\s+time\s+is\s+it|what's\s+the\s+time|time\s+please)", lowered):
        return Intent(kind="action", skill="system", args={"action": "time"}, description="Checking the time")

    if re.search(r"^(how\s+much\s+battery|battery\s+(status|level))", lowered):
        return Intent(kind="action", skill="system", args={"action": "battery"}, description="Checking battery")

    # --- phone: running on the phone itself -------------------------------
    if re.search(r"\b(run|work|install|live|be)\b.{0,30}\b(on|in|from)\s+(my\s+)?"
                 r"(phone|mobile|android|iQOO)\b", lowered) \
       or re.search(r"\b(without|no)\s+(my\s+)?(macbook|mac|laptop|computer)\b", lowered):
        if re.search(r"\b(how|steps|install|set\s*up|guide)\b", lowered):
            return Intent(kind="action", skill="phone", args={"action": "hint"},
                          description="Giving you the phone install steps")
        return Intent(kind="action", skill="phone", args={"action": "status"},
                      description="Checking phone mode")

    if re.search(r"\bphone\s+mode\b", lowered):
        if re.search(r"\b(turn\s+off|disable|stop|off)\b", lowered):
            return Intent(kind="action", skill="phone", args={"action": "disable"},
                          description="Turning phone mode off")
        if re.search(r"\b(turn\s+on|enable|on|start)\b", lowered):
            return Intent(kind="action", skill="phone", args={"action": "enable"},
                          description="Turning phone mode on")
        return Intent(kind="action", skill="phone", args={"action": "status"},
                      description="Checking phone mode")

    if re.search(r"\bfingerprint\b", lowered):
        if re.search(r"\b(forget|remove|delete|clear)\b", lowered):
            return Intent(kind="action", skill="phone", args={"action": "forget"},
                          description="Removing the fingerprint")
        return Intent(kind="action", skill="phone", args={"action": "fingerprint"},
                      description="Checking your fingerprint")

    # --- automations: alarms and reminders ---------------------------------
    if re.search(r"\bcan\s+you\s+(actually\s+)?wake\s+me\b|\bwill\s+(the\s+)?alarm\s+(really\s+)?(ring|work)\b", lowered):
        return Intent(kind="action", skill="automations", args={"action": "capability"},
                      description="Explaining where alarms ring")

    # Checked before the general time rules, because "wake me at six" is a
    # request to set something, not a question about what time it is.
    if re.search(r"\b(wake\s+me|set\s+(an?\s+)?alarm|alarm\s+(for|at)|"
                 r"remind\s+me|reminder\s+(for|at)|set\s+(a\s+)?reminder|"
                 r"every\s+(day|weekday|monday|tuesday|wednesday|thursday|friday|saturday|sunday))\b",
                 lowered) \
       and not re.search(r"\b(what|which|list|show|delete|remove|cancel|turn\s+off)\b", lowered):
        return Intent(kind="action", skill="automations",
                      args={"action": "add", "text": raw},
                      description="Setting that for you")

    if re.search(r"\b(what|which|list|show)\b.*\b(alarms?|reminders?|automations?)\b", lowered):
        return Intent(kind="action", skill="automations", args={"action": "list"},
                      description="Listing your alarms")

    # Deleting an alarm, read procedurally rather than by regex, because the
    # label can sit on either side of the noun: "delete my wake up alarm" and
    # "delete the alarm called wake up" are the same request.
    alarm_verb = re.search(r"\b(?:delete|remove|cancel)\s+(.+)$", lowered)
    if alarm_verb and re.search(r"\b(alarm|reminder|automation)s?\b", lowered):
        rest = alarm_verb.group(1)
        noun = re.search(r"\b(alarm|reminder|automation)s?\b", rest)
        if noun:
            # \b and \s* rather than \s+, because "the" alone has no trailing
            # space and an article would otherwise be read as the name.
            before = re.sub(r"^(?:my|the|a|an)\b\s*", "", rest[:noun.start()].strip())
            after = re.sub(r"^(?:called|named|for|to|about)\b\s*",
                           "", rest[noun.end():].strip())
            name = (before or after).strip(" ?.!")
            if name:
                return Intent(kind="action", skill="automations",
                              args={"action": "remove", "name": name},
                              description="Deleting that alarm")

    # --- vault: secret projects -------------------------------------------
    if re.search(r"\b(lock|seal)\s+(the\s+)?vault\b", lowered):
        return Intent(kind="action", skill="vault", args={"action": "lock"},
                      description="Locking the vault")

    if re.search(r"\bvault\b", lowered) and re.search(r"\b(what|list|show|status|unlocked|locked|inside|in\s+it)\b", lowered):
        return Intent(kind="action", skill="vault",
                      args={"action": "list" if "unlocked" not in lowered else "status"},
                      description="Checking the vault")

    # --- packs: the four domains ------------------------------------------
    pack_plan = re.search(r"\b(?:plan|blueprint|playbook|roadmap)\b", lowered)
    if pack_plan and re.search(r"\b(school|teach|lesson|curriculum|class)\b", lowered):
        return Intent(kind="action", skill="packs",
                      args={"action": "plan", "pack": "teacher", "text": raw},
                      description="Planning that as teaching work")

    if pack_plan and re.search(r"\b(build|construct|house|plot|site|building|renovat)\b", lowered):
        return Intent(kind="action", skill="packs",
                      args={"action": "plan", "pack": "construction", "text": raw},
                      description="Planning that as building work")

    if pack_plan and re.search(r"\b(team|manage|hiring|okr|delegat|staff)\b", lowered):
        return Intent(kind="action", skill="packs",
                      args={"action": "plan", "pack": "management", "text": raw},
                      description="Planning that as team work")

    if pack_plan and re.search(r"\b(brand|design|logo|ui|ux|identity)\b", lowered):
        return Intent(kind="action", skill="packs",
                      args={"action": "plan", "pack": "design", "text": raw},
                      description="Planning that as design work")

    if re.search(r"\b(what|which|list|show)\b.*\bpacks?\b", lowered):
        return Intent(kind="action", skill="packs", args={"action": "list"},
                      description="Listing her packs")

    # --- abilities: teaching her something new ---------------------------
    # Checked before the general rules because "create an ability that counts
    # words" would otherwise be answered by the word-counting ability itself.
    create_match = re.search(
        r"\b(?:create|make|add|build|teach\s+yourself)\s+(?:me\s+)?"
        r"(?:a\s+|an\s+|new\s+)*ability\s+(?:that\s+|to\s+|which\s+|for\s+)?(.+)$",
        raw, re.I)
    if create_match and len(create_match.group(1).strip()) > 3:
        return Intent(kind="action", skill="abilities",
                      args={"action": "create",
                            "description": create_match.group(1).strip(" ?.!")},
                      description="Drafting a new ability")

    if re.search(r"\b(what|which|list|show)\b.*\babilities\b", lowered) \
       or re.search(r"\babilities\s+(do\s+you\s+have|list)\b", lowered):
        return Intent(kind="action", skill="abilities", args={"action": "list"},
                      description="Listing her abilities")

    if re.search(r"\b(install|activate|confirm)\s+(it|the\s+ability|that\s+ability)\b", lowered) \
       or re.match(r"^install$", lowered):
        return Intent(kind="action", skill="abilities", args={"action": "install"},
                      description="Installing the drafted ability")

    if re.search(r"\b(cancel|discard|forget|drop)\s+(it|that|the\s+(ability|draft))\b", lowered) \
       and re.search(r"\b(ability|draft)\b", lowered):
        return Intent(kind="action", skill="abilities", args={"action": "cancel"},
                      description="Discarding the draft")

    ability_name = re.search(r"\b(?:delete|remove)\s+(?:the\s+)?ability\s+([a-z0-9_]+)\b", lowered)
    if ability_name:
        return Intent(kind="action", skill="abilities",
                      args={"action": "remove", "name": ability_name.group(1)},
                      description=f"Deleting {ability_name.group(1)}")

    ability_src = re.search(r"\b(?:show|read|open)\s+(?:me\s+)?(?:the\s+)?code\s+(?:of|for)\s+([a-z0-9_]+)\b", lowered) \
        or re.search(r"\b(?:show|read)\s+(?:me\s+)?(?:the\s+)?ability\s+([a-z0-9_]+)\b", lowered)
    if ability_src:
        return Intent(kind="action", skill="abilities",
                      args={"action": "source", "name": ability_src.group(1)},
                      description="Reading the ability's code")

    ability_toggle = re.search(r"\b(turn\s+(on|off)|enable|disable)\s+(?:the\s+)?ability\s+([a-z0-9_]+)\b", lowered)
    if ability_toggle:
        on = ability_toggle.group(1).endswith("on") or ability_toggle.group(1) == "enable"
        return Intent(kind="action", skill="abilities",
                      args={"action": "enable" if on else "disable",
                            "name": ability_toggle.group(3)},
                      description=f"Turning {ability_toggle.group(3)} {'on' if on else 'off'}")

    # --- sentinel: early warning -----------------------------------------
    # These come before the map rules, because "what is happening around me" is
    # a question about danger, not a request for a news feed.
    if re.search(r"\b(earthquakes?|quake|tremor|seismic|zalzala|bhookamp)\b", lowered):
        return Intent(kind="action", skill="sentinel", args={"action": "quake"},
                      description="Checking for earthquakes")

    if re.search(r"\b(missiles?|ballistic|rockets?|airstrikes?|air\s+strikes?|warhead|incoming)\b", lowered):
        return Intent(kind="action", skill="sentinel", args={"action": "missile"},
                      description="Checking missile reports")

    if re.search(r"\b(cyber\s*(attack|attacks|threat|threats)?|hacked|hacker|breach|breaches|"
                 r"exploited|vulnerabilit(y|ies)|zero.?day)\b", lowered):
        return Intent(kind="action", skill="sentinel", args={"action": "cyber"},
                      description="Checking cyber threats")

    link_match = re.search(
        r"((?:https?://)[^\s]+"
        r"|[\w-]+(?:\.[\w-]+)+\.(?:com|net|org|pk|io|top|xyz|info|biz|co|link|click)[^\s]*)",
        lowered,
    )
    if re.search(r"\b(is\s+(this|that)\s+(link|url|site)\s+safe|check\s+(this\s+)?(link|url|site)|safe\s+to\s+click)\b", lowered):
        target = link_match.group(1) if link_match else ""
        return Intent(kind="action", skill="sentinel",
                      args={"action": "link", "url": target},
                      description="Checking a link")

    if re.search(r"\b(what\s+(?:is|'s|s)\s+flying|aircraft\s+(near|around|overhead)|planes?\s+(near|around|overhead)|"
                 r"flights?\s+(near|around|overhead))\b", lowered):
        return Intent(kind="action", skill="sentinel", args={"action": "aircraft"},
                      description="Checking aircraft nearby")

    if re.search(r"\b(ships?|vessels?|boats?|naval|warships?)\s*(near|around|offshore)?\b", lowered) \
       and re.search(r"\b(near|around|me|offshore|coast)\b", lowered):
        return Intent(kind="action", skill="sentinel", args={"action": "ships"},
                      description="Checking vessels nearby")

    if re.search(r"\b(around\s+me|near\s+me|my\s+area|my\s+region)\b", lowered) \
       and re.search(r"\b(what\s+(?:is|'s|s)\s+(happening|going\s+on)|anything|danger|threat|situation)\b", lowered):
        return Intent(kind="action", skill="sentinel", args={"action": "area"},
                      description="Checking the area around him")

    if re.search(r"\b(warnings?|alerts?)\b", lowered) \
       and re.search(r"\b(my|show|list|what|any|have|me)\b", lowered):
        return Intent(kind="action", skill="sentinel", args={"action": "warnings"},
                      description="Listing warnings")

    if re.search(r"\b(stop|pause|disable)\s+(watching|the\s+watch|monitoring)\b", lowered):
        return Intent(kind="action", skill="sentinel", args={"action": "stop"},
                      description="Stopping the watch")

    if re.search(r"\b(start|begin|resume|enable)\s+(watching|the\s+watch|monitoring)\b", lowered) \
       or re.search(r"\bare\s+you\s+watching\b", lowered):
        return Intent(kind="action", skill="sentinel", args={"action": "start"},
                      description="Starting the watch")

    if re.search(r"\b(what\s+can\s+you\s+warn|what\s+do\s+you\s+watch|"
                 r"early\s+warning|can\s+you\s+predict)\b", lowered):
        return Intent(kind="action", skill="sentinel", args={"action": "capability"},
                      description="Explaining what she can warn about")

    # --- confirmation / cancellation -----------------------------------
    if guard_like_yes(lowered):
        return Intent(kind="confirm")
    if guard_like_no(lowered):
        return Intent(kind="cancel")

    # --- atlas (the map) -------------------------------------------------
    # These come before the generic "what is X" search rule, otherwise
    # "what is the weather" would be answered with a web search.
    if re.search(r"\b(where\s+(is|are)\s+(the\s+)?(iss|space\s+station|astronauts))\b", lowered):
        return Intent(kind="action", skill="atlas", args={"action": "iss"}, description="Finding the space station")

    if re.search(r"\b(when\b.*\b(iss|space\s+station)\b.*\b(pass|over|visible)|next\s+(iss\s+)?pass)\b", lowered):
        return Intent(kind="action", skill="atlas", args={"action": "passes"}, description="Checking satellite passes")

    if re.search(r"\b(air\s+quality|pollution|aqi|smog)\b", lowered):
        return Intent(kind="action", skill="atlas", args={"action": "air"}, description="Checking air quality")

    weather_match = re.search(r"\b(?:weather|forecast|temperature)\b(?:\s+(?:in|at|for)\s+(.+))?$", lowered)
    if re.search(r"\b(weather|forecast|temperature|how\s+(hot|cold)\s+is\s+it|is\s+it\s+raining|will\s+it\s+rain)\b", lowered):
        place = ""
        if weather_match and weather_match.group(1):
            place = weather_match.group(1).strip(" ?.!")
        return Intent(kind="action", skill="atlas", args={"action": "weather", "place": place}, description="Checking the weather")

    if re.search(r"\b(sunrise|sunset|daylight)\b", lowered):
        return Intent(kind="action", skill="atlas", args={"action": "sun"}, description="Checking sun times")

    if re.search(r"\b(satellites?\s+(overhead|above|over\s+me))\b", lowered):
        return Intent(kind="action", skill="atlas", args={"action": "overhead"}, description="Scanning the sky")

    if re.search(r"\b(what.?s\s+happening|any\s+(news|incidents)|news\s+(around|near)|\bincidents?\b|earthquakes?|disasters?|emergenc(y|ies))\b", lowered):
        return Intent(kind="action", skill="atlas", args={"action": "incidents"}, description="Checking what is happening")

    if re.search(r"\b(who.?s\s+on\s+the\s+map|who\s+am\s+i\s+tracking|where\s+is\s+everyone|track(ing)?\s+(them|everyone))\b", lowered):
        return Intent(kind="action", skill="atlas", args={"action": "track"}, description="Checking the map")

    if re.search(r"\b(where\s+am\s+i|what.?s\s+my\s+(location|position))\b", lowered):
        return Intent(kind="action", skill="atlas", args={"action": "where"}, description="Finding you")

    route_match = re.search(r"\b(?:how\s+far\s+is|directions?\s+to|how\s+(?:do\s+i|to)\s+get\s+to)\s+(.+)$", lowered)
    if route_match:
        return Intent(
            kind="action", skill="atlas",
            args={"action": "route", "destination": route_match.group(1).strip(" ?.!")},
            description="Working out the route",
        )

    # --- memory ---------------------------------------------------------
    for pattern in RECALL_PATTERNS:
        if re.match(pattern, lowered):
            return Intent(kind="action", skill="memory", args={"action": "recall"}, description="Recalling")

    for pattern in FORGET_PATTERNS:
        if re.match(pattern, lowered):
            target = re.match(pattern, text, re.I).group(1)
            return Intent(kind="action", skill="memory", args={"action": "forget", "query": target}, description="Forgetting")

    for pattern in REMEMBER_PATTERNS:
        if re.match(pattern, lowered):
            fact = re.match(pattern, text, re.I).group(1)
            return Intent(kind="action", skill="memory", args={"action": "remember", "fact": fact}, description="Remembering that")

    # --- system ---------------------------------------------------------
    if re.search(r"\b(volume\s+up|louder|turn\s+it\s+up)\b", lowered):
        return Intent(kind="action", skill="system", args={"action": "volume_up"}, description="Raising volume")
    if re.search(r"\b(volume\s+down|quieter|turn\s+it\s+down)\b", lowered):
        return Intent(kind="action", skill="system", args={"action": "volume_down"}, description="Lowering volume")
    if re.search(r"\b(mute|silence)\b", lowered):
        return Intent(kind="action", skill="system", args={"action": "mute"}, description="Muting")
    if re.search(r"\b(unmute|sound\s+on)\b", lowered):
        return Intent(kind="action", skill="system", args={"action": "unmute"}, description="Unmuting")
    if re.search(r"\block\s+(my\s+)?(mac|screen|computer)\b", lowered):
        return Intent(kind="action", skill="system", args={"action": "lock"}, description="Locking the Mac")
    if re.search(r"\b(sleep|hibernate)\s+(my\s+)?(mac|computer)\b", lowered):
        return Intent(kind="action", skill="system", args={"action": "sleep"}, description="Putting the Mac to sleep")
    if re.search(r"\b(screenshot|screen\s+shot|capture\s+screen)\b", lowered):
        return Intent(kind="action", skill="system", args={"action": "screenshot"}, description="Taking a screenshot")

    # A dashboard page is not a macOS app. Without this, "open Forge" would try
    # to launch something called Forge from the Applications folder.
    page_names = ("console", "voice", "mind", "atlas", "forge", "self",
                  "fortress", "apps", "languages", "settings")
    page_match_early = re.search(
        r"\b(?:open|go\s+to|show)\s+(?:the\s+)?(\w[\w\s]*?)(?:\s+(?:page|tab|screen))?\s*$",
        lowered)
    if page_match_early and page_match_early.group(1).strip() in page_names:
        return Intent(kind="action", skill="harmony",
                      args={"action": "dashboard",
                            "page": page_match_early.group(1).strip()},
                      description=f"Opening {page_match_early.group(1).strip().title()}")

    open_match = re.search(r"\bopen\s+(\w[\w\s]*)$", lowered)
    if open_match:
        return Intent(
            kind="action", skill="system",
            args={"action": "open_app", "app": open_match.group(1).strip()},
            description="Opening an app",
        )

    # --- download -------------------------------------------------------
    for pattern in DOWNLOAD_PATTERNS:
        match = re.match(pattern, text, re.I)
        if match:
            url = _extract_url(match.group(1)) or _extract_url(text)
            if url:
                return Intent(
                    kind="action", skill="downloader",
                    args={"url": url},
                    description=f"Downloading {url}",
                )

    # --- terminal -------------------------------------------------------
    for pattern in TERMINAL_PATTERNS:
        match = re.match(pattern, text, re.I)
        if match:
            command = match.group(1).strip().strip('"').strip("'")
            if command:
                return Intent(
                    kind="action", skill="terminal",
                    args={"command": command},
                    description=f"Running: {command[:80]}",
                )

    # --- read website ---------------------------------------------------
    for pattern in READ_PATTERNS:
        match = re.match(pattern, text, re.I)
        if match:
            url = _extract_url(match.group(1)) or _extract_url(text)
            if url:
                return Intent(
                    kind="action", skill="web_reader",
                    args={"url": url},
                    description=f"Reading {url}",
                )

    # --- camera: her eyes, only on command -------------------------------
    # These come before the generic search rule so "what do you see" is not
    # answered with a web lookup.
    camera_switch = (
        re.search(r"\b(turn|switch)\s+(the\s+)?camera\s+(off|on)\b", lowered)
        or re.search(r"\b(turn|switch)\s+(off|on)\s+(the\s+)?camera\b", lowered)
        or re.search(r"\bcamera\s+(off|on)\b", lowered)
    )
    if camera_switch:
        state = "off" if re.search(r"\boff\b", lowered) else "on"
        return Intent(kind="action", skill="harmony",
                      args={"action": "settings", "key": "camera_enabled",
                            "value": False if state == "off" else True},
                      description=f"Turning the camera {state}")

    if re.search(r"\b(record|take|make)\s+(a\s+)?(video|clip|recording)\b", lowered):
        seconds = 5.0
        match = re.search(r"(\d+(?:\.\d+)?)\s*(second|sec|minute|min)", lowered)
        if match:
            value = float(match.group(1))
            if match.group(2).startswith("min"):
                value *= 60
            seconds = min(30.0, value)
        return Intent(kind="action", skill="camera",
                      args={"action": "video", "seconds": seconds},
                      description=f"Recording {seconds:.0f} seconds")

    if re.search(r"\b(how\s+many\s+(photos?|pictures?|captures?)|what\s+have\s+you\s+captured|your\s+gallery)\b", lowered):
        return Intent(kind="action", skill="camera", args={"action": "list"},
                      description="Checking the gallery")

    if re.search(r"\b(the\s+)?(last|latest)\s+(photo|picture|shot|capture)\b", lowered):
        return Intent(kind="action", skill="camera", args={"action": "last"},
                      description="Finding the last photo")

    if re.search(r"\b(camera\s+(status|ready|working)|can\s+you\s+see\s+me)\b", lowered):
        return Intent(kind="action", skill="camera", args={"action": "status"},
                      description="Checking the camera")

    if re.search(r"\b(take|snap|grab|capture)\s+(a\s+|the\s+)?(photo|picture|pic|shot|selfie)\b", lowered) \
       or re.search(r"\buse\s+the\s+camera\b", lowered) \
       or re.search(r"\b(look\s+at\s+(this|that)|what\s+(do|can)\s+you\s+see|show\s+me\s+what\s+you\s+see)\b", lowered) \
       or re.match(r"^camera\b", lowered):
        return Intent(kind="action", skill="camera", args={"action": "photo"},
                      description="Taking a photo")

    # --- her own voice and language --------------------------------------
    if re.search(r"\b(which|what)\s+(voices|sounds)\b", lowered) \
       or re.search(r"\b(what\s+voice|how\s+do\s+you\s+sound)\b", lowered):
        return Intent(kind="action", skill="harmony", args={"action": "voice"},
                      description="Listing her voices")

    voice_match = re.search(
        r"\b(?:change|switch|use|set)\s+(?:your\s+)?(?:voice|sound)\s*(?:to\s+)?"
        r"(aria|sage|atlas|nova|ember)?\b", lowered)
    if re.search(r"\b(aria|sage|atlas|nova|ember)\s+(voice|sound)\b", lowered):
        name = re.search(r"\b(aria|sage|atlas|nova|ember)\b", lowered).group(1)
        return Intent(kind="action", skill="harmony",
                      args={"action": "voice", "profile": name},
                      description=f"Switching to {name.title()}")
    if voice_match and voice_match.group(1):
        name = voice_match.group(1)
        return Intent(kind="action", skill="harmony",
                      args={"action": "voice", "profile": name},
                      description=f"Switching to {name.title()}")
    if re.search(r"\b(change|switch)\s+(your\s+)?(voice|sound)\b", lowered):
        return Intent(kind="action", skill="harmony", args={"action": "voice"},
                      description="Listing her voices")

    language_match = re.search(
        r"\b(?:speak|talk|reply|answer|switch\s+to|change\s+(?:the\s+)?language\s+to)"
        r"\s+(?:in\s+)?(urdu|english|hindi|punjabi|bengali|arabic|persian|farsi|turkish|"
        r"spanish|french|german|chinese|italian|portuguese|russian|japanese|korean)\b", lowered)
    if language_match:
        return Intent(kind="action", skill="harmony",
                      args={"action": "language", "name": language_match.group(1)},
                      description=f"Switching to {language_match.group(1).title()}")
    if re.search(r"\b(which|what)\s+languages\b", lowered):
        return Intent(kind="action", skill="harmony", args={"action": "language"},
                      description="Listing her languages")

    # --- her own code, security, and the apps ----------------------------
    if re.search(r"\b(check|verify|read)\s+(your\s+)?(own\s+)?(code|source|self)\b", lowered) \
       or re.search(r"\byour\s+integrity\b", lowered):
        return Intent(kind="action", skill="harmony",
                      args={"action": "self", "sub": "status"},
                      description="Checking her own source")

    if re.search(r"\b(security|fortress)\s+(status|report|check)\b", lowered) \
       or re.search(r"\bare\s+you\s+secure\b", lowered) \
       or re.search(r"\bwho\s+tried\s+to\s+(get\s+in|access|hack)\b", lowered):
        return Intent(kind="action", skill="harmony", args={"action": "security"},
                      description="Checking her defences")

    if re.search(r"\b(open\s+forge|forge\s+(status|projects?))\b", lowered):
        return Intent(kind="action", skill="harmony",
                      args={"action": "forge", "sub": "list"},
                      description="Opening Forge")

    if re.search(r"\b(what\s+settings|which\s+settings)\b", lowered):
        return Intent(kind="action", skill="harmony", args={"action": "settings"},
                      description="Listing her settings")

    if re.search(r"\bshut\s?down\b", lowered) or re.search(r"\bgo\s+quiet\b", lowered):
        return Intent(kind="action", skill="harmony", args={"action": "shutdown"},
                      description="Going quiet")

    page_match = re.search(
        r"\b(?:open|go\s+to|show)\s+(?:the\s+)?"
        r"(console|voice|mind|atlas|forge|self|fortress|apps|languages|settings)\b"
        r"(?:\s+(?:page|tab|screen))?", lowered)
    if page_match and page_match.group(1) not in {"forge", "atlas"}:
        return Intent(kind="action", skill="harmony",
                      args={"action": "dashboard", "page": page_match.group(1)},
                      description=f"Opening {page_match.group(1).title()}")

    # --- apps: mail, calendar, chat ---------------------------------------
    if re.search(r"\b(what|which)\s+apps?\s+(are\s+)?connected\b|\bconnected apps\b", lowered):
        return Intent(kind="action", skill="apps", args={"action": "status"},
                      description="Checking connected apps")

    if re.search(r"\b(any\s+new\s+(mail|email)|check\s+(my\s+)?(mail|email|inbox)|unread\s+(mail|email))\b", lowered):
        return Intent(kind="action", skill="apps",
                      args={"action": "list", "provider": "gmail", "params": {"limit": 5}},
                      description="Checking your mail")

    if re.search(r"\b(what(?:'s|\s+is)\s+on\s+my\s+calendar|my\s+schedule|any\s+meetings?\s+today|what(?:'s|\s+is)\s+my\s+day)\b", lowered):
        return Intent(kind="action", skill="apps",
                      args={"action": "today", "provider": "gcal", "params": {"limit": 5}},
                      description="Checking your calendar")

    if re.search(r"\b(github\s+(repos|repositories)|my\s+repos)\b", lowered):
        return Intent(kind="action", skill="apps",
                      args={"action": "repos", "provider": "github", "params": {"limit": 10}},
                      description="Listing your repositories")

    if re.search(r"\b(what(?:'s|\s+is)\s+playing|now\s+playing|spotify)\b", lowered):
        return Intent(kind="action", skill="apps",
                      args={"action": "now_playing", "provider": "spotify", "params": {}},
                      description="Checking what is playing")

    # --- scholar: questions Harmony can actually answer -------------------
    # This sits before the web search rule, otherwise "what is entropy" would
    # be sent to Google when the answer is already on the machine.
    if re.match(r"^\s*(what|who|when|where|why|how|define|explain|tell me about|formula)\b", lowered):
        found = scholar.answer(raw)
        if found:
            return Intent(
                kind="scholar",
                reply=found["text"],
                args={"domain": found.get("domain", ""), "kind": found.get("kind", ""),
                      "title": found.get("title", ""), "source": found.get("source", "")},
                description=f"Scholar: {found.get('title', '')}",
            )

    # --- search ---------------------------------------------------------
    for pattern in SEARCH_PATTERNS:
        match = re.match(pattern, text, re.I)
        if match:
            query = match.group(1).strip().rstrip("?.")
            if query:
                return Intent(
                    kind="action", skill="google_search",
                    args={"query": query},
                    description=f"Searching for {query}",
                )

    return Intent(kind="unknown", reply=personality.unknown())


def guard_like_yes(text: str) -> bool:
    yes = ("yes", "yeah", "yep", "do it", "go ahead", "confirm", "sure", "haan", "han")
    return any(text == y or text.startswith(y + " ") or text.startswith(y + ",") for y in yes)


def guard_like_no(text: str) -> bool:
    no = ("no", "cancel", "stop", "don't", "dont", "abort", "never mind", "nahi")
    return any(text == n or text.startswith(n + " ") or text.startswith(n + ",") for n in no)


# ---------------------------------------------------------------------------
# LLM classifier (optional)
# ---------------------------------------------------------------------------

CLASSIFIER_PROMPT = """You convert a boss's spoken request into one JSON action.

Available skills and their arguments:

google_search  -> {"query": string}
web_reader     -> {"url": string}
downloader     -> {"url": string, "filename": string (optional)}
terminal       -> {"command": string}
system         -> {"action": one of volume_up|volume_down|volume_set|mute|unmute|lock|sleep|screenshot|open_app|info|time|battery, "app": string (only for open_app), "value": int (only for volume_set)}
memory         -> {"action": "remember"|"recall"|"forget", "fact": string, "query": string}

If the request is conversation, not an action, return {"kind": "chat"}.
If it is a yes/no answer to a pending confirmation, return {"kind": "confirm"} or {"kind": "cancel"}.
If you genuinely cannot tell, return {"kind": "unknown"}.

Return ONLY minified JSON, no prose, no markdown.

Examples:
"search for the latest macbook" -> {"kind":"action","skill":"google_search","args":{"query":"the latest macbook"}}
"read apple dot com" -> {"kind":"action","skill":"web_reader","args":{"url":"https://apple.com"}}
"run ls minus la" -> {"kind":"action","skill":"terminal","args":{"command":"ls -la"}}
"who are you" -> {"kind":"chat"}
"""


def _llm_classify(text: str) -> Optional[Intent]:
    provider = (config.get("llm_provider") or "none").lower()
    if provider == "none":
        return None

    try:
        if provider == "openai" and os.getenv("OPENAI_API_KEY"):
            resp = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {os.getenv('OPENAI_API_KEY')}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": config.get("llm_model", "gpt-4o-mini"),
                    "messages": [
                        {"role": "system", "content": CLASSIFIER_PROMPT},
                        {"role": "user", "content": text},
                    ],
                    "temperature": 0,
                },
                timeout=25.0,
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            return _intent_from_json(content)

        if provider == "anthropic" and os.getenv("ANTHROPIC_API_KEY"):
            resp = httpx.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": os.getenv("ANTHROPIC_API_KEY"),
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json",
                },
                json={
                    "model": config.get("llm_model", "claude-3-5-sonnet-latest"),
                    "max_tokens": 300,
                    "system": CLASSIFIER_PROMPT,
                    "messages": [{"role": "user", "content": text}],
                },
                timeout=25.0,
            )
            resp.raise_for_status()
            content = resp.json()["content"][0]["text"]
            return _intent_from_json(content)

    except Exception:
        return None

    return None


def _intent_from_json(content: str) -> Optional[Intent]:
    content = content.strip().strip("`")
    if content.startswith("json"):
        content = content[4:].strip()
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", content, re.DOTALL)
        if not match:
            return None
        try:
            data = json.loads(match.group(0))
        except json.JSONDecodeError:
            return None

    kind = data.get("kind", "unknown")
    if kind != "action":
        return Intent(kind=kind)

    skill = data.get("skill", "")
    args = data.get("args", {}) or {}
    return Intent(
        kind="action",
        skill=skill,
        args=args,
        description=f"{skill} request",
        confidence=0.85,
    )


def parse(raw: str) -> Intent:
    """Parse a spoken command into an intent, LLM first when configured."""
    text = raw.strip()
    if not text:
        return Intent(kind="unknown", reply=personality.unknown())

    llm_intent = _llm_classify(text)
    if llm_intent and llm_intent.kind == "action" and llm_intent.skill:
        return llm_intent

    return parse_rules(text)
