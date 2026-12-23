# NightShift Agents

> Built for the **WeMakeDevs Night Shift Hackathon** (sponsored by **Sonar** & **Future AGI**).

**NightShift** is a crash-resilient, 4-agent autonomous team that cleans up technical debt, bugs, and security vulnerabilities overnight using **Tirion**, **SonarQube**, and **Omega** — and leaves you a verified branch plus an honest **Morning Report** when you wake up.

## Architecture

1. **ScoutAgent** (`src/nightshift/agents/scout.py`) — Queries **SonarQube** (`/api/issues/search`, `/api/measures/component`) and prioritizes open issues (`BLOCKER` → `CRITICAL` → `MAJOR` → `MINOR`).
2. **BuilderAgent** (`src/nightshift/agents/builder.py`) — Isolates work on a `nightshift/YYYY-MM-DD` git branch, invokes **Tirion** (`tirion --prompt ...`) to apply surgical fixes, and commits each verified patch atomically.
3. **GuardianAgent** (`src/nightshift/agents/guardian.py`) — Runs your test suite (`pytest` / `npm test`) and **SonarQube Quality Gate** checks. Automatically rolls back failing edits and feeds error logs back to Builder for retry.
4. **ChroniclerAgent** (`src/nightshift/agents/chronicler.py`) — Generates a **Morning Report** in both Markdown and dark-mode HTML (`reports/morning-report-YYYY-MM-DD.md` & `.html`) with before/after metrics, commit SHAs, and escalated items.

All agent turns are traced via **Future AGI's `omega-client`** (`FileTraceSink` + optional live `omega serve` connection), logged with timestamps to `runs/<run_id>.log`, and checkpointed to `.nightshift/` for crash recovery.

## Quickstart (Demo Mode)

```powershell
.\.venv\Scripts\Activate.ps1
pip install -e .

# Run full end-to-end demo
nightshift run --demo
```

## 6-Hour Overnight Shift & Pull-the-Plug Test

1. Copy `.env.example` to `.env` and fill in `SONARQUBE_TOKEN`, `SONARQUBE_PROJECT_KEY`, `SONARQUBE_ORG`, and `OMEGA_TOKEN`.
2. Ensure **Tirion** (`tirion`) is installed and on your `PATH`.
3. Start the 6-hour unattended shift (logs saved to `runs/`):
   ```powershell
   nightshift run --repo "D:\path\to\your\repo" --watch --duration-hours 6 --interval-minutes 30
   ```
4. **Pull-the-plug test:** Press `Ctrl+C` (or close the terminal) mid-run, then restart with:
   ```powershell
   nightshift run --repo "D:\path\to\your\repo" --resume-latest
   ```
   NightShift loads the last checkpoint from `.nightshift/` and continues from the next unfinished issue without repeating completed commits.

## Check Status & Tests

```powershell
nightshift status
pytest -v
```

## AI Tools Used
- **Tirion (Sonar)** — automated code remediation agent (`tirion --prompt`).
- **Omega (Future AGI)** — agent tracing and orchestration (`omega-client` / `@future-agi/omega`).
- **Antigravity (Gemini)** — assisted with scaffolding, test verification, and SonarQube issue cleanup.
