"""BuilderAgent: Applies surgical fixes via Tirion on an isolated git branch."""

from __future__ import annotations

import subprocess
from omega_client import traced
from nightshift.config import NightShiftConfig
from nightshift.integrations.tirion import TirionResult, TirionRunner
from nightshift.models import SonarIssue


class BuilderAgent:
    """Manages git branch isolation, Tirion invocation, and atomic commits."""

    def __init__(self, config: NightShiftConfig, tirion: TirionRunner) -> None:
        self.config = config
        self.tirion = tirion

    def _git(self, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", *args],
            cwd=str(self.config.target_repo),
            capture_output=True,
            text=True,
            check=check,
        )

    @traced
    def prepare_branch(self, branch_name: str) -> None:
        """Create or switch to the overnight working branch."""
        existing = self._git("branch", "--list", branch_name, check=False).stdout.strip()
        if existing:
            self._git("checkout", branch_name)
        else:
            self._git("checkout", "-b", branch_name)

    @traced
    def apply_fix(self, issue: SonarIssue, feedback: str = "") -> TirionResult:
        """Invoke Tirion to patch the issue in the working tree."""
        return self.tirion.apply_fix(issue, feedback=feedback)

    @traced
    def commit_fix(self, issue: SonarIssue) -> tuple[str | None, str]:
        """Stage and commit verified changes for this issue, returning (sha, diff_summary)."""
        diff_stat = self._git("diff", "--stat", check=False).stdout.strip()
        self._git("add", "-A")
        status = self._git("status", "--porcelain", check=False).stdout.strip()
        if not status:
            return None, "No file changes detected."

        msg = f"nightshift({issue.key}): fix {issue.severity.value.lower()} {issue.issue_type.lower()}"
        self._git("commit", "-m", msg)
        sha = self._git("rev-parse", "--short", "HEAD").stdout.strip()
        return sha, diff_stat or f"Committed {sha}"

    @traced
    def rollback_uncommitted(self) -> None:
        """Discard uncommitted changes if Guardian rejects the fix."""
        self._git("checkout", "--", ".", check=False)
