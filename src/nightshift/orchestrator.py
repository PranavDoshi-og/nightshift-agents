"""Main NightShift orchestrator coordinating Scout, Builder, Guardian, and Chronicler."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path
from rich.console import Console
from nightshift.agents import BuilderAgent, ChroniclerAgent, GuardianAgent, ScoutAgent
from nightshift.config import NightShiftConfig
from nightshift.integrations.omega_bridge import OmegaBridge
from nightshift.integrations.sonarqube import SonarQubeClient
from nightshift.integrations.tirion import TirionRunner
from nightshift.models import (
    FixAttempt,
    FixStatus,
    MorningReportData,
    NightShiftCheckpoint,
    QualityMetrics,
    SonarIssue,
)
from nightshift.state import CheckpointStore

console = Console()


class NightShiftOrchestrator:
    """Runs the durable overnight remediation loop."""

    def __init__(self, config: NightShiftConfig) -> None:
        self.config = config
        self.omega = OmegaBridge(config.omega_url, config.omega_token, config.state_dir)
        self.sonar = SonarQubeClient(config)
        self.tirion = TirionRunner(config)
        self.scout = ScoutAgent(config, self.sonar)
        self.builder = BuilderAgent(config, self.tirion)
        self.guardian = GuardianAgent(config, self.sonar)
        self.chronicler = ChroniclerAgent(config)

    def _log_step(self, run_id: str, agent: str, message: str) -> Path:
        """Append a timestamped line to runs/<run_id>.log."""
        self.config.runs_dir.mkdir(parents=True, exist_ok=True)
        log_path = self.config.runs_dir / f"{run_id}.log"
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(f"[{ts}] [{agent}] {message}\n")
        return log_path

    def run(self, resume_run_id: str | None = None) -> tuple[NightShiftCheckpoint, Path, Path]:
        """Execute the overnight remediation pipeline and return (checkpoint, md_report, html_report)."""
        started = time.monotonic()
        omega_ok = self.omega.connect_if_configured()

        run_id = resume_run_id or datetime.now().strftime("ns-%Y%m%d-%H%M%S")
        branch_name = f"nightshift/{datetime.now().strftime('%Y-%m-%d')}"
        store = CheckpointStore(self.config.state_dir, run_id)

        checkpoint = store.load() if resume_run_id else None
        if checkpoint is None:
            baseline, issues = self.scout.scan()
            checkpoint = NightShiftCheckpoint(
                run_id=run_id,
                branch_name=branch_name,
                target_repo=str(self.config.target_repo),
                baseline_metrics=baseline,
            )
            store.save(checkpoint)
            self._log_step(run_id, "Orchestrator", f"Started new run {run_id} on branch {branch_name}")
        else:
            baseline, issues = self.scout.scan()
            self._log_step(
                run_id,
                "Orchestrator",
                f"Resumed run {run_id} from checkpoint ({len(checkpoint.completed_keys)} completed, skipping finished steps)",
            )

        self.builder.prepare_branch(checkpoint.branch_name)
        self._log_step(run_id, "ScoutAgent", f"Queued {len(issues)} issue(s) (baseline gate={baseline.quality_gate})")
        self.omega.dispatch_remote_note(
            "ScoutAgent",
            f"Found {len(issues)} prioritized issues on {self.config.target_repo}",
        )

        console.print(f"[bold cyan]NightShift[/] run [bold]{run_id}[/] on branch [green]{checkpoint.branch_name}[/]")
        console.print(f"Queued [bold]{len(issues)}[/] issue(s) | Omega: {'connected' if omega_ok else 'local FileTraceSink'}")

        fixed_count = sum(1 for r in checkpoint.results if r.status == FixStatus.FIXED)

        for issue in issues:
            if issue.key in checkpoint.completed_keys:
                self._log_step(run_id, "Orchestrator", f"Skipping already-completed {issue.key}")
                continue

            attempt_record = self._process_issue(issue, fixed_count, run_id=run_id)
            if attempt_record.status == FixStatus.FIXED:
                fixed_count += 1

            checkpoint.completed_keys.append(issue.key)
            checkpoint.results.append(attempt_record)
            store.save(checkpoint)

        final_metrics = self._compute_final_metrics(checkpoint.baseline_metrics or QualityMetrics(), checkpoint.results)
        duration = time.monotonic() - started

        report_data = MorningReportData(
            run_id=run_id,
            target_repo=str(self.config.target_repo),
            branch_name=checkpoint.branch_name,
            duration_seconds=duration,
            omega_connected=omega_ok,
            tirion_mode=self.tirion.mode_label(),
            baseline_metrics=checkpoint.baseline_metrics or QualityMetrics(),
            final_metrics=final_metrics,
            attempts=checkpoint.results,
        )
        md_path, html_path = self.chronicler.write_reports(report_data)
        self._log_step(run_id, "ChroniclerAgent", f"Wrote reports {md_path.name} and {html_path.name}")
        self.omega.dispatch_remote_note("ChroniclerAgent", f"Morning report ready: {md_path.name}")
        return checkpoint, md_path, html_path

    def run_watch(
        self,
        duration_hours: float = 6.0,
        interval_minutes: float = 30.0,
        resume_run_id: str | None = None,
    ) -> tuple[NightShiftCheckpoint, Path, Path]:
        """Run unattended overnight cycles for `duration_hours`, sleeping between polls."""
        deadline = time.monotonic() + (duration_hours * 3600.0)
        active_run_id = resume_run_id or datetime.now().strftime("ns-%Y%m%d-%H%M%S")
        cycle = 0
        while True:
            cycle += 1
            self._log_step(active_run_id, "WatchLoop", f"Starting overnight cycle {cycle}")
            checkpoint, md_path, html_path = self.run(resume_run_id=active_run_id if cycle > 1 or resume_run_id else None)
            active_run_id = checkpoint.run_id
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                self._log_step(active_run_id, "WatchLoop", f"Completed {duration_hours:.1f}h overnight shift")
                return checkpoint, md_path, html_path
            sleep_secs = min(interval_minutes * 60.0, remaining)
            self._log_step(active_run_id, "WatchLoop", f"Sleeping {sleep_secs:.0f}s until next poll")
            time.sleep(sleep_secs)

    def _process_issue(self, issue: SonarIssue, fixed_so_far: int, run_id: str = "") -> FixAttempt:
        feedback = ""
        last_error = ""
        for attempt_num in range(1, self.config.max_retries + 2):
            console.print(f"  [yellow]->[/] [{issue.severity.value}] {issue.key} ({issue.file_path}) attempt {attempt_num}")
            if run_id:
                self._log_step(run_id, "BuilderAgent", f"Applying fix for {issue.key} (attempt {attempt_num})")
            tirion_res = self.builder.apply_fix(issue, feedback=feedback)
            if not tirion_res.success:
                last_error = tirion_res.error
                self.builder.rollback_uncommitted()
                feedback = last_error
                continue

            verification = self.guardian.verify(all_fixed_so_far=fixed_so_far + 1)
            if verification.tests_passed and verification.quality_gate_status != "ERROR":
                sha, diff_summary = self.builder.commit_fix(issue)
                if run_id:
                    self._log_step(run_id, "GuardianAgent", f"VERIFIED {issue.key} -> commit {sha}")
                console.print(f"     [green]VERIFIED[/] commit [bold]{sha}[/]")
                return FixAttempt(
                    issue=issue,
                    status=FixStatus.FIXED,
                    attempts=attempt_num,
                    commit_sha=sha,
                    diff_summary=diff_summary,
                    verification=verification,
                    agent_notes=tirion_res.summary,
                )

            last_error = f"{verification.details}\n{verification.test_summary}"
            feedback = last_error
            self.builder.rollback_uncommitted()

        if run_id:
            self._log_step(run_id, "GuardianAgent", f"ESCALATED {issue.key}: {last_error.splitlines()[0] if last_error else 'failed'}")
        console.print(f"     [red]ESCALATED[/] {issue.key}: {last_error.splitlines()[0] if last_error else 'failed'}")
        return FixAttempt(
            issue=issue,
            status=FixStatus.FAILED,
            attempts=self.config.max_retries + 1,
            error_reason=last_error,
        )

    def _compute_final_metrics(self, baseline: QualityMetrics, results: list[FixAttempt]) -> QualityMetrics:
        if not self.config.demo_mode and self.sonar.is_configured:
            return self.sonar.fetch_metrics()

        fixed_items = [r.issue for r in results if r.status == FixStatus.FIXED]
        bugs_fixed = sum(1 for i in fixed_items if i.issue_type == "BUG")
        vulns_fixed = sum(1 for i in fixed_items if i.issue_type == "VULNERABILITY")
        smells_fixed = sum(1 for i in fixed_items if i.issue_type == "CODE_SMELL")

        new_bugs = max(0, baseline.bugs - bugs_fixed)
        new_vulns = max(0, baseline.vulnerabilities - vulns_fixed)
        new_smells = max(0, baseline.code_smells - smells_fixed)
        gate = "OK" if (new_bugs == 0 and new_vulns == 0) else "WARN"
        return QualityMetrics(
            bugs=new_bugs,
            vulnerabilities=new_vulns,
            code_smells=new_smells,
            quality_gate=gate,
            coverage=baseline.coverage,
        )
