"""
Web search skill.

Uses Serper.dev when a key is present (best quality), otherwise falls back to
DuckDuckGo's HTML endpoint so Harmony works with no paid API.
"""

from __future__ import annotations

import os
from typing import Any, List

import httpx
from bs4 import BeautifulSoup

# lxml is faster but does not install cleanly everywhere, notably on Termux.
# Falling back to the stdlib parser keeps web reading working on the phone
# instead of raising FeatureNotFound at the first page.
def _soup(html: str) -> BeautifulSoup:
    try:
        return BeautifulSoup(html, "lxml")
    except Exception:  # noqa: BLE001
        return BeautifulSoup(html, "html.parser")

from .base import Risk, Skill, SkillResult, SkillSpec

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


class GoogleSearchSkill(Skill):
    spec = SkillSpec(
        name="google_search",
        description="Search the web and return the top results with links.",
        risk=Risk.LOW,
        examples=["search for the latest MacBook specs"],
    )

    def _serper(self, query: str, limit: int) -> List[dict]:
        key = os.getenv("SERPER_API_KEY", "").strip()
        if not key:
            return []
        resp = httpx.post(
            "https://google.serper.dev/search",
            headers={"X-API-KEY": key, "Content-Type": "application/json"},
            json={"q": query, "num": limit},
            timeout=20.0,
        )
        resp.raise_for_status()
        data = resp.json()
        out = []
        for item in data.get("organic", [])[:limit]:
            out.append(
                {
                    "title": item.get("title", ""),
                    "link": item.get("link", ""),
                    "snippet": item.get("snippet", ""),
                }
            )
        return out

    def _duckduckgo(self, query: str, limit: int) -> List[dict]:
        resp = httpx.post(
            "https://html.duckduckgo.com/html/",
            headers={"User-Agent": USER_AGENT},
            data={"q": query},
            timeout=20.0,
            follow_redirects=True,
        )
        resp.raise_for_status()
        soup = _soup(resp.text)
        out = []
        for result in soup.select(".result")[:limit]:
            title_el = result.select_one(".result__a")
            snippet_el = result.select_one(".result__snippet")
            if not title_el:
                continue
            href = title_el.get("href", "")
            # DuckDuckGo wraps links; unwrap when possible
            if "uddg=" in href:
                from urllib.parse import parse_qs, unquote, urlparse

                qs = parse_qs(urlparse(href).query)
                href = unquote(qs.get("uddg", [href])[0])
            out.append(
                {
                    "title": title_el.get_text(strip=True),
                    "link": href,
                    "snippet": snippet_el.get_text(strip=True) if snippet_el else "",
                }
            )
        return out

    def run(self, query: str = "", limit: int = 5, **_: Any) -> SkillResult:
        query = (query or "").strip()
        if not query:
            return SkillResult(False, "I need something to search for, Boss.")

        try:
            results = self._serper(query, limit) or self._duckduckgo(query, limit)
        except Exception as exc:  # network, parsing, rate limit
            return SkillResult(False, f"Search failed, Boss: {exc}")

        if not results:
            return SkillResult(
                False, f"I found nothing useful for '{query}', Boss."
            )

        spoken_parts = []
        for i, r in enumerate(results, 1):
            spoken_parts.append(f"{i}. {r['title']}")
            if r["snippet"]:
                spoken_parts.append(r["snippet"][:180])

        spoken = f"Top results for {query}. " + " ".join(spoken_parts[:6])

        return SkillResult(
            True,
            f"Found {len(results)} results for '{query}'.",
            data={"query": query, "results": results},
            spoken=spoken,
        )
