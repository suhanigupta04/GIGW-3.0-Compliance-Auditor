from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

from app.core.config import get_settings

DEFAULT_DB_PATH = get_settings().audit_db_path
MAX_EVENT_METADATA_JSON_CHARS = 12_000
MAX_EVENT_METADATA_DEPTH = 5
MAX_EVENT_METADATA_ITEMS = 50
MAX_EVENT_METADATA_STRING_CHARS = 1_000
LIGHTWEIGHT_RUN_COLUMNS = """
    audit_id, requested_url, final_url, audit_mode, status, error,
    score_json, report_files_json, started_at, completed_at, created_at, updated_at
"""


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _json_dumps(value: Any) -> str | None:
    if value is None:
        return None
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _json_loads(value: str | None) -> Any:
    if not value:
        return None
    return json.loads(value)


def _compact_event_value(value: Any, *, depth: int = 0) -> Any:
    """Keep event rows lightweight so dashboard polling stays responsive."""

    if depth >= MAX_EVENT_METADATA_DEPTH:
        return _event_value_summary(value)
    if isinstance(value, dict):
        items = list(value.items())
        compacted = {
            str(key): _compact_event_value(item_value, depth=depth + 1)
            for key, item_value in items[:MAX_EVENT_METADATA_ITEMS]
        }
        if len(items) > MAX_EVENT_METADATA_ITEMS:
            compacted["_truncated_items"] = len(items) - MAX_EVENT_METADATA_ITEMS
        return compacted
    if isinstance(value, list | tuple | set):
        sequence = list(value)
        compacted_sequence = [
            _compact_event_value(item, depth=depth + 1)
            for item in sequence[:MAX_EVENT_METADATA_ITEMS]
        ]
        if len(sequence) > MAX_EVENT_METADATA_ITEMS:
            compacted_sequence.append(
                {"_truncated_items": len(sequence) - MAX_EVENT_METADATA_ITEMS}
            )
        return compacted_sequence
    if isinstance(value, str) and len(value) > MAX_EVENT_METADATA_STRING_CHARS:
        return value[:MAX_EVENT_METADATA_STRING_CHARS] + (
            f"... [truncated {len(value) - MAX_EVENT_METADATA_STRING_CHARS} chars]"
        )
    return value


def _event_value_summary(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return {"_summary": "dict", "item_count": len(value)}
    if isinstance(value, list | tuple | set):
        return {"_summary": "list", "item_count": len(value)}
    text = str(value)
    return {
        "_summary": value.__class__.__name__,
        "value": text[:MAX_EVENT_METADATA_STRING_CHARS],
    }


def _event_metadata_json(metadata: dict[str, Any] | None) -> str | None:
    if metadata is None:
        return None
    compacted = _compact_event_value(metadata)
    payload = _json_dumps(compacted)
    if payload is None or len(payload) <= MAX_EVENT_METADATA_JSON_CHARS:
        return payload
    fallback = {
        "_truncated": True,
        "original_json_chars": len(payload),
        "max_json_chars": MAX_EVENT_METADATA_JSON_CHARS,
        "keys": sorted(str(key) for key in metadata.keys())[:MAX_EVENT_METADATA_ITEMS],
    }
    return _json_dumps(fallback)


def _row_value(row: sqlite3.Row, key: str) -> Any:
    return row[key] if key in row.keys() else None


def _load_json_file(path_value: Any) -> dict[str, Any] | None:
    if not path_value:
        return None
    path = Path(str(path_value))
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _load_text_file(path_value: Any) -> str | None:
    if not path_value:
        return None
    path = Path(str(path_value))
    if not path.is_file():
        return None
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None


@dataclass(frozen=True)
class StoredAuditRun:
    audit_id: str
    requested_url: str
    audit_mode: str
    status: str
    created_at: str
    updated_at: str
    started_at: str | None = None
    completed_at: str | None = None
    final_url: str | None = None
    error: str | None = None
    score: dict[str, Any] | None = None
    crawl: dict[str, Any] | None = None
    json_report: dict[str, Any] | None = None
    html_report: str | None = None
    report_files: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "audit_id": self.audit_id,
            "requested_url": self.requested_url,
            "audit_mode": self.audit_mode,
            "status": self.status,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "final_url": self.final_url,
            "error": self.error,
            "score": self.score,
            "crawl": self.crawl,
            "json_report": self.json_report,
            "html_report": self.html_report,
            "report_files": self.report_files,
        }


class AuditStore:
    """SQLite-backed audit run store.

    This keeps crawl/report evidence available after the Streamlit process
    returns. It is intentionally small: background workers can build on the same
    status and event tables later.
    """

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = Path(db_path or get_settings().audit_db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path, timeout=30.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 30000")
        connection.execute("PRAGMA journal_mode = WAL")
        return connection

    def _ensure_schema(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_runs (
                    audit_id TEXT PRIMARY KEY,
                    requested_url TEXT NOT NULL,
                    final_url TEXT,
                    audit_mode TEXT NOT NULL,
                    status TEXT NOT NULL,
                    error TEXT,
                    score_json TEXT,
                    crawl_json TEXT,
                    json_report_json TEXT,
                    html_report TEXT,
                    report_files_json TEXT,
                    started_at TEXT,
                    completed_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    audit_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    message TEXT,
                    metadata_json TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (audit_id) REFERENCES audit_runs (audit_id)
                        ON DELETE CASCADE
                )
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_audit_runs_status_created
                ON audit_runs (status, created_at DESC)
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_audit_events_audit_id_event_id
                ON audit_events (audit_id, event_id)
                """
            )

    def create_run(self, requested_url: str, audit_mode: str) -> str:
        audit_id = f"ar_{uuid4().hex[:12]}"
        now = _now_iso()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO audit_runs (
                    audit_id, requested_url, audit_mode, status,
                    started_at, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (audit_id, requested_url, audit_mode, "running", now, now, now),
            )
            connection.execute(
                """
                INSERT INTO audit_events (
                    audit_id, event_type, message, metadata_json, created_at
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (audit_id, "created", "Audit run created.", None, now),
            )
        return audit_id

    def create_queued_run(self, requested_url: str, audit_mode: str) -> str:
        audit_id = f"ar_{uuid4().hex[:12]}"
        now = _now_iso()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO audit_runs (
                    audit_id, requested_url, audit_mode, status,
                    created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (audit_id, requested_url, audit_mode, "queued", now, now),
            )
            connection.execute(
                """
                INSERT INTO audit_events (
                    audit_id, event_type, message, metadata_json, created_at
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (audit_id, "queued", "Audit run queued.", None, now),
            )
        return audit_id

    def create_run_with_id(self, audit_id: str, requested_url: str, audit_mode: str, status: str = "running") -> str:
        now = _now_iso()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT OR IGNORE INTO audit_runs (
                    audit_id, requested_url, audit_mode, status,
                    started_at, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    audit_id,
                    requested_url,
                    audit_mode,
                    status,
                    now if status == "running" else None,
                    now,
                    now,
                ),
            )
            connection.execute(
                """
                UPDATE audit_runs
                SET status = ?, started_at = COALESCE(started_at, ?), updated_at = ?
                WHERE audit_id = ?
                """,
                (status, now if status == "running" else None, now, audit_id),
            )
            connection.execute(
                """
                INSERT INTO audit_events (
                    audit_id, event_type, message, metadata_json, created_at
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (audit_id, "created", f"Audit run created with status '{status}'.", None, now),
            )
        return audit_id

    def mark_running(self, audit_id: str) -> None:
        now = _now_iso()
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE audit_runs
                SET status = ?, started_at = COALESCE(started_at, ?), updated_at = ?
                WHERE audit_id = ? AND status IN ('starting', 'running')
                """,
                ("running", now, now, audit_id),
            )
            connection.execute(
                """
                INSERT INTO audit_events (
                    audit_id, event_type, message, metadata_json, created_at
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (audit_id, "running", "Audit run started.", None, now),
            )

    def claim_queued_run(self, audit_id: str) -> bool:
        """Atomically claim a queued run for one local worker process."""

        now = _now_iso()
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE audit_runs
                SET status = ?, updated_at = ?
                WHERE audit_id = ? AND status = 'queued'
                """,
                ("starting", now, audit_id),
            )
            if cursor.rowcount != 1:
                return False
            connection.execute(
                """
                INSERT INTO audit_events (
                    audit_id, event_type, message, metadata_json, created_at
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (audit_id, "claimed", "Audit run claimed by a worker.", None, now),
            )
        return True

    def expire_stale_active_runs(
        self,
        *,
        running_stale_seconds: float = 7200.0,
        queued_stale_seconds: float = 86400.0,
    ) -> list[str]:
        """Mark jobs abandoned by a stopped process instead of leaving them active forever."""

        now = datetime.now(UTC)
        running_cutoff = (now - timedelta(seconds=running_stale_seconds)).isoformat()
        queued_cutoff = (now - timedelta(seconds=queued_stale_seconds)).isoformat()
        expired: list[str] = []
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT audit_id, status
                FROM audit_runs
                WHERE (status IN ('starting', 'running', 'cancel_requested') AND updated_at < ?)
                   OR (status = 'queued' AND updated_at < ?)
                """,
                (running_cutoff, queued_cutoff),
            ).fetchall()
            for row in rows:
                audit_id = str(row["audit_id"])
                previous_status = str(row["status"])
                message = (
                    "Audit worker stopped or stopped reporting progress before completion. "
                    f"Previous status: {previous_status}."
                )
                timestamp = now.isoformat()
                connection.execute(
                    """
                    UPDATE audit_runs
                    SET status = 'error', error = ?, completed_at = ?, updated_at = ?
                    WHERE audit_id = ?
                    """,
                    (message, timestamp, timestamp, audit_id),
                )
                connection.execute(
                    """
                    INSERT INTO audit_events (
                        audit_id, event_type, message, metadata_json, created_at
                    )
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        audit_id,
                        "orphaned_job_expired",
                        message,
                        _json_dumps({"previous_status": previous_status}),
                        timestamp,
                    ),
                )
                expired.append(audit_id)
        return expired

    def list_runs_by_status(
        self,
        statuses: set[str],
        *,
        limit: int = 100,
    ) -> list[StoredAuditRun]:
        if not statuses:
            return []
        safe_limit = max(1, min(limit, 500))
        placeholders = ", ".join("?" for _ in statuses)
        with self._connect() as connection:
            rows = connection.execute(
                f"""
                SELECT {LIGHTWEIGHT_RUN_COLUMNS}
                FROM audit_runs
                WHERE status IN ({placeholders})
                ORDER BY created_at ASC, rowid ASC
                LIMIT ?
                """,
                (*sorted(statuses), safe_limit),
            ).fetchall()
        return [self._stored_run_from_row(row, load_reports=False) for row in rows]

    def mark_cancel_requested(self, audit_id: str) -> None:
        now = _now_iso()
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE audit_runs
                SET status = ?, updated_at = ?
                WHERE audit_id = ? AND status IN ('queued', 'starting', 'running')
                """,
                ("cancel_requested", now, audit_id),
            )
            connection.execute(
                """
                INSERT INTO audit_events (
                    audit_id, event_type, message, metadata_json, created_at
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (audit_id, "cancel_requested", "Audit cancellation requested.", None, now),
            )

    def record_event(
        self,
        audit_id: str,
        event_type: str,
        message: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        now = _now_iso()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO audit_events (
                    audit_id, event_type, message, metadata_json, created_at
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (audit_id, event_type, message, _event_metadata_json(metadata), now),
            )
            connection.execute(
                "UPDATE audit_runs SET updated_at = ? WHERE audit_id = ?",
                (now, audit_id),
            )

    def save_checkpoint(
        self,
        audit_id: str,
        *,
        crawl: dict[str, Any] | None = None,
        final_url: str | None = None,
        status: str | None = None,
        error: str | None = None,
        stage: str,
    ) -> None:
        """Persist recoverable partial evidence without marking the audit finished."""

        now = _now_iso()
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE audit_runs
                SET crawl_json = COALESCE(?, crawl_json),
                    final_url = COALESCE(?, final_url),
                    status = COALESCE(?, status),
                    error = COALESCE(?, error),
                    updated_at = ?
                WHERE audit_id = ?
                """,
                (
                    _json_dumps(crawl),
                    final_url,
                    status,
                    error,
                    now,
                    audit_id,
                ),
            )
            connection.execute(
                """
                INSERT INTO audit_events (
                    audit_id, event_type, message, metadata_json, created_at
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    audit_id,
                    "checkpoint_saved",
                    f"Audit checkpoint saved after stage '{stage}'.",
                    _json_dumps({"stage": stage, "status": status}),
                    now,
                ),
            )

    def finish_run(
        self,
        audit_id: str,
        *,
        status: str,
        final_url: str | None = None,
        error: str | None = None,
        score: dict[str, Any] | None = None,
        crawl: dict[str, Any] | None = None,
        json_report: dict[str, Any] | None = None,
        html_report: str | None = None,
        report_files: dict[str, Any] | None = None,
        store_reports_inline: bool = True,
    ) -> None:
        now = _now_iso()
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE audit_runs
                SET status = ?,
                    final_url = ?,
                    error = ?,
                    score_json = ?,
                    crawl_json = ?,
                    json_report_json = ?,
                    html_report = ?,
                    report_files_json = ?,
                    completed_at = ?,
                    updated_at = ?
                WHERE audit_id = ?
                """,
                (
                    status,
                    final_url,
                    error,
                    _json_dumps(score),
                    _json_dumps(crawl),
                    _json_dumps(json_report) if store_reports_inline else None,
                    html_report if store_reports_inline else None,
                    _json_dumps(report_files),
                    now,
                    now,
                    audit_id,
                ),
            )
            connection.execute(
                """
                INSERT INTO audit_events (
                    audit_id, event_type, message, metadata_json, created_at
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    audit_id,
                    "finished",
                    f"Audit run finished with status '{status}'.",
                    _json_dumps({"status": status, "error": error}),
                    now,
                ),
            )

    def get_run(self, audit_id: str) -> StoredAuditRun | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM audit_runs WHERE audit_id = ?",
                (audit_id,),
            ).fetchone()
        if not row:
            return None
        return self._stored_run_from_row(row, load_reports=True)

    @staticmethod
    def _stored_run_from_row(
        row: sqlite3.Row,
        *,
        load_reports: bool,
    ) -> StoredAuditRun:
        report_files = _json_loads(_row_value(row, "report_files_json"))
        json_report = _json_loads(_row_value(row, "json_report_json"))
        html_report = _row_value(row, "html_report")
        if load_reports and report_files:
            json_report = json_report or _load_json_file(
                report_files.get("json_report") or report_files.get("json_path")
            )
            html_report = html_report or _load_text_file(
                report_files.get("html_report") or report_files.get("html_path")
            )
        return StoredAuditRun(
            audit_id=row["audit_id"],
            requested_url=row["requested_url"],
            audit_mode=row["audit_mode"],
            status=row["status"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            started_at=_row_value(row, "started_at"),
            completed_at=_row_value(row, "completed_at"),
            final_url=_row_value(row, "final_url"),
            error=_row_value(row, "error"),
            score=_json_loads(_row_value(row, "score_json")),
            crawl=_json_loads(_row_value(row, "crawl_json")),
            json_report=json_report,
            html_report=html_report,
            report_files=report_files,
        )

    def list_runs(self, limit: int = 20) -> list[StoredAuditRun]:
        safe_limit = max(1, min(limit, 100))
        with self._connect() as connection:
            rows = connection.execute(
                f"""
                SELECT {LIGHTWEIGHT_RUN_COLUMNS} FROM audit_runs
                ORDER BY created_at DESC, rowid DESC
                LIMIT ?
                """,
                (safe_limit,),
            ).fetchall()
        return [
            self._stored_run_from_row(row, load_reports=False)
            for row in rows
        ]

    def list_events(self, audit_id: str) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT event_id, audit_id, event_type, message, metadata_json, created_at
                FROM audit_events
                WHERE audit_id = ?
                ORDER BY event_id ASC
                """,
                (audit_id,),
            ).fetchall()
        return [
            {
                "event_id": row["event_id"],
                "audit_id": row["audit_id"],
                "event_type": row["event_type"],
                "message": row["message"],
                "metadata": _json_loads(row["metadata_json"]),
                "created_at": row["created_at"],
            }
            for row in rows
        ]
