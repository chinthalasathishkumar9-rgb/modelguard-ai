"""Isolated scan worker.

The API process never scans untrusted packages itself. Each job runs the
ModelGuard CLI in a separate subprocess with a timeout, a stripped
environment and a dedicated working directory. In docker-compose the
worker service additionally runs with ``network_mode: none``, CPU/memory
limits and a read-only root filesystem (see docker-compose.yml and
docs/THREAT_MODEL.md).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

TIMEOUT_SECONDS = int(os.environ.get("MODELGUARD_SCAN_TIMEOUT", "300"))
SRC_DIR = Path(__file__).resolve().parents[2] / "src"


def run_scan_isolated(package_path: str | Path, behaviour: str = "none",
                      leakage: str = "none") -> dict:
    """Run one scan in a child process; return the AI-BOM report dict."""
    with tempfile.TemporaryDirectory(prefix="modelguard-worker-") as tmp:
        out = Path(tmp) / "report.json"
        env = {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": str(SRC_DIR),
               "PYTHONDONTWRITEBYTECODE": "1"}
        cmd = [sys.executable, "-m", "modelguard.cli", "scan", str(package_path),
               "--out", str(out), "--behaviour", behaviour, "--leakage", leakage,
               "--fail-on", "never"]
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              timeout=TIMEOUT_SECONDS, env=env, cwd=tmp)
        if not out.exists():
            raise RuntimeError(
                f"scan worker failed (exit {proc.returncode}): "
                f"{proc.stderr.strip()[:500] or proc.stdout.strip()[:500]}")
        return json.loads(out.read_text())
