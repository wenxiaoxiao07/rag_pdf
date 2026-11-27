"""SQLite-backed task queue with claim/lease/ack/nack.

The queue shares ``data/server.sqlite3`` with the store. A task is a durable
outbox row for one run, so a worker crash can be recovered without losing work.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from server.domain.models import Task


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _after(seconds: float) -> str:
    return (datetime.now(timezone.utc) + timedelta(seconds=seconds)).isoformat(
        timespec="seconds"
    )


class SQLiteTaskQueue:
    def __init__(
        self,
        db_path: str | Path,
        *,
        max_attempts: int = 2,
        default_lease_seconds: int = 60,
    ) -> None:
        self.path = Path(db_path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.max_attempts = max(1, int(max_attempts))
        self.default_lease_seconds = max(1, int(default_lease_seconds))
        self.worker_id = f"worker-{uuid.uuid4().hex[:8]}"
        self._ensure_schema()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=5.0, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA busy_timeout=5000")
        return connection

    def _ensure_schema(self) -> None:
        with self._connect() as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS tasks ("
                "run_id TEXT PRIMARY KEY, session_id TEXT NOT NULL, "
                "type TEXT NOT NULL, input_json TEXT NOT NULL, state TEXT NOT NULL, "
                "attempts INTEGER NOT NULL DEFAULT 0, available_at TEXT NOT NULL, "
                "lease_owner TEXT, lease_expires_at TEXT, last_error TEXT, "
                "created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_tasks_claim "
                "ON tasks(state, available_at, lease_expires_at)"
            )

    # ------------------------------------------------------------------
    # producer
    # ------------------------------------------------------------------
    def put(self, task: Task) -> None:
        now = _now()
        with self._connect() as connection:
            connection.execute(
                "INSERT OR IGNORE INTO tasks "
                "(run_id, session_id, type, input_json, state, attempts, "
                "available_at, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, 'queued', 0, ?, ?, ?)",
                (
                    task.run_id,
                    task.session_id,
                    task.type,
                    json.dumps(task.input, ensure_ascii=False),
                    now,
                    now,
                    now,
                ),
            )

    def reconcile(self) -> int:
        """Create tasks for queued runs that have no task row (outbox repair)."""

        now = _now()
        with self._connect() as connection:
            cursor = connection.execute(
                "INSERT OR IGNORE INTO tasks "
                "(run_id, session_id, type, input_json, state, attempts, "
                "available_at, created_at, updated_at) "
                "SELECT r.id, r.session_id, r.type, r.input_json, 'queued', 0, "
                "?, ?, ? FROM runs r LEFT JOIN tasks t ON t.run_id = r.id "
                "WHERE r.status = 'queued' AND t.run_id IS NULL",
                (now, now, now),
            )
            return int(cursor.rowcount or 0)

    # ------------------------------------------------------------------
    # consumer
    # ------------------------------------------------------------------
    def claim(
        self,
        worker_id: str | None = None,
        lease_seconds: int | None = None,
    ) -> Task | None:
        owner = worker_id or self.worker_id
        lease = max(1, int(lease_seconds or self.default_lease_seconds))
        now = _now()
        lease_until = _after(lease)
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            # Recover expired leases and reset their runs before selecting.
            expired = connection.execute(
                "SELECT run_id FROM tasks "
                "WHERE state = 'leased' AND lease_expires_at IS NOT NULL "
                "AND lease_expires_at < ?",
                (now,),
            ).fetchall()
            if expired:
                ids = [str(row["run_id"]) for row in expired]
                placeholders = ",".join("?" for _ in ids)
                connection.execute(
                    f"UPDATE tasks SET state = 'queued', lease_owner = NULL, "
                    f"lease_expires_at = NULL, updated_at = ? WHERE run_id IN ({placeholders})",
                    [now, *ids],
                )
                connection.execute(
                    f"UPDATE runs SET status = 'queued', started_at = NULL, "
                    f"lease_owner = NULL, lease_expires_at = NULL, heartbeat_at = NULL "
                    f"WHERE status = 'running' AND id IN ({placeholders})",
                    ids,
                )

            row = connection.execute(
                "SELECT t.* FROM tasks t JOIN runs r ON r.id = t.run_id "
                "WHERE t.state = 'queued' AND t.available_at <= ? "
                "AND r.status IN ('queued', 'running') "
                "ORDER BY t.available_at ASC, t.created_at ASC LIMIT 1",
                (now,),
            ).fetchone()
            if row is None:
                connection.commit()
                return None

            connection.execute(
                "UPDATE tasks SET state = 'leased', attempts = attempts + 1, "
                "lease_owner = ?, lease_expires_at = ?, updated_at = ? WHERE run_id = ?",
                (owner, lease_until, now, row["run_id"]),
            )
            connection.commit()
            return Task(
                run_id=str(row["run_id"]),
                session_id=str(row["session_id"]),
                type=str(row["type"]),
                input=json.loads(row["input_json"] or "{}"),
            )
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def extend(
        self,
        run_id: str,
        lease_seconds: int | None = None,
        worker_id: str | None = None,
    ) -> bool:
        lease = max(1, int(lease_seconds or self.default_lease_seconds))
        owner = worker_id or self.worker_id
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE tasks SET lease_expires_at = ?, updated_at = ? "
                "WHERE run_id = ? AND state = 'leased' AND lease_owner = ?",
                (_after(lease), _now(), run_id, owner),
            )
            return bool(cursor.rowcount)

    def ack(self, run_id: str) -> None:
        with self._connect() as connection:
            connection.execute(
                "UPDATE tasks SET state = 'done', lease_owner = NULL, "
                "lease_expires_at = NULL, updated_at = ? WHERE run_id = ?",
                (_now(), run_id),
            )

    def nack(self, run_id: str, error: str, retry_after: float = 1.0) -> str:
        """Return the new state: queued or dead."""

        now = _now()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT attempts FROM tasks WHERE run_id = ?", (run_id,)
            ).fetchone()
            if row is None:
                connection.commit()
                return "missing"
            state = "dead" if int(row["attempts"]) >= self.max_attempts else "queued"
            connection.execute(
                "UPDATE tasks SET state = ?, available_at = ?, lease_owner = NULL, "
                "lease_expires_at = NULL, last_error = ?, updated_at = ? WHERE run_id = ?",
                (state, _after(retry_after), error[:2000], now, run_id),
            )
            if state == "queued":
                connection.execute(
                    "UPDATE runs SET status = 'queued', started_at = NULL, "
                    "lease_owner = NULL, lease_expires_at = NULL, heartbeat_at = NULL "
                    "WHERE id = ? AND status = 'running'",
                    (run_id,),
                )
            connection.commit()
            return state

    def size(self) -> int:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS count FROM tasks WHERE state IN ('queued', 'leased')"
            ).fetchone()
        return int(row["count"] if row else 0)

    # compatibility with the old TaskQueue protocol
    def get(self, timeout: float | None = None) -> Task | None:
        return self.claim()
