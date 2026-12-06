"""
Website reader skill.

Fetches a page and returns readable text. Also lists links so the boss can
navigate deeper by voice.
"""

from __future__ import annotations

from typing import Any, List
from urllib.parse import urljoin, urlparse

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

MAX_CHARS = 12000


def normalise_url(raw: str) -> str:
    raw = (raw or "").strip()
    if not raw:
        return ""
    if not raw.startswith(("http://", "https://")):
        raw = "https://" + raw
    return raw


class WebReaderSkill(Skill):
    spec = SkillSpec(
        name="web_reader",
        description="Open a URL and read its main text content back.",
        risk=Risk.LOW,
        examples=["read apple.com", "open that link and tell me what it says"],
    )

    def run(self, url: str = "", max_chars: int = MAX_CHARS, **_: Any) -> SkillResult:
        url = normalise_url(url)
        if not url:
            return SkillResult(False, "Which website, Boss?")

        try:
            resp = httpx.get(
                url,
                headers={"User-Agent": USER_AGENT},
                timeout=25.0,
                follow_redirects=True,
            )
        except Exception as exc:
            return SkillResult(False, f"I couldn't reach that page, Boss: {exc}")

        if resp.status_code >= 400:
            return SkillResult(
                False, f"That page returned {resp.status_code}, Boss."
            )

        soup = _soup(resp.text)

        for tag in soup(["script", "style", "noscript", "svg", "header", "footer", "nav"]):
            tag.decompose()

        title = soup.title.get_text(strip=True) if soup.title else urlparse(url).netloc

        text = " ".join(soup.get_text(" ", strip=True).split())
        truncated = len(text) > max_chars
        text = text[:max_chars]

        links: List[dict] = []
        for a in soup.find_all("a", href=True)[:40]:
            href = urljoin(url, a["href"])
            label = a.get_text(" ", strip=True)
            if label and href.startswith("http"):
                links.append({"label": label[:80], "url": href})

        spoken = f"{title}. {text[:700]}"
        if truncated:
            spoken += " There's more on the page, Boss."

        return SkillResult(
            True,
            f"Read {title} — {len(text)} characters.",
            data={
                "url": str(resp.url),
                "title": title,
                "text": text,
                "truncated": truncated,
                "links": links,
            },
            spoken=spoken,
        )
