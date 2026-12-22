"""Self-contained demo repository generator for `nightshift run --demo`."""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
from pathlib import Path


def _remove_readonly(func, path: str, _exc_info) -> None:
    """Clear read-only bit on Windows git object files before removing."""
    os.chmod(path, stat.S_IWRITE)
    func(path)


def prepare_demo_repo(base_dir: Path) -> Path:
    """Create a fresh git-initialized Python repo with 3 realistic SonarQube issues."""
    demo_repo = base_dir / "demo-repo"
    if demo_repo.exists():
        shutil.rmtree(demo_repo, onexc=_remove_readonly)
    (demo_repo / "app").mkdir(parents=True)
    (demo_repo / "tests").mkdir(parents=True)

    (demo_repo / ".gitignore").write_text(
        "__pycache__/\n*.py[cod]\n.pytest_cache/\n",
        encoding="utf-8",
    )

    (demo_repo / "app" / "__init__.py").write_text("", encoding="utf-8")
    (demo_repo / "app" / "auth.py").write_text(
        '"""Authentication helper module."""\n\n'
        'DEFAULT_TOKEN = "hardcoded-dev-secret"\n\n\n'
        "def get_auth_header() -> dict[str, str]:\n"
        '    return {"Authorization": f"Bearer {DEFAULT_TOKEN}"}\n',
        encoding="utf-8",
    )
    (demo_repo / "app" / "utils.py").write_text(
        '"""String normalization utilities."""\n\n\n'
        "def normalize_name(text: str) -> str:\n"
        "    return text.strip().lower()\n\n\n"
        "def format_tag(raw: str) -> str:\n"
        "    legacy_flag = True\n"
        "    return normalize_name(raw).replace(' ', '-')\n",
        encoding="utf-8",
    )
    (demo_repo / "tests" / "test_app.py").write_text(
        "from app.auth import get_auth_header\n"
        "from app.utils import format_tag, normalize_name\n\n\n"
        "def test_auth_header_shape():\n"
        "    header = get_auth_header()\n"
        '    assert "Authorization" in header\n\n\n'
        "def test_normalize_and_tag():\n"
        '    assert normalize_name("  NightShift ") == "nightshift"\n'
        '    assert format_tag("Sonar Gate") == "sonar-gate"\n',
        encoding="utf-8",
    )

    subprocess.run(["git", "init", "-b", "main"], cwd=str(demo_repo), check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "nightshift@example.com"], cwd=str(demo_repo), check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "NightShift Bot"], cwd=str(demo_repo), check=True, capture_output=True)
    subprocess.run(["git", "add", "-A"], cwd=str(demo_repo), check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "Initial demo repo"], cwd=str(demo_repo), check=True, capture_output=True)
    return demo_repo
