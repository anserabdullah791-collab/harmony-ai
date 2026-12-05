"""Base types shared by every Harmony skill."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict


class Risk(str, Enum):
    LOW = "low"        # safe, no confirmation
    MEDIUM = "medium"  # touches files or downloads, confirm by default
    HIGH = "high"      # terminal / system level, confirm by default


@dataclass
class SkillResult:
    ok: bool
    message: str
    data: Dict[str, Any] = field(default_factory=dict)
    spoken: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return {
            "ok": self.ok,
            "message": self.message,
            "spoken": self.spoken or self.message,
            "data": self.data,
        }


@dataclass
class SkillSpec:
    name: str
    description: str
    risk: Risk
    examples: list[str] = field(default_factory=list)


class Skill:
    """Every concrete skill subclasses this."""

    spec: SkillSpec

    @property
    def name(self) -> str:
        return self.spec.name

    @property
    def risk(self) -> Risk:
        return self.spec.risk

    def describe(self) -> str:
        return f"{self.spec.name} ({self.spec.risk.value}): {self.spec.description}"

    def run(self, **kwargs: Any) -> SkillResult:  # pragma: no cover - abstract
        raise NotImplementedError
