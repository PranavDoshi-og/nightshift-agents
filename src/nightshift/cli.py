"""Command-line interface for NightShift."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from rich.console import Console
from rich.table import Table
from nightshift.config import NightShiftConfig
from nightshift.demo_sandbox import prepare_demo_repo
from nightshift.models import FixStatus
from nightshift.orchestrator import NightShiftOrchestrator
from nightshift.state import CheckpointStore

console = Console()


def _cmd_run(args: argparse.Namespace) -> int:
    if args.demo:
        state_root = (Path.cwd() / ".nightshift").resolve()
        demo_repo = prepare_demo_repo(state_root)
        config = NightShiftConfig.from_env(
            target_repo=demo_repo,
            demo_mode=True,
            max_issues=args.max_issues,
        )
        config.test_command = f'"{sys.executable}" -m pytest'
    else:
        config = NightShiftConfig.from_env(
            target_repo=Path(args.repo) if args.repo else None,
            demo_mode=False,
            max_issues=args.max_issues,
        )

    resume_id = args.resume
    if args.resume_latest and not resume_id:
        latest = CheckpointStore.load_latest((Path.cwd() / ".nightshift").resolve())
        if latest is not None:
            resume_id = latest.run_id

    orchestrator = NightShiftOrchestrator(config)
    if args.watch:
        checkpoint, md_path, html_path = orchestrator.run_watch(
            duration_hours=args.duration_hours,
            interval_minutes=args.interval_minutes,
            resume_run_id=resume_id,
        )
    else:
        checkpoint, md_path, html_path = orchestrator.run(resume_run_id=resume_id)

    fixed = sum(1 for r in checkpoint.results if r.status == FixStatus.FIXED)
    console.print()
    console.print(f"[bold green]Done![/] Fixed {fixed}/{len(checkpoint.results)} issue(s).")
    console.print(f"Markdown Report: [link=file://{md_path}]{md_path}[/link]")
    console.print(f"HTML Report:     [link=file://{html_path}]{html_path}[/link]")
    return 0


def _cmd_status(_args: argparse.Namespace) -> int:
    latest = CheckpointStore.load_latest((Path.cwd() / ".nightshift").resolve())
    if latest is None:
        console.print("[yellow]No NightShift checkpoints found yet.[/]")
        return 0

    table = Table(title=f"Latest NightShift Run: {latest.run_id}")
    table.add_column("Issue Key")
    table.add_column("Severity")
    table.add_column("Status")
    table.add_column("Commit")
    for item in latest.results:
        table.add_row(item.issue.key, item.issue.severity.value, item.status.value, item.commit_sha or "-")
    console.print(table)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="nightshift", description="NightShift autonomous overnight developer team")
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="Run the overnight remediation pipeline")
    run_p.add_argument("--demo", action="store_true", help="Run against an isolated demo repository")
    run_p.add_argument("--repo", type=str, default=None, help="Path to target git repository")
    run_p.add_argument("--max-issues", type=int, default=None, help="Maximum issues to process")
    run_p.add_argument("--resume", type=str, default=None, help="Resume an existing run ID from checkpoint")
    run_p.add_argument("--resume-latest", action="store_true", help="Resume the most recent run from checkpoint")
    run_p.add_argument("--watch", action="store_true", help="Run continuously overnight on a polling interval")
    run_p.add_argument("--duration-hours", type=float, default=6.0, help="Hours to run in --watch mode (default: 6.0)")
    run_p.add_argument("--interval-minutes", type=float, default=30.0, help="Minutes between --watch polls (default: 30.0)")
    run_p.set_defaults(func=_cmd_run)

    status_p = sub.add_parser("status", help="Show the latest checkpoint status")
    status_p.set_defaults(func=_cmd_status)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
