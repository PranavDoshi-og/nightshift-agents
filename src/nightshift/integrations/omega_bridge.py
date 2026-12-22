"""Bridge to Future AGI Omega agent framework and local trace sink."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from omega_client import FileTraceSink, connect, set_trace_sink


class OmegaBridge:
    """Manages connection to Omega server and local FileTraceSink telemetry."""

    def __init__(self, omega_url: str, omega_token: str, trace_dir: Path) -> None:
        self.omega_url = omega_url
        self.omega_token = omega_token
        self.trace_dir = trace_dir
        self.trace_dir.mkdir(parents=True, exist_ok=True)
        self.trace_file = self.trace_dir / "omega-traces.jsonl"
        self.client: Any = None
        self.connected: bool = False

        # Enable Omega's built-in FileTraceSink so all @traced spans persist locally.
        set_trace_sink(FileTraceSink(str(self.trace_file)))

    def connect_if_configured(self) -> bool:
        """Attempt to connect to a running Omega server when credentials are present."""
        if not self.omega_token:
            self.connected = False
            return False
        try:
            self.client = connect(self.omega_url, self.omega_token, timeout=15)
            # Probe entries to verify connectivity
            self.client.entries()
            self.connected = True
        except Exception:
            self.client = None
            self.connected = False
        return self.connected

    def dispatch_remote_note(self, agent_role: str, summary: str) -> None:
        """Send a lightweight status event to Omega thread if connected."""
        if not self.connected or self.client is None:
            return
        try:
            entries = self.client.entries().get("entries", [])
            if not entries:
                return
            thread = self.client.threads.create({"entryId": entries[0]["id"]})
            self.client.runs.wait(
                {"input": {"message": f"[{agent_role}] {summary}"}},
                thread_id=thread["id"],
            )
        except Exception:
            # Never crash the overnight loop if remote telemetry fails
            pass
