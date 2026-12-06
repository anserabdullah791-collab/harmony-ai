"""
Harmony AI — configuration layer.

Settings live in harmony/config.json and are editable from the dashboard.
Nothing here is secret; secrets belong in the project .env file.
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any, Dict

try:  # optional on purpose: this only loads a .env file
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - the phone path
    def load_dotenv(*_args, **_kwargs):
        """Stand-in so a missing python-dotenv cannot stop her starting."""
        return False

BASE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BASE_DIR.parent
CONFIG_PATH = BASE_DIR / "config.json"
DATA_DIR = BASE_DIR / "data"

load_dotenv(PROJECT_DIR / ".env")

DEFAULT_CONFIG: Dict[str, Any] = {
    # Identity -------------------------------------------------------------
    "owner_name": "Abdullah Anser",
    "assistant_name": "Harmony",
    "personality": (
        "Warm, loyal, quick and precise. Speaks like a trusted chief of staff: "
        "friendly but never wasteful with words. Always addresses Abdullah as Boss."
    ),

    # Voice ----------------------------------------------------------------
    "voice_only": True,
    "version": "1.4",
    "voice": "Samantha",
    # Which of the five sounds Harmony speaks with. See harmony/voice/profiles.py
    "voice_sound": "aria",
    "camera_enabled": True,
    "sentinel_enabled": True,
    "sentinel_interval": 60,
    "sentinel_speak_critical": True,
    "watch_radius_km": 500,
    "software_stack": [],
    "owner_email": "",
    "hibp_api_key": "",
    "ais_api_key": "",
    # The language Harmony listens and replies in. See harmony/i18n/languages.py
    "language": "en-US",
    "speech_rate": 175,
    "wake_word": "harmony",
    "require_wake_word": False,
    "listen_timeout_seconds": 8,
    "speak_responses": True,

    # Voice gate -----------------------------------------------------------
    # When a voiceprint is enrolled, Harmony stays locked until she hears the
    # boss's own voice. Nobody else can open her.
    "voice_gate": True,
    "auto_lock_minutes": 15,
    "voiceprint_threshold": None,

    # Safety ---------------------------------------------------------------
    "trust_mode": False,
    "confirm_risky_actions": True,
    "confirmation_window_seconds": 30,
    "max_command_length": 2000,
    "terminal_timeout_seconds": 60,

    # Skills ---------------------------------------------------------------
    "skills": {
        "google_search": True,
        "web_reader": True,
        "downloader": True,
        "terminal": True,
        "system": True,
        "files": True,
        "memory": True,
        "time_weather": True,
    },

    # Paths ----------------------------------------------------------------
    "download_dir": str(Path.home() / "Downloads" / "Harmony"),
    "workspace_dir": str(Path.home() / "HarmonyWorkspace"),

    # Forge — Harmony's development environment ---------------------------
    "forge_dir": str(Path.home() / "HarmonyForge"),
    "forge_max_run_seconds": 45,
    "forge_allow_run": True,
    "forge_auto_check_syntax": True,
    "self_update_enabled": True,
    "self_update_require_tests": True,

    # Atlas — the live map ------------------------------------------------
    # Used when no device has reported a position yet. Change these to your
    # own coordinates, or just open Atlas and press the location button once.
    "home_lat": 31.5521,
    "home_lon": 74.3436,
    "home_name": "Lahore",

    # Fortress — hardening ------------------------------------------------
    "auth_required": False,
    "rate_limit_per_minute": 120,
    "allow_lan_only": True,
    "prompt_injection_guard": True,
    "integrity_check_on_start": True,

    # Model ----------------------------------------------------------------
    "llm_provider": "none",  # none | openai | anthropic
    "llm_model": "gpt-4o-mini",

    # Server ---------------------------------------------------------------
    # 0.0.0.0 lets the phone reach Harmony over Wi-Fi as well as this Mac.
    "host": os.getenv("HARMONY_HOST", "0.0.0.0"),
    "port": int(os.getenv("HARMONY_PORT", "8420")),
    "https": os.getenv("HARMONY_HTTPS", "1") not in ("0", "false", "False"),
    "audit_log_path": str(BASE_DIR / "audit.log"),
    "data_dir": str(DATA_DIR),
}

_lock = threading.RLock()
_cache: Dict[str, Any] | None = None


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    """Merge override into base without losing new default keys."""
    out = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def load_config() -> Dict[str, Any]:
    """Load config from disk, filling in any missing defaults."""
    global _cache
    with _lock:
        if _cache is not None:
            return dict(_cache)

        stored: Dict[str, Any] = {}
        if CONFIG_PATH.exists():
            try:
                stored = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                stored = {}

        merged = _deep_merge(DEFAULT_CONFIG, stored)
        _cache = merged
        return dict(merged)


def save_config(updates: Dict[str, Any]) -> Dict[str, Any]:
    """Merge updates into the current config and persist it."""
    global _cache
    with _lock:
        current = load_config()
        merged = _deep_merge(current, updates)
        CONFIG_PATH.write_text(
            json.dumps(merged, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        _cache = merged
        return dict(merged)


def reset_config() -> Dict[str, Any]:
    """Restore factory defaults."""
    global _cache
    with _lock:
        if CONFIG_PATH.exists():
            CONFIG_PATH.unlink()
        _cache = None
        return load_config()


def get(key: str, default: Any = None) -> Any:
    """Read one config value, supporting dotted keys like 'skills.terminal'."""
    value: Any = load_config()
    for part in key.split("."):
        if isinstance(value, dict) and part in value:
            value = value[part]
        else:
            return default
    return value


def ensure_directories() -> None:
    """Create the folders Harmony writes into."""
    for key in ("download_dir", "workspace_dir", "data_dir"):
        Path(get(key)).expanduser().mkdir(parents=True, exist_ok=True)
