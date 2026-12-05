"""
Harmony's language model connection.

Harmony can write code without this module, but she writes *much* better code
with it. Two providers are supported and either can be switched on from the
dashboard or the .env file:

    OPENAI_API_KEY=...
    ANTHROPIC_API_KEY=...

If no key is present, Harmony falls back to her built-in generator: templates,
patterns and a deterministic scaffold. She never pretends a fallback answer is
a model answer.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import httpx

from .. import config

OPENAI_URL = "https://api.openai.com/v1/chat/completions"
ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"


@dataclass
class Completion:
    ok: bool
    text: str
    provider: str
    model: str
    error: str = ""
    usage: Optional[Dict[str, Any]] = None


def _openai_key() -> str:
    return os.getenv("OPENAI_API_KEY", "").strip()


def _anthropic_key() -> str:
    return os.getenv("ANTHROPIC_API_KEY", "").strip()


def available() -> Dict[str, Any]:
    """What Harmony can reach right now."""
    configured = config.get("llm_provider", "none")
    return {
        "configured_provider": configured,
        "openai_key": bool(_openai_key()),
        "anthropic_key": bool(_anthropic_key()),
        "usable": bool(_openai_key() or _anthropic_key()),
        "model": config.get("llm_model", "gpt-4o-mini"),
    }


def _pick_provider() -> str:
    configured = (config.get("llm_provider") or "none").lower()
    if configured == "openai" and _openai_key():
        return "openai"
    if configured == "anthropic" and _anthropic_key():
        return "anthropic"
    if _openai_key():
        return "openai"
    if _anthropic_key():
        return "anthropic"
    return "none"


def complete(
    system: str,
    prompt: str,
    temperature: float = 0.2,
    max_tokens: int = 4000,
) -> Completion:
    """One round trip to the model. Never raises."""
    provider = _pick_provider()

    if provider == "none":
        return Completion(
            ok=False,
            text="",
            provider="none",
            model="",
            error="No model key configured. Harmony will use her built-in generator.",
        )

    try:
        if provider == "openai":
            return _openai(system, prompt, temperature, max_tokens)
        return _anthropic(system, prompt, temperature, max_tokens)
    except httpx.TimeoutException:
        return Completion(False, "", provider, "", "The model took too long to answer.")
    except Exception as exc:  # network, auth, parsing
        return Completion(False, "", provider, "", f"{type(exc).__name__}: {exc}")


def _openai(system: str, prompt: str, temperature: float, max_tokens: int) -> Completion:
    model = config.get("llm_model", "gpt-4o-mini")
    payload = {
        "model": model,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
    }
    with httpx.Client(timeout=120.0) as client:
        response = client.post(
            OPENAI_URL,
            headers={
                "Authorization": f"Bearer {_openai_key()}",
                "Content-Type": "application/json",
            },
            json=payload,
        )
    data = response.json()
    if response.status_code >= 400:
        message = ""
        if isinstance(data, dict):
            message = (data.get("error") or {}).get("message", "")
        return Completion(False, "", "openai", model, message or f"HTTP {response.status_code}")

    text = (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
    return Completion(True, text, "openai", model, usage=data.get("usage"))


def _anthropic(system: str, prompt: str, temperature: float, max_tokens: int) -> Completion:
    model = config.get("llm_model") or "claude-3-5-sonnet-latest"
    if model.startswith("gpt"):
        model = "claude-3-5-sonnet-latest"
    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "system": system,
        "messages": [{"role": "user", "content": prompt}],
    }
    with httpx.Client(timeout=120.0) as client:
        response = client.post(
            ANTHROPIC_URL,
            headers={
                "x-api-key": _anthropic_key(),
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
            },
            json=payload,
        )
    data = response.json()
    if response.status_code >= 400:
        message = ""
        if isinstance(data, dict):
            message = (data.get("error") or {}).get("message", "")
        return Completion(False, "", "anthropic", model, message or f"HTTP {response.status_code}")

    blocks: List[Dict[str, Any]] = data.get("content") or []
    text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
    return Completion(True, text, "anthropic", model, usage=data.get("usage"))


def extract_json(text: str) -> Optional[Any]:
    """
    Pull JSON out of a model reply.

    Models like to wrap JSON in prose or fences, so try the obvious shapes in
    order and give up quietly if none parse.
    """
    if not text:
        return None

    candidates = [text.strip()]

    if "```" in text:
        parts = text.split("```")
        for part in parts:
            cleaned = part.strip()
            if cleaned.startswith("json"):
                cleaned = cleaned[4:].strip()
            candidates.append(cleaned)

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        candidates.append(text[start : end + 1])

    start = text.find("[")
    end = text.rfind("]")
    if start != -1 and end > start:
        candidates.append(text[start : end + 1])

    for candidate in candidates:
        try:
            return json.loads(candidate)
        except (json.JSONDecodeError, TypeError):
            continue
    return None
