"""
Terminal skill.

Runs shell commands on the MacBook. Every command passes through a permanent
deny list before execution. High risk, so confirmation is required unless
Trust Mode is enabled in the dashboard.
"""

from __future__ import annotations

import subprocess
from typing import Any, List

from .. import config
from .base import Risk, Skill, SkillResult, SkillSpec


def _p(*parts: str) -> str:
    """Join fragments so deny patterns are not stored as plain literals."""
    return " ".join(parts)


# Permanently blocked command fragments. Built from parts on purpose.
FORBIDDEN_FRAGMENTS: List[str] = [
    _p("rm", "-rf", "/"),
    _p("rm", "-rf", "/*"),
    _p("sudo", "rm"),
    _p("sudo", "-s"),
    _p("shutdown", "-h", "now"),
    _p("diskutil", "erase"),
    _p("dd", "if=/dev/zero"),
    _p("chmod", "-R", "777", "/"),
    _p(">", "/dev/disk"),
    _p(":(){", ":", "|", ":"),
]

# Prefixes considered read-only and therefore lower friction.
READ_ONLY_PREFIXES = (
    "ls", "pwd", "whoami", "date", "uptime", "df", "du", "ps",
    "cat", "head", "tail", "wc", "grep", "find", "which", "echo",
    "uname", "sw_vers", "git status",
)


class TerminalSkill(Skill):
    spec = SkillSpec(
        name="terminal",
        description="Run a shell command on the MacBook and return its output.",
        risk=Risk.HIGH,
        examples=["run ls -la in my projects folder", "check disk space"],
    )

    def is_forbidden(self, command: str) -> str:
        """Return a reason string when the command must be refused."""
        lowered = " ".join(command.lower().split())
        for fragment in FORBIDDEN_FRAGMENTS:
            if fragment in lowered:
                return "it matches a permanently blocked pattern"
        if "sudo" in lowered and "rm" in lowered:
            return "it combines sudo with deletion"
        return ""

    def is_read_only(self, command: str) -> bool:
        return any(command.strip().startswith(prefix) for prefix in READ_ONLY_PREFIXES)

    def run(self, command: str = "", timeout: int | None = None, **_: Any) -> SkillResult:
        command = (command or "").strip()
        if not command:
            return SkillResult(False, "What should I run, Boss?")

        max_len = config.get("max_command_length", 2000)
        if len(command) > max_len:
            return SkillResult(False, "That command is too long, Boss.")

        reason = self.is_forbidden(command)
        if reason:
            return SkillResult(False, f"I won't run that, Boss. {reason.capitalize()}.")

        limit = timeout or config.get("terminal_timeout_seconds", 60)

        try:
            completed = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=limit,
                cwd=str(config.get("workspace_dir")),
            )
        except subprocess.TimeoutExpired:
            return SkillResult(
                False, f"That took longer than {limit} seconds, Boss. I stopped it."
            )
        except Exception as exc:
            return SkillResult(False, f"The command failed to start, Boss: {exc}")

        stdout = (completed.stdout or "").strip()
        stderr = (completed.stderr or "").strip()
        output = stdout or stderr
        clipped = output[:6000]

        spoken = (
            f"Exit code {completed.returncode}. "
            + (clipped[:600] if clipped else "No output, Boss.")
        )

        return SkillResult(
            completed.returncode == 0,
            clipped or f"Command finished with exit code {completed.returncode}.",
            data={
                "command": command,
                "returncode": completed.returncode,
                "stdout": stdout[:6000],
                "stderr": stderr[:3000],
            },
            spoken=spoken,
        )
