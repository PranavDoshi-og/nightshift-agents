"""ChroniclerAgent: Generates the Morning Report in Markdown and dark-mode HTML."""

from __future__ import annotations

from datetime import datetime
from html import escape
from pathlib import Path
from omega_client import traced
from nightshift.config import NightShiftConfig
from nightshift.models import FixStatus, MorningReportData


class ChroniclerAgent:
    """Produces executive-ready Morning Reports for developers waking up."""

    def __init__(self, config: NightShiftConfig) -> None:
        self.config = config

    @traced
    def write_reports(self, data: MorningReportData) -> tuple[Path, Path]:
        """Write both Markdown and HTML morning reports and return their paths."""
        self.config.reports_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y-%m-%d")
        md_path = self.config.reports_dir / f"morning-report-{stamp}.md"
        html_path = self.config.reports_dir / f"morning-report-{stamp}.html"

        md_path.write_text(self._render_markdown(data), encoding="utf-8")
        html_path.write_text(self._render_html(data), encoding="utf-8")
        return md_path, html_path

    @staticmethod
    def _render_markdown(data: MorningReportData) -> str:
        fixed = [a for a in data.attempts if a.status == FixStatus.FIXED]
        failed = [a for a in data.attempts if a.status != FixStatus.FIXED]

        lines = [
            f"# NightShift Morning Report — `{data.run_id}`",
            "",
            f"- **Generated:** {data.generated_at}",
            f"- **Repository:** `{data.target_repo}`",
            f"- **Review Branch:** `{data.branch_name}`",
            f"- **Duration:** {data.duration_seconds:.1f}s",
            f"- **Omega Server:** {'Connected' if data.omega_connected else 'Local FileTraceSink'}",
            f"- **Coding Agent:** {data.tirion_mode}",
            "",
            "## Executive Summary",
            f"- **Issues Fixed & Verified:** {len(fixed)} / {len(data.attempts)}",
            f"- **Needs Human Review:** {len(failed)}",
            "",
            "## SonarQube Health (Before vs After)",
            "",
            "| Metric | Before | After |",
            "| --- | ---: | ---: |",
            f"| Bugs | {data.baseline_metrics.bugs} | {data.final_metrics.bugs} |",
            f"| Vulnerabilities | {data.baseline_metrics.vulnerabilities} | {data.final_metrics.vulnerabilities} |",
            f"| Code Smells | {data.baseline_metrics.code_smells} | {data.final_metrics.code_smells} |",
            f"| Quality Gate | {data.baseline_metrics.quality_gate} | {data.final_metrics.quality_gate} |",
            "",
            "## Verified Fixes",
            "",
        ]

        if not fixed:
            lines.append("_No issues were fixed in this run._")
        else:
            for item in fixed:
                sha = item.commit_sha or "n/a"
                lines.append(
                    f"- **[{item.issue.severity.value}] `{item.issue.key}`** (`{item.issue.file_path}`) — "
                    f"{item.issue.message} _(commit `{sha}`, {item.attempts} attempt(s))_"
                )

        if failed:
            lines.extend(["", "## Escalated / Needs Review", ""])
            for item in failed:
                lines.append(
                    f"- **[{item.issue.severity.value}] `{item.issue.key}`** (`{item.issue.file_path}`) — "
                    f"{item.error_reason or 'Verification failed'}"
                )

        lines.extend(
            [
                "",
                "## Next Step",
                f"Review the changes on `{data.branch_name}` with `git diff main..{data.branch_name}` and open a PR.",
                "",
            ]
        )
        return "\n".join(lines)

    @staticmethod
    def _render_html(data: MorningReportData) -> str:
        fixed = [a for a in data.attempts if a.status == FixStatus.FIXED]
        failed = [a for a in data.attempts if a.status != FixStatus.FIXED]

        rows_html = []
        for item in data.attempts:
            badge_color = "#10b981" if item.status == FixStatus.FIXED else "#ef4444"
            sha = escape(item.commit_sha or "-")
            note = escape(item.agent_notes or item.error_reason or "")
            rows_html.append(
                f"<tr>"
                f"<td><span class='badge' style='background:{badge_color}'>{escape(item.status.value)}</span></td>"
                f"<td><code>{escape(item.issue.key)}</code></td>"
                f"<td>{escape(item.issue.severity.value)}</td>"
                f"<td><code>{escape(item.issue.file_path)}</code></td>"
                f"<td>{escape(item.issue.message)}<div class='note'>{note}</div></td>"
                f"<td><code>{sha}</code></td>"
                f"</tr>"
            )

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>NightShift Morning Report — {escape(data.run_id)}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background: #0b1120; color: #e2e8f0; margin: 0; padding: 32px; }}
  .container {{ max-width: 1040px; margin: 0 auto; }}
  h1 {{ color: #38bdf8; margin-bottom: 4px; }}
  .meta {{ color: #94a3b8; font-size: 14px; margin-bottom: 24px; }}
  .grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; margin-bottom: 28px; }}
  .card {{ background: #1e293b; border: 1px solid #334155; border-radius: 10px; padding: 16px; }}
  .card .label {{ font-size: 12px; text-transform: uppercase; color: #94a3b8; }}
  .card .val {{ font-size: 26px; font-weight: 700; margin-top: 6px; color: #f8fafc; }}
  table {{ width: 100%; border-collapse: collapse; background: #1e293b; border-radius: 10px; overflow: hidden; }}
  th, td {{ padding: 12px 14px; text-align: left; border-bottom: 1px solid #334155; font-size: 14px; vertical-align: top; }}
  th {{ background: #0f172a; color: #94a3b8; font-size: 12px; text-transform: uppercase; }}
  .badge {{ padding: 3px 8px; border-radius: 999px; font-size: 11px; font-weight: 700; color: #0b1120; }}
  .note {{ color: #94a3b8; font-size: 12px; margin-top: 4px; }}
  code {{ background: #0f172a; padding: 2px 6px; border-radius: 4px; font-size: 12px; }}
</style>
</head>
<body>
<div class="container">
  <h1>NightShift Morning Report</h1>
  <div class="meta">Run <code>{escape(data.run_id)}</code> &bull; Branch <code>{escape(data.branch_name)}</code> &bull; Duration {data.duration_seconds:.1f}s</div>
  <div class="grid">
    <div class="card"><div class="label">Fixed &amp; Verified</div><div class="val">{len(fixed)} / {len(data.attempts)}</div></div>
    <div class="card"><div class="label">Needs Review</div><div class="val">{len(failed)}</div></div>
    <div class="card"><div class="label">Bugs (Before &rarr; After)</div><div class="val">{data.baseline_metrics.bugs} &rarr; {data.final_metrics.bugs}</div></div>
    <div class="card"><div class="label">Quality Gate</div><div class="val">{escape(data.baseline_metrics.quality_gate)} &rarr; {escape(data.final_metrics.quality_gate)}</div></div>
  </div>
  <table>
    <thead><tr><th>Status</th><th>Issue</th><th>Severity</th><th>File</th><th>Details</th><th>Commit</th></tr></thead>
    <tbody>{''.join(rows_html)}</tbody>
  </table>
</div>
</body>
</html>
"""
