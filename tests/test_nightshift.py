"""Unit and end-to-end tests for NightShift."""

from __future__ import annotations

import sys
from pathlib import Path
from nightshift.agents.scout import ScoutAgent
from nightshift.config import NightShiftConfig
from nightshift.demo_sandbox import prepare_demo_repo
from nightshift.integrations.sonarqube import SonarQubeClient
from nightshift.models import FixStatus, NightShiftCheckpoint
from nightshift.orchestrator import NightShiftOrchestrator
from nightshift.state import CheckpointStore


def test_checkpoint_round_trip(tmp_path: Path) -> None:
    store = CheckpointStore(tmp_path, "ns-test-001")
    ckpt = NightShiftCheckpoint(
        run_id="ns-test-001",
        branch_name="nightshift/2026-12-18",
        target_repo=str(tmp_path),
        completed_keys=["ISSUE-1"],
    )
    store.save(ckpt)

    loaded = store.load()
    assert loaded is not None
    assert loaded.run_id == "ns-test-001"
    assert loaded.completed_keys == ["ISSUE-1"]

    latest = CheckpointStore.load_latest(tmp_path)
    assert latest is not None
    assert latest.run_id == "ns-test-001"


def test_scout_prioritizes_blocker_first(tmp_path: Path) -> None:
    cfg = NightShiftConfig.from_env(target_repo=tmp_path, demo_mode=True, max_issues=3)
    scout = ScoutAgent(cfg, SonarQubeClient(cfg))
    baseline, issues = scout.scan()
    assert baseline.bugs == 1
    assert len(issues) == 3
    assert issues[0].severity.value == "BLOCKER"
    assert issues[1].severity.value == "CRITICAL"
    assert issues[2].severity.value == "MINOR"


def test_end_to_end_demo_run(tmp_path: Path) -> None:
    demo_repo = prepare_demo_repo(tmp_path)
    cfg = NightShiftConfig.from_env(target_repo=demo_repo, demo_mode=True, max_issues=3)
    cfg.test_command = f'"{sys.executable}" -m pytest'
    cfg.reports_dir = tmp_path / "reports"
    cfg.state_dir = tmp_path / ".nightshift"
    cfg.runs_dir = tmp_path / "runs"

    orchestrator = NightShiftOrchestrator(cfg)
    checkpoint, md_path, html_path = orchestrator.run()

    assert len(checkpoint.results) == 3
    assert all(r.status == FixStatus.FIXED for r in checkpoint.results)
    assert md_path.is_file()
    assert html_path.is_file()
    assert (cfg.state_dir / "omega-traces.jsonl").is_file()
    assert (cfg.runs_dir / f"{checkpoint.run_id}.log").is_file()
    assert "Verified Fixes" in md_path.read_text(encoding="utf-8")


def test_pull_the_plug_resume_skips_completed_work(tmp_path: Path) -> None:
    demo_repo = prepare_demo_repo(tmp_path)
    cfg = NightShiftConfig.from_env(target_repo=demo_repo, demo_mode=True, max_issues=3)
    cfg.test_command = f'"{sys.executable}" -m pytest'
    cfg.reports_dir = tmp_path / "reports"
    cfg.state_dir = tmp_path / ".nightshift"
    cfg.runs_dir = tmp_path / "runs"
    cfg.runs_dir = tmp_path / "runs"

    # Simulate an interrupted run where DEMO-SEC-001 already finished before crash
    store = CheckpointStore(cfg.state_dir, "ns-crash-001")
    store.save(
        NightShiftCheckpoint(
            run_id="ns-crash-001",
            branch_name="nightshift/2026-12-22",
            target_repo=str(demo_repo),
            completed_keys=["DEMO-SEC-001"],
        )
    )

    orchestrator = NightShiftOrchestrator(cfg)
    resumed, _, _ = orchestrator.run(resume_run_id="ns-crash-001")

    assert resumed.run_id == "ns-crash-001"
    # Only the 2 remaining issues should have been executed on resume
    assert len(resumed.results) == 2
    assert {r.issue.key for r in resumed.results} == {"DEMO-BUG-002", "DEMO-SMELL-003"}
    log_text = (cfg.runs_dir / "ns-crash-001.log").read_text(encoding="utf-8")
    assert "Resumed run ns-crash-001 from checkpoint" in log_text
    assert "Skipping already-completed DEMO-SEC-001" in log_text
