"""Storage layer — SQLite by default (zero setup), Postgres in compose.

The table shape mirrors db/schema.postgres.sql. Swap this module for a
SQLAlchemy/psycopg implementation against DATABASE_URL for production;
the API only depends on the functions below.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DB_PATH = Path(os.environ.get("MODELGUARD_DB", "data/modelguard.db"))
_lock = threading.Lock()


def _conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _lock, _conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS scans (
                id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                model_name TEXT NOT NULL,
                source TEXT NOT NULL,
                status TEXT NOT NULL,          -- queued|running|completed|failed
                verdict TEXT,
                risk_score INTEGER,
                report_json TEXT,
                error TEXT
            )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_scans_created ON scans(created_at)")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL, action TEXT NOT NULL, detail TEXT)""")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def audit(action: str, detail: str = "") -> None:
    with _lock, _conn() as conn:
        conn.execute("INSERT INTO audit_log(created_at, action, detail) VALUES (?,?,?)",
                     (_now(), action, detail))


def create_scan(model_name: str, source: str) -> str:
    scan_id = uuid.uuid4().hex[:16]
    with _lock, _conn() as conn:
        conn.execute("INSERT INTO scans(id, created_at, model_name, source, status) "
                     "VALUES (?,?,?,?, 'queued')", (scan_id, _now(), model_name, source))
    audit("scan.created", scan_id)
    return scan_id


def update_scan(scan_id: str, status: str, report: dict | None = None,
                error: str | None = None) -> None:
    verdict = (report or {}).get("risk", {}).get("verdict")
    score = (report or {}).get("risk", {}).get("score")
    with _lock, _conn() as conn:
        conn.execute(
            "UPDATE scans SET status=?, verdict=?, risk_score=?, report_json=?, error=? "
            "WHERE id=?",
            (status, verdict, score, json.dumps(report) if report else None, error, scan_id))
    audit(f"scan.{status}", scan_id)


def get_scan(scan_id: str) -> dict[str, Any] | None:
    with _conn() as conn:
        row = conn.execute("SELECT * FROM scans WHERE id=?", (scan_id,)).fetchone()
    return _row(row) if row else None


def list_scans(limit: int = 50) -> list[dict[str, Any]]:
    with _conn() as conn:
        rows = conn.execute("SELECT * FROM scans ORDER BY created_at DESC LIMIT ?",
                            (limit,)).fetchall()
    return [_row(r, include_report=False) for r in rows]


def _row(row: sqlite3.Row, include_report: bool = True) -> dict[str, Any]:
    d = dict(row)
    report = d.pop("report_json", None)
    if include_report:
        d["report"] = json.loads(report) if report else None
    return d
