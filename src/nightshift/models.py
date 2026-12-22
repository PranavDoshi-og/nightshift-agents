"""Domain models for NightShift agents, issues, verification, and reporting."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from pydantic import BaseModel, Field


class IssueSeverity(str, Enum):
    """SonarQube issue severity ordered from highest to lowest priority."""

    BLOCKER = "BLOCKER"
    CRITICAL = "CRITICAL"
    MAJOR = "MAJOR"
    MINOR = "MINOR"
    INFO = "INFO"


SEVERITY_RANK: dict[IssueSeverity, int] = {
    IssueSeverity.BLOCKER: 0,
    IssueSeverity.CRITICAL: 1,
    IssueSeverity.MAJOR: 2,
    IssueSeverity.MINOR: 3,
    IssueSeverity.INFO: 4,
}


class SonarIssue(BaseModel):
    """A code quality, bug, or security issue discovered by Scout."""

    key: str
    rule: str
    severity: IssueSeverity
    issue_type: str = "CODE_SMELL"  # BUG, VULNERABILITY, CODE_SMELL
    message: str
    file_path: str
    line: int | None = None
    effort_minutes: int = 10


class FixStatus(str, Enum):
    """Outcome of attempting to fix a single issue."""

    FIXED = "FIXED"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"


class VerificationResult(BaseModel):
    """Result from Guardian's test suite and SonarQube Quality Gate check."""

    tests_passed: bool
    test_summary: str
    quality_gate_status: str = "OK"  # OK, WARN, ERROR, SKIPPED
    details: str = ""


class FixAttempt(BaseModel):
    """Record of Builder + Guardian execution for one SonarIssue."""

    issue: SonarIssue
    status: FixStatus
    attempts: int = 1
    commit_sha: str | None = None
    diff_summary: str = ""
    verification: VerificationResult | None = None
    error_reason: str = ""
    agent_notes: str = ""


class QualityMetrics(BaseModel):
    """Before/after SonarQube project health snapshot."""

    bugs: int = 0
    vulnerabilities: int = 0
    code_smells: int = 0
    quality_gate: str = "OK"
    coverage: float = 0.0


class NightShiftCheckpoint(BaseModel):
    """Durable checkpoint persisted across overnight runs."""

    run_id: str
    started_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    branch_name: str
    target_repo: str
    completed_keys: list[str] = Field(default_factory=list)
    results: list[FixAttempt] = Field(default_factory=list)
    baseline_metrics: QualityMetrics | None = None


class MorningReportData(BaseModel):
    """Structured payload used by Chronicler to render Markdown & HTML reports."""

    run_id: str
    generated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    target_repo: str
    branch_name: str
    duration_seconds: float
    omega_connected: bool
    tirion_mode: str
    baseline_metrics: QualityMetrics
    final_metrics: QualityMetrics
    attempts: list[FixAttempt]
