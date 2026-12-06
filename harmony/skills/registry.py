"""
Skill registry.

Central place Harmony looks up what she can do, whether a skill is enabled in
config, and what its risk level is.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from .. import config
from .abilities import AbilitiesSkill
from .automations import AutomationsSkill
from .packs import PacksSkill
from .phone import PhoneSkill
from .vault import VaultSkill
from .apps import AppsSkill
from .camera import CameraSkill
from .harmony import HarmonySkill
from .sentinel import SentinelSkill
from .atlas import AtlasSkill
from .scholar import ScholarSkill
from .base import Risk, Skill
from .downloader import DownloadSkill
from .files import FilesSkill
from .google_search import GoogleSearchSkill
from .system import SystemSkill
from .terminal import TerminalSkill
from .web_reader import WebReaderSkill


class SkillRegistry:
    def __init__(self) -> None:
        self._skills: Dict[str, Skill] = {
            "google_search": GoogleSearchSkill(),
            "web_reader": WebReaderSkill(),
            "downloader": DownloadSkill(),
            "terminal": TerminalSkill(),
            "system": SystemSkill(),
            "files": FilesSkill(),
            "atlas": AtlasSkill(),
            "scholar": ScholarSkill(),
            "apps": AppsSkill(),
            "camera": CameraSkill(),
            "harmony": HarmonySkill(),
            "sentinel": SentinelSkill(),
            "abilities": AbilitiesSkill(),
            "automations": AutomationsSkill(),
            "vault": VaultSkill(),
            "packs": PacksSkill(),
            "phone": PhoneSkill(),
        }

    def get(self, name: str) -> Optional[Skill]:
        return self._skills.get(name)

    def all(self) -> Dict[str, Skill]:
        return dict(self._skills)

    def enabled(self) -> Dict[str, Skill]:
        enabled_flags = config.get("skills", {}) or {}
        return {
            name: skill
            for name, skill in self._skills.items()
            if enabled_flags.get(name, True)
        }

    def is_enabled(self, name: str) -> bool:
        enabled_flags = config.get("skills", {}) or {}
        return bool(enabled_flags.get(name, True)) and name in self._skills

    def risk_of(self, name: str) -> Risk:
        skill = self._skills.get(name)
        return skill.risk if skill else Risk.HIGH

    def describe(self) -> List[dict]:
        return [
            {
                "name": skill.name,
                "description": skill.spec.description,
                "risk": skill.risk.value,
                "enabled": self.is_enabled(skill.name),
                "examples": skill.spec.examples,
            }
            for skill in self._skills.values()
        ]


registry = SkillRegistry()
