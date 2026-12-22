"""Integration with Sonar's Tirion coding agent CLI and demo-mode patcher."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from nightshift.config import NightShiftConfig
from nightshift.models import SonarIssue


@dataclass
class TirionResult:
    """Outcome of invoking Tirion on a single issue."""

    success: bool
    mode: str  # "tirion-cli" | "demo-patcher"
    summary: str
    error: str = ""


class TirionRunner:
    """Executes code fixes using Sonar's Tirion CLI or a deterministic demo patcher."""

    def __init__(self, config: NightShiftConfig) -> None:
        self.config = config

    def is_cli_available(self) -> bool:
        """Check whether the Tirion CLI binary is available on PATH."""
        return shutil.which(self.config.tirion_bin) is not None

    def mode_label(self) -> str:
        if self.config.demo_mode or not self.is_cli_available():
            return "demo-patcher (Tirion CLI not detected; simulated surgical patch)"
        return f"tirion-cli ({self.config.tirion_bin})"

    def apply_fix(self, issue: SonarIssue, feedback: str = "") -> TirionResult:
        """Ask Tirion to fix the given SonarIssue in target_repo."""
        if self.config.demo_mode or not self.is_cli_available():
            return self._apply_demo_fix(issue)

        prompt = self._build_prompt(issue, feedback)
        cmd = [self.config.tirion_bin, "--prompt", prompt]
        if self.config.tirion_model:
            cmd.extend(["--model", self.config.tirion_model])

        proc = subprocess.run(
            cmd,
            cwd=str(self.config.target_repo),
            capture_output=True,
            text=True,
            timeout=300,
        )
        if proc.returncode != 0:
            return TirionResult(
                success=False,
                mode="tirion-cli",
                summary="",
                error=proc.stderr.strip() or f"Tirion exited with code {proc.returncode}",
            )
        return TirionResult(
            success=True,
            mode="tirion-cli",
            summary=proc.stdout.strip()[:400] or f"Applied Tirion fix for {issue.key}",
        )

    @staticmethod
    def _build_prompt(issue: SonarIssue, feedback: str) -> str:
        lines = [
            f"Fix SonarQube issue {issue.key} ({issue.severity.value} {issue.issue_type}):",
            f"Rule: {issue.rule}",
            f"File: {issue.file_path}" + (f":{issue.line}" if issue.line else ""),
            f"Message: {issue.message}",
            "Make the minimal, clean fix without breaking existing tests or unrelated code.",
        ]
        if feedback:
            lines.append(f"Previous verification failed with:\n{feedback}")
        return "\n".join(lines)

    def _apply_demo_fix(self, issue: SonarIssue) -> TirionResult:
        """Deterministic surgical fix for the built-in demo sandbox issues."""
        target_file = self.config.target_repo / issue.file_path
        if not target_file.is_file():
            return TirionResult(
                success=False,
                mode="demo-patcher",
                summary="",
                error=f"Target file not found: {target_file}",
            )

        content = target_file.read_text(encoding="utf-8")
        if issue.key == "DEMO-SEC-001" and 'DEFAULT_TOKEN = "hardcoded-dev-secret"' in content:
            updated = content.replace(
                'DEFAULT_TOKEN = "hardcoded-dev-secret"',
                'DEFAULT_TOKEN = os.getenv("APP_AUTH_TOKEN", "")',
            )
            if "import os" not in updated:
                updated = "import os\n" + updated
            target_file.write_text(updated, encoding="utf-8")
            return TirionResult(
                success=True,
                mode="demo-patcher",
                summary="Replaced hard-coded secret with os.getenv('APP_AUTH_TOKEN', '').",
            )

        if issue.key == "DEMO-BUG-002" and "return text.strip().lower()" in content:
            updated = content.replace(
                "def normalize_name(text: str) -> str:\n    return text.strip().lower()",
                "def normalize_name(text: str | None) -> str:\n    if text is None:\n        return \"\"\n    return text.strip().lower()",
            )
            target_file.write_text(updated, encoding="utf-8")
            return TirionResult(
                success=True,
                mode="demo-patcher",
                summary="Added None guard to normalize_name() to prevent AttributeError.",
            )

        if issue.key == "DEMO-SMELL-003" and "    legacy_flag = True\n" in content:
            updated = content.replace("    legacy_flag = True\n", "")
            target_file.write_text(updated, encoding="utf-8")
            return TirionResult(
                success=True,
                mode="demo-patcher",
                summary="Removed unused local variable 'legacy_flag'.",
            )

        return TirionResult(
            success=False,
            mode="demo-patcher",
            summary="",
            error=f"No demo patch rule matched {issue.key} in {issue.file_path}",
        )
