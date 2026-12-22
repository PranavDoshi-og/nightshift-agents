"""Configuration management for NightShift."""

from __future__ import annotations

import os
from pathlib import Path
from pydantic import BaseModel, Field


def _load_dotenv(env_path: Path) -> None:
    """Load simple KEY=VALUE pairs from a .env file if present."""
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


class NightShiftConfig(BaseModel):
    """Runtime configuration for a NightShift overnight run."""

    target_repo: Path = Field(default_factory=lambda: Path("."))
    base_branch: str = "main"
    max_issues: int = 10
    max_retries: int = 2
    test_command: str = "pytest"
    demo_mode: bool = False

    # Future AGI Omega
    omega_url: str = "http://127.0.0.1:4100"
    omega_token: str = ""

    # SonarQube
    sonarqube_url: str = "https://sonarcloud.io"
    sonarqube_token: str = ""
    sonarqube_project_key: str = ""
    sonarqube_org: str = ""

    # Tirion
    tirion_bin: str = "tirion"
    tirion_model: str = ""

    # Output
    reports_dir: Path = Field(default_factory=lambda: Path("reports"))
    state_dir: Path = Field(default_factory=lambda: Path(".nightshift"))
    runs_dir: Path = Field(default_factory=lambda: Path("runs"))

    @classmethod
    def from_env(
        cls,
        target_repo: Path | None = None,
        demo_mode: bool = False,
        max_issues: int | None = None,
    ) -> NightShiftConfig:
        """Build configuration from environment variables and optional .env."""
        repo = (target_repo or Path(os.getenv("NIGHTSHIFT_TARGET_REPO", "."))).resolve()
        _load_dotenv(repo / ".env")
        _load_dotenv(Path.cwd() / ".env")

        return cls(
            target_repo=repo,
            base_branch=os.getenv("NIGHTSHIFT_BASE_BRANCH", "main"),
            max_issues=max_issues if max_issues is not None else int(os.getenv("NIGHTSHIFT_MAX_ISSUES", "10")),
            max_retries=int(os.getenv("NIGHTSHIFT_MAX_RETRIES", "2")),
            test_command=os.getenv("NIGHTSHIFT_TEST_CMD", "pytest"),
            demo_mode=demo_mode,
            omega_url=os.getenv("OMEGA_URL", "http://127.0.0.1:4100"),
            omega_token=os.getenv("OMEGA_TOKEN", ""),
            sonarqube_url=os.getenv("SONARQUBE_URL", "https://sonarcloud.io"),
            sonarqube_token=os.getenv("SONARQUBE_TOKEN", ""),
            sonarqube_project_key=os.getenv("SONARQUBE_PROJECT_KEY", ""),
            sonarqube_org=os.getenv("SONARQUBE_ORG", ""),
            tirion_bin=os.getenv("TIRION_BIN", "tirion"),
            tirion_model=os.getenv("TIRION_MODEL", ""),
            reports_dir=(Path.cwd() / "reports").resolve(),
            state_dir=(Path.cwd() / ".nightshift").resolve(),
            runs_dir=(Path.cwd() / "runs").resolve(),
        )
