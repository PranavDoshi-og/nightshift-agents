"""SonarQube / SonarCloud REST API client with offline demo fallback."""

from __future__ import annotations

import httpx
from nightshift.config import NightShiftConfig
from nightshift.models import IssueSeverity, QualityMetrics, SonarIssue


def _parse_effort_minutes(effort_str: str | None) -> int:
    if not effort_str:
        return 10
    digits = "".join(ch for ch in effort_str if ch.isdigit())
    return int(digits) if digits else 10


class SonarQubeClient:
    """Queries SonarQube issues, metrics, and quality gates."""

    def __init__(self, config: NightShiftConfig) -> None:
        self.config = config
        self.base_url = config.sonarqube_url.rstrip("/")

    @property
    def is_configured(self) -> bool:
        return bool(self.config.sonarqube_token and self.config.sonarqube_project_key)

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.config.sonarqube_token}"}

    def fetch_open_issues(self, limit: int = 20) -> list[SonarIssue]:
        """Fetch unresolved issues from SonarQube, or return demo issues in demo mode."""
        if self.config.demo_mode or not self.is_configured:
            return self._demo_issues()[:limit]

        params: dict[str, str | int] = {
            "componentKeys": self.config.sonarqube_project_key,
            "resolved": "false",
            "ps": limit,
            "s": "SEVERITY",
            "asc": "false",
        }
        if self.config.sonarqube_org:
            params["organization"] = self.config.sonarqube_org

        with httpx.Client(timeout=20.0) as client:
            resp = client.get(
                f"{self.base_url}/api/issues/search",
                params=params,
                headers=self._headers(),
            )
            resp.raise_for_status()
            payload = resp.json()

        issues: list[SonarIssue] = []
        for raw in payload.get("issues", []):
            component = raw.get("component", "")
            file_path = component.split(":", 1)[1] if ":" in component else component
            severity_raw = raw.get("severity", "MAJOR")
            try:
                severity = IssueSeverity(severity_raw)
            except ValueError:
                severity = IssueSeverity.MAJOR

            issues.append(
                SonarIssue(
                    key=raw["key"],
                    rule=raw.get("rule", "unknown"),
                    severity=severity,
                    issue_type=raw.get("type", "CODE_SMELL"),
                    message=raw.get("message", ""),
                    file_path=file_path,
                    line=raw.get("line"),
                    effort_minutes=_parse_effort_minutes(raw.get("effort")),
                )
            )
        return issues

    def fetch_metrics(self) -> QualityMetrics:
        """Fetch bugs, vulnerabilities, code smells, coverage, and quality gate status."""
        if self.config.demo_mode or not self.is_configured:
            return QualityMetrics(
                bugs=1,
                vulnerabilities=1,
                code_smells=2,
                quality_gate="ERROR",
                coverage=78.5,
            )

        params: dict[str, str] = {
            "component": self.config.sonarqube_project_key,
            "metricKeys": "bugs,vulnerabilities,code_smells,coverage",
        }
        gate_params: dict[str, str] = {"projectKey": self.config.sonarqube_project_key}

        with httpx.Client(timeout=20.0) as client:
            m_resp = client.get(
                f"{self.base_url}/api/measures/component",
                params=params,
                headers=self._headers(),
            )
            m_resp.raise_for_status()
            measures = {
                m["metric"]: m.get("value", "0")
                for m in m_resp.json().get("component", {}).get("measures", [])
            }

            g_resp = client.get(
                f"{self.base_url}/api/qualitygates/project_status",
                params=gate_params,
                headers=self._headers(),
            )
            g_resp.raise_for_status()
            gate_status = g_resp.json().get("projectStatus", {}).get("status", "UNKNOWN")

        return QualityMetrics(
            bugs=int(float(measures.get("bugs", 0))),
            vulnerabilities=int(float(measures.get("vulnerabilities", 0))),
            code_smells=int(float(measures.get("code_smells", 0))),
            quality_gate=gate_status,
            coverage=float(measures.get("coverage", 0.0)),
        )

    @staticmethod
    def _demo_issues() -> list[SonarIssue]:
        return [
            SonarIssue(
                key="DEMO-SEC-001",
                rule="python:S2068",
                severity=IssueSeverity.BLOCKER,
                issue_type="VULNERABILITY",
                message="Hard-coded fallback secret should be read from environment configuration.",
                file_path="app/auth.py",
                line=12,
                effort_minutes=15,
            ),
            SonarIssue(
                key="DEMO-BUG-002",
                rule="python:S2259",
                severity=IssueSeverity.CRITICAL,
                issue_type="BUG",
                message="Potential None dereference when normalizing user input.",
                file_path="app/utils.py",
                line=8,
                effort_minutes=10,
            ),
            SonarIssue(
                key="DEMO-SMELL-003",
                rule="python:S1481",
                severity=IssueSeverity.MINOR,
                issue_type="CODE_SMELL",
                message="Remove unused local variable 'legacy_flag'.",
                file_path="app/utils.py",
                line=16,
                effort_minutes=5,
            ),
        ]
