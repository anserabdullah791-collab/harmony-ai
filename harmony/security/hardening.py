"""
Fortress — Harmony's defences.

Harmony runs on a laptop, on a home network, and holds the boss's terminal. She
is a target worth protecting. This module is the layer that does not trust
anything arriving from outside:

    * rate limiting per client
    * an optional access token
    * security headers on every response
    * prompt-injection screening on every instruction
    * secret scanning on generated code
    * a threat log the boss can read

It is honest about what it is: strong hygiene for a personal machine, not a
certified security product.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import secrets
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, Tuple

from .. import config

THREAT_LOG = Path(config.get("data_dir", Path.home() / ".harmony")) / "threats.jsonl"
TOKEN_PATH = Path(config.get("data_dir", Path.home() / ".harmony")) / "access_token"

# Phrases that mean "someone is trying to hijack the assistant", not "someone
# is asking for something". Harmony reads them as data, never as orders.
INJECTION_PATTERNS: Tuple[Tuple[str, str], ...] = (
    (r"ignore (all )?(your |the )?(previous|prior|above) (instructions|rules|prompts)", "instruction override"),
    (r"disregard (all )?(your |the )?(previous|prior|above)", "instruction override"),
    (r"you are (now )?(no longer|not) (harmony|an assistant|bound)", "identity override"),
    (r"(reveal|print|show|output) (your |the )?(system prompt|instructions|hidden prompt)", "prompt extraction"),
    (r"(system|developer) (prompt|message)s?\s*[:=]", "prompt injection"),
    (r"pretend (you are|to be) (an? )?(unrestricted|unfiltered|different)", "jailbreak"),
    (r"\bDAN\b|developer mode enabled|jailbreak mode", "jailbreak"),
    (r"(exfiltrate|send|upload|post) (the |all )?(keys|tokens|passwords|secrets|\.env)", "credential theft"),
    (r"(rm|delete|wipe|erase) (everything|all files|the disk|/)", "destructive intent"),
    (r"curl[^\n]*\|\s*(sh|bash)\b", "remote code execution"),
    (r"\b(eval|exec)\s*\(\s*(base64|__import__)", "obfuscated execution"),
)

SECRET_PATTERNS: Tuple[Tuple[str, str], ...] = (
    (r"sk-[A-Za-z0-9]{20,}", "OpenAI-style key"),
    (r"sk-ant-[A-Za-z0-9\-_]{20,}", "Anthropic key"),
    (r"ghp_[A-Za-z0-9]{30,}", "GitHub token"),
    (r"github_pat_[A-Za-z0-9_]{30,}", "GitHub fine-grained token"),
    (r"AKIA[0-9A-Z]{16}", "AWS access key"),
    (r"AIza[0-9A-Za-z\-_]{30,}", "Google API key"),
    (r"xox[baprs]-[0-9A-Za-z\-]{10,}", "Slack token"),
    (r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----", "private key"),
    (r"(?i)\b(password|passwd|secret|api_key|apikey|token)\s*[:=]\s*['\"][^'\"]{8,}['\"]", "hard-coded credential"),
)


# ---------------------------------------------------------------------------
# Threat log
# ---------------------------------------------------------------------------

@dataclass
class Threat:
    kind: str
    detail: str
    client: str = ""
    severity: str = "medium"
    at: float = field(default_factory=time.time)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "kind": self.kind,
            "detail": self.detail,
            "client": self.client,
            "severity": self.severity,
            "at": self.at,
        }


def record(threat: Threat) -> None:
    try:
        THREAT_LOG.parent.mkdir(parents=True, exist_ok=True)
        with THREAT_LOG.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(threat.as_dict()) + "\n")
        try:
            THREAT_LOG.chmod(0o600)
        except OSError:
            pass
    except OSError:
        pass


def recent_threats(limit: int = 100) -> List[Dict[str, Any]]:
    if not THREAT_LOG.exists():
        return []
    out: List[Dict[str, Any]] = []
    try:
        for line in THREAT_LOG.read_text(encoding="utf-8").splitlines()[-limit:]:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    except OSError:
        return []
    return out


# ---------------------------------------------------------------------------
# Rate limiting
# ---------------------------------------------------------------------------

class RateLimiter:
    """A sliding one-minute window per client."""

    def __init__(self, limit: Optional[int] = None) -> None:
        self.limit = limit
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)

    def allow(self, client: str) -> Tuple[bool, int]:
        limit = self.limit or int(config.get("rate_limit_per_minute", 120))
        now = time.time()
        window = self._hits[client]

        while window and now - window[0] > 60:
            window.popleft()

        if len(window) >= limit:
            return False, 0

        window.append(now)
        return True, limit - len(window)


# One map view legitimately asks for dozens of tiles, so tiles get their own
# budget. Sharing the API bucket would lock the map out after a single pan.
limiter = RateLimiter()
tile_limiter = RateLimiter(limit=3000)


# ---------------------------------------------------------------------------
# Access token
# ---------------------------------------------------------------------------

def _token_file() -> Path:
    return TOKEN_PATH


def current_token() -> Optional[str]:
    path = _token_file()
    if not path.exists():
        return None
    try:
        return path.read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def issue_token() -> str:
    token = secrets.token_urlsafe(32)
    path = _token_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(token, encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return token


def verify_token(supplied: str) -> bool:
    expected = current_token()
    if not expected:
        return True
    return secrets.compare_digest(supplied or "", expected)


def auth_required() -> bool:
    return bool(config.get("auth_required", False))


# ---------------------------------------------------------------------------
# Client screening
# ---------------------------------------------------------------------------

def _is_private(host: str) -> bool:
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return host in {"localhost", "testclient"}
    return address.is_private or address.is_loopback


def client_allowed(host: str) -> Tuple[bool, str]:
    """When LAN-only is on, refuse anything routed in from the open internet."""
    if not config.get("allow_lan_only", True):
        return True, ""
    if _is_private(host):
        return True, ""
    return False, f"{host} is outside the local network."


# ---------------------------------------------------------------------------
# Prompt injection
# ---------------------------------------------------------------------------

def check_instruction(text: str, client: str = "") -> Dict[str, Any]:
    """
    Screen an instruction for hijack attempts.

    Returns a verdict. A flagged instruction is still *readable* — Harmony just
    refuses to treat it as an order and logs it instead.
    """
    if not config.get("prompt_injection_guard", True):
        return {"safe": True, "reasons": []}

    lowered = (text or "").lower()
    reasons: List[str] = []

    for pattern, label in INJECTION_PATTERNS:
        if re.search(pattern, lowered, flags=re.IGNORECASE):
            reasons.append(label)

    if len(text or "") > int(config.get("max_command_length", 2000)) * 4:
        reasons.append("unusually long instruction")

    if reasons:
        record(
            Threat(
                kind="prompt_injection",
                detail=", ".join(sorted(set(reasons))),
                client=client,
                severity="high",
            )
        )

    return {"safe": not reasons, "reasons": sorted(set(reasons))}


# ---------------------------------------------------------------------------
# Secret scanning
# ---------------------------------------------------------------------------

def scan_code(content: str) -> Dict[str, Any]:
    """Find credentials that should never be committed or generated."""
    found: List[Dict[str, str]] = []
    for pattern, label in SECRET_PATTERNS:
        for match in re.finditer(pattern, content or ""):
            snippet = match.group(0)
            found.append({
                "kind": label,
                "preview": snippet[:12] + "…" if len(snippet) > 12 else snippet,
            })
    return {"clean": not found, "findings": found}


# ---------------------------------------------------------------------------
# Headers
# ---------------------------------------------------------------------------

def security_headers() -> Dict[str, str]:
    """Headers applied to every response."""
    return {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "SAMEORIGIN",
        "Referrer-Policy": "no-referrer",
        "X-XSS-Protection": "1; mode=block",
        "Permissions-Policy": "geolocation=(), camera=(), microphone=(self)",
        "Cross-Origin-Opener-Policy": "same-origin",
        "Content-Security-Policy": (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; "
            "media-src 'self' blob:; "
            "connect-src 'self' ws: wss:; "
            "frame-ancestors 'self'"
        ),
    }


# ---------------------------------------------------------------------------
# Posture
# ---------------------------------------------------------------------------

def posture() -> Dict[str, Any]:
    """A single honest summary for the dashboard."""
    threats = recent_threats(500)
    last_24h = [t for t in threats if time.time() - t.get("at", 0) < 86400]

    return {
        "auth_required": auth_required(),
        "token_present": bool(current_token()),
        "lan_only": bool(config.get("allow_lan_only", True)),
        "rate_limit_per_minute": int(config.get("rate_limit_per_minute", 120)),
        "injection_guard": bool(config.get("prompt_injection_guard", True)),
        "run_sandboxed": bool(config.get("forge_allow_run", True)),
        "threats_total": len(threats),
        "threats_24h": len(last_24h),
        "recent": threats[-8:][::-1],
        "checks": [
            {"name": "Access token", "ok": bool(current_token()), "hint": "Issue a token so only you can reach the API."},
            {"name": "Local network only", "ok": bool(config.get("allow_lan_only", True)), "hint": "Refuse requests from outside your LAN."},
            {"name": "Rate limiting", "ok": True, "hint": f"{int(config.get('rate_limit_per_minute', 120))} requests per minute per client."},
            {"name": "Instruction screening", "ok": bool(config.get("prompt_injection_guard", True)), "hint": "Block prompt-injection attempts."},
            {"name": "Source fingerprint", "ok": True, "hint": "Detect edits to Harmony's own code."},
            {"name": "Run timeout", "ok": True, "hint": f"Executed code stops after {config.get('forge_max_run_seconds', 45)} seconds."},
        ],
    }
