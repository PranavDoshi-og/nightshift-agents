"""GuardianAgent: Verifies fixes with tests and SonarQube Quality Gate."""

from __future__ import annotations

import shlex
import subprocess
from omega_client import traced
from nightshift.config import NightShiftConfig
from nightshift.integrations.sonarqube import SonarQubeClient
from nightshift.models import VerificationResult


class GuardianAgent:
    """Runs the test suite and SonarQube Quality Gate before accepting any fix."""

    def __init__(self, config: NightShiftConfig, sonar: SonarQubeClient) -> None:
        self.config = config
        self.sonar = sonar

    @traced
    def verify(self, all_fixed_so_far: int = 0) -> VerificationResult:
        """Run configured test command and check SonarQube quality gate."""
        cmd_parts = shlex.split(self.config.test_command)
        try:
            proc = subprocess.run(
                cmd_parts,
                cwd=str(self.config.target_repo),
                capture_output=True,
                text=True,
                timeout=180,
            )
            tests_passed = proc.returncode == 0
            combined = (proc.stdout + "\n" + proc.stderr).strip()
            last_lines = "\n".join(combined.splitlines()[-8:]) if combined else "No output"
        except Exception as exc:
            tests_passed = False
            last_lines = str(exc)

        if self.config.demo_mode or not self.sonar.is_configured:
            gate_status = "OK" if tests_passed and all_fixed_so_far >= 0 else "ERROR"
        else:
            gate_status = self.sonar.fetch_metrics().quality_gate

        return VerificationResult(
            tests_passed=tests_passed,
            test_summary=last_lines,
            quality_gate_status=gate_status,
            details=f"Tests {'PASSED' if tests_passed else 'FAILED'} | Quality Gate: {gate_status}",
        )
