"""Durable JSON checkpoint store for crash-resilient overnight runs."""

from __future__ import annotations

from pathlib import Path
from nightshift.models import NightShiftCheckpoint


class CheckpointStore:
    """Persists and restores NightShiftCheckpoint state to disk."""

    def __init__(self, state_dir: Path, run_id: str) -> None:
        self.state_dir = state_dir
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.state_dir / f"checkpoint-{run_id}.json"
        self.latest_path = self.state_dir / "latest.txt"

    def save(self, checkpoint: NightShiftCheckpoint) -> None:
        """Atomically write checkpoint state to disk."""
        tmp_path = self.path.with_suffix(".tmp")
        tmp_path.write_text(checkpoint.model_dump_json(indent=2), encoding="utf-8")
        tmp_path.replace(self.path)
        self.latest_path.write_text(checkpoint.run_id, encoding="utf-8")

    def load(self) -> NightShiftCheckpoint | None:
        """Load checkpoint if it exists."""
        if not self.path.is_file():
            return None
        return NightShiftCheckpoint.model_validate_json(self.path.read_text(encoding="utf-8"))

    @classmethod
    def load_latest(cls, state_dir: Path) -> NightShiftCheckpoint | None:
        """Load the most recent checkpoint in state_dir, if any."""
        latest_file = state_dir / "latest.txt"
        if not latest_file.is_file():
            return None
        run_id = latest_file.read_text(encoding="utf-8").strip()
        if not run_id:
            return None
        return cls(state_dir, run_id).load()
