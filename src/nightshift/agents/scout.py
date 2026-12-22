"""ScoutAgent: Scans SonarQube & prioritizes safe overnight remediation work."""

from __future__ import annotations

from omega_client import traced
from nightshift.config import NightShiftConfig
from nightshift.integrations.sonarqube import SonarQubeClient
from nightshift.models import SEVERITY_RANK, QualityMetrics, SonarIssue


class ScoutAgent:
    """Discovers and prioritizes open SonarQube issues for overnight fixing."""

    def __init__(self, config: NightShiftConfig, sonar: SonarQubeClient) -> None:
        self.config = config
        self.sonar = sonar

    @traced
    def scan(self) -> tuple[QualityMetrics, list[SonarIssue]]:
        """Fetch baseline project metrics and prioritized open issues."""
        baseline = self.sonar.fetch_metrics()
        raw_issues = self.sonar.fetch_open_issues(limit=max(self.config.max_issues * 2, 20))
        prioritized = sorted(
            raw_issues,
            key=lambda item: (SEVERITY_RANK.get(item.severity, 99), item.effort_minutes),
        )
        return baseline, prioritized[: self.config.max_issues]
