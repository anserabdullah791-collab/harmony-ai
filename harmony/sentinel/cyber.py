"""
Cyber watch — what can actually be known about an attack on him.

The request was "if a cyber attack is coming, tell me". There is no feed that
says that. Attacks do not announce themselves in advance, and anyone claiming a
service that predicts them is selling noise.

What is genuinely knowable, and what this module does:

  1. **Exploited-in-the-wild vulnerabilities.** CISA publishes a live list of
     vulnerabilities that are being actively exploited right now. Free, no key,
     updated as agencies confirm them. If something he runs appears there, that
     is a real, current threat.
  2. **Breach exposure.** Whether his email appears in a known breach. The
     Pwned Passwords API is free and uses k-anonymity; the breach-by-email API
     needs a paid key, so this stays dark until he provides one rather than
     pretending to check.
  3. **Attempts against this machine.** Fortress already logs blocked requests,
     rate-limit trips and injection attempts. That is real evidence, and it is
     local, so nobody else can see it.
  4. **A link he is about to click.** Local heuristics on a URL, no network
     call, no data leaving the Mac.

Each of these is evidence. None of them is a forecast, and the wording of every
alert says so.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from .. import config
from ..atlas import cache

KEV_URL = (
    "https://www.cisa.gov/sites/default/files/feeds/"
    "known_exploited_vulnerabilities.json"
)

# Re-check the exploited list no more than hourly. It changes daily at most.
KEV_TTL = 3600


@dataclass
class CyberFinding:
    kind: str
    severity: str          # critical | high | medium | low | info
    title: str
    detail: str
    evidence: str = ""
    url: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return {
            "kind": self.kind,
            "severity": self.severity,
            "title": self.title,
            "detail": self.detail,
            "evidence": self.evidence,
            "url": self.url,
        }


# --------------------------------------------------------------------------
# 1. Actively exploited vulnerabilities
# --------------------------------------------------------------------------

def exploited(limit: int = 400) -> List[Dict[str, Any]]:
    """
    CISA's known-exploited list, newest additions first.

    This is the closest thing to "an attack is happening" that exists publicly,
    and it is about software in general rather than him specifically. Which is
    exactly why the caller has to match it against what he actually runs.
    """
    payload = cache.optional(lambda: cache.fetch_json(KEV_URL, kind="cisa_kev"))
    if not payload:
        return []

    rows = []
    for vuln in (payload.get("vulnerabilities") or [])[:limit]:
        rows.append({
            "cve": vuln.get("cveID", ""),
            "vendor": vuln.get("vendorProject", ""),
            "product": vuln.get("product", ""),
            "name": vuln.get("vulnerabilityName", ""),
            "added": vuln.get("dateAdded", ""),
            "due": vuln.get("dueDate", ""),
            "ransomware": str(vuln.get("knownRansomwareCampaignUse", "")).lower() == "known",
            "description": (vuln.get("shortDescription") or "")[:400],
        })

    rows.sort(key=lambda r: r["added"], reverse=True)
    return rows


def newest_exploited(days: int = 7) -> List[Dict[str, Any]]:
    """Additions in the last few days, which is what an alert should carry."""
    from datetime import datetime, timedelta

    cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    return [row for row in exploited() if row["added"] >= cutoff]


def matches_his_stack() -> List[Dict[str, Any]]:
    """
    Which exploited vulnerabilities touch software he actually runs.

    The list of what he runs comes from config, not from guessing, because a
    false match here trains him to ignore the real ones.
    """
    stack = [str(s).lower() for s in (config.get("software_stack") or [])]
    if not stack:
        return []

    hits = []
    for row in newest_exploited(days=30):
        haystack = f"{row['vendor']} {row['product']} {row['name']}".lower()
        for product in stack:
            if product and product in haystack:
                hits.append({**row, "matched": product})
                break
    return hits


# --------------------------------------------------------------------------
# 2. Breach exposure
# --------------------------------------------------------------------------

def breaches(email: str = "") -> Dict[str, Any]:
    """
    Has his email been in a breach?

    Honest about the key: HIBP's breach-by-email endpoint is paid. Without a key
    this returns a clear "not checked" rather than an empty list that would read
    as "you're clean".
    """
    email = (email or str(config.get("owner_email", ""))).strip()
    key = str(config.get("hibp_api_key", "") or "").strip()

    if not email:
        return {"checked": False, "reason": "No email set in settings.", "breaches": []}
    if not key:
        return {
            "checked": False,
            "reason": ("Breach lookup needs a Have I Been Pwned API key. "
                       "Without one I won't pretend to have checked."),
            "breaches": [],
        }

    import json
    import urllib.request

    request = urllib.request.Request(
        f"https://haveibeenpwned.com/api/v3/breachedaccount/{email}?truncateResponse=false",
        headers={"hibp-api-key": key, "User-Agent": "Harmony-Sentinel"},
    )
    try:
        with urllib.request.urlopen(request, timeout=12) as response:
            if response.status == 404:
                return {"checked": True, "breaches": [], "email": email}
            rows = json.loads(response.read().decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        return {"checked": False, "reason": f"Lookup failed: {exc}", "breaches": []}

    return {
        "checked": True,
        "email": email,
        "breaches": [
            {"name": row.get("Name"), "date": row.get("BreachDate"),
             "count": row.get("PwnCount"),
             "data": (row.get("DataClasses") or [])[:8]}
            for row in rows
        ],
    }


# --------------------------------------------------------------------------
# 3. Attempts against this machine
# --------------------------------------------------------------------------

def local_attempts(limit: int = 50) -> List[Dict[str, Any]]:
    """Fortress's own log. The only attack evidence that is actually about him."""
    from ..security import hardening

    rows = hardening.recent_threats(limit)
    return [
        {
            "at": row.get("at", ""),
            "kind": row.get("kind", "request"),
            "client": row.get("client", "unknown"),
            "detail": row.get("detail", ""),
            "blocked": bool(row.get("blocked")),
        }
        for row in rows
    ]


def local_summary() -> Dict[str, Any]:
    rows = local_attempts(200)
    blocked = [r for r in rows if r["blocked"]]
    return {
        "total": len(rows),
        "blocked": len(blocked),
        "recent": rows[:5],
    }


# --------------------------------------------------------------------------
# 4. A link, before he clicks it
# --------------------------------------------------------------------------

_SUSPICIOUS_TLDS = {
    "zip", "mov", "top", "xyz", "click", "link", "work", "gq", "tk", "ml",
    "cf", "buzz", "rest", "fit", "cam", "surf", "monster",
}

_IMPERSONATED = {
    "google", "apple", "microsoft", "paypal", "amazon", "netflix", "facebook",
    "instagram", "whatsapp", "binance", "easypaisa", "jazzcash", "hbl",
    "meezan", "ubl", "statebank", "nadra", "fbr",
}

_PHISH_WORDS = (
    "verify", "login", "secure", "update", "confirm", "account", "wallet",
    "recovery", "unlock", "billing", "invoice", "prize", "winner", "free",
)


def inspect_link(url: str) -> Dict[str, Any]:
    """
    Judge a URL without opening it.

    Local heuristics only. Nothing is fetched, so a hostile server never learns
    that he asked, and he gets an answer even offline.
    """
    url = (url or "").strip()
    if not url:
        return {"ok": False, "reason": "No link given.", "score": 0, "flags": []}

    if not re.match(r"^[a-z][a-z0-9+.-]*://", url, re.I):
        url = "http://" + url

    try:
        parsed = urlparse(url)
    except ValueError:
        return {"ok": False, "reason": "That is not a URL.", "score": 0, "flags": []}

    host = (parsed.hostname or "").lower()
    flags: List[str] = []
    score = 0

    if parsed.scheme == "http":
        flags.append("Not encrypted (http, no padlock)")
        score += 20

    if re.match(r"^\d+\.\d+\.\d+\.\d+$", host):
        flags.append("Raw IP address instead of a name")
        score += 25

    labels = host.split(".")
    tld = labels[-1] if labels else ""
    if tld in _SUSPICIOUS_TLDS:
        flags.append(f"'.{tld}' domains are heavily used for scams")
        score += 25

    if host.count("-") >= 3:
        flags.append("Unusually many hyphens in the name")
        score += 10

    if len(host) > 40:
        flags.append("Very long domain name")
        score += 10

    for brand in _IMPERSONATED:
        if brand in host and not host.endswith(f"{brand}.com"):
            flags.append(f"Uses the name '{brand}' but is not its real site")
            score += 30
            break

    path_words = [w for w in _PHISH_WORDS if w in (parsed.path + parsed.query).lower()]
    if path_words:
        flags.append("Uses pressure words: " + ", ".join(path_words[:3]))
        score += 10 * min(2, len(path_words))

    if "@" in (parsed.netloc or ""):
        flags.append("Hides the real destination behind an @ sign")
        score += 35

    score = min(100, score)
    if score >= 60:
        verdict = "Do not open this."
    elif score >= 30:
        verdict = "Be careful. Open it only if you were expecting it."
    else:
        verdict = "Nothing obviously wrong with it."

    return {
        "ok": True,
        "url": url,
        "host": host,
        "score": score,
        "verdict": verdict,
        "flags": flags,
        "note": "Local checks only. I did not open it, so the site learned nothing.",
    }


# --------------------------------------------------------------------------
# The honest answer
# --------------------------------------------------------------------------

CAPABILITY = {
    "predict_attack": False,
    "detect_after_the_fact": True,
    "reason": (
        "Attacks do not announce themselves in advance, so no one can warn you "
        "before one starts. What is real: CISA's list of vulnerabilities being "
        "exploited in the wild right now, breach checks against your email, "
        "Fortress's log of attempts against this Mac, and a local check of any "
        "link before you click it."
    ),
}


def capability_note() -> str:
    return (
        "I can't warn you before a cyber attack starts, because attacks don't "
        "announce themselves. What I can do is tell you when a vulnerability in "
        "software you run is being exploited in the wild right now, whether your "
        "email shows up in a breach, what has tried to get into this Mac, and "
        "whether a link is safe before you click it."
    )
