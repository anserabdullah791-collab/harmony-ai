"""
File download skill.

Downloads are confined to the configured download directory. Harmony refuses
path traversal and oversized files unless the boss raises the limit.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

import httpx

from .. import config
from .base import Risk, Skill, SkillResult, SkillSpec
from .web_reader import normalise_url


def _safe_filename(name: str, fallback: str) -> str:
    name = unquote(name).strip() or fallback
    name = name.replace("/", "_").replace("\\", "_")
    name = re.sub(r"[^\w.\- ()\[\]]", "_", name)
    name = name.strip(". ") or fallback
    return name[:180]


class DownloadSkill(Skill):
    spec = SkillSpec(
        name="downloader",
        description="Download a file from a URL into the Harmony downloads folder.",
        risk=Risk.MEDIUM,
        examples=["download this file for me", "grab that PDF"],
    )

    def run(
        self,
        url: str = "",
        filename: str = "",
        max_mb: int = 250,
        **_: Any,
    ) -> SkillResult:
        url = normalise_url(url)
        if not url:
            return SkillResult(False, "Give me the link to download, Boss.")

        download_dir = Path(config.get("download_dir")).expanduser().resolve()
        download_dir.mkdir(parents=True, exist_ok=True)

        guess = os.path.basename(urlparse(url).path) or "harmony_download"
        target_name = _safe_filename(filename or guess, "harmony_download")
        target = (download_dir / target_name).resolve()

        # Containment check: never write outside the download folder.
        if target.parent != download_dir:
            return SkillResult(False, "That path is outside my download folder, Boss.")

        limit = min(max_mb, 2048) * 1024 * 1024

        try:
            with httpx.stream(
                "GET",
                url,
                headers={"User-Agent": "HarmonyAI/1.0"},
                timeout=60.0,
                follow_redirects=True,
            ) as resp:
                if resp.status_code >= 400:
                    return SkillResult(
                        False, f"The server returned {resp.status_code}, Boss."
                    )

                declared = int(resp.headers.get("content-length") or 0)
                if declared and declared > limit:
                    return SkillResult(
                        False,
                        f"That file is {declared // (1024 * 1024)} MB, bigger than my limit, Boss.",
                    )

                written = 0
                with open(target, "wb") as handle:
                    for chunk in resp.iter_bytes(chunk_size=65536):
                        written += len(chunk)
                        if written > limit:
                            handle.close()
                            target.unlink(missing_ok=True)
                            return SkillResult(
                                False, "That file got too big, Boss. I stopped."
                            )
                        handle.write(chunk)

        except Exception as exc:
            target.unlink(missing_ok=True)
            return SkillResult(False, f"Download failed, Boss: {exc}")

        size_mb = round(written / (1024 * 1024), 2)
        return SkillResult(
            True,
            f"Downloaded {target_name} ({size_mb} MB).",
            data={"path": str(target), "bytes": written, "size_mb": size_mb},
            spoken=f"Done, Boss. {target_name} is in your Downloads folder, {size_mb} megabytes.",
        )
