"""SQLite 实现：会话、run、命令幂等、事件日志、快照。

MVP 用 SQLite + WAL；接口与 Postgres 版本保持一致，后续可替换。
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from server.domain.models import Event, Run, RunStatus, Session, Task


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class SQLiteStore:
    def __init__(self, db_path: str | Path) -> None:
        self.path = Path(db_path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=5.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA busy_timeout=5000")
        return connection

    def _init_schema(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    active_run_id TEXT,
                    last_seq INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    run_id TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id);
                CREATE TABLE IF NOT EXISTS runs (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    command_id TEXT NOT NULL,
                    type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    input_json TEXT NOT NULL,
                    result_json TEXT,
                    error TEXT,
                    cancel_requested INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    started_at TEXT,
                    finished_at TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_runs_session ON runs(session_id, created_at);
                CREATE TABLE IF NOT EXISTS commands (
                    command_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    run_id TEXT NOT NULL,
                    type TEXT NOT NULL,
                    response_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS events (
                    session_id TEXT NOT NULL,
                    seq INTEGER NOT NULL,
                    event_id TEXT NOT NULL,
                    run_id TEXT,
                    type TEXT NOT NULL,
                    data_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (session_id, seq)
                );
                """
            )

    # ---- sessions ----
    def create_session(self, user_id: str) -> Session:
        now = _now()
        session = Session(id=uuid.uuid4().hex, user_id=user_id, created_at=now, updated_at=now)
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO sessions (id, user_id, status, active_run_id, last_seq, created_at, updated_at) "
                "VALUES (?, ?, ?, NULL, 0, ?, ?)",
                (session.id, session.user_id, session.status, now, now),
            )
        return session

    def get_session(self, session_id: str) -> Session | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
        return self._row_to_session(row) if row else None

    def set_session_active(self, session_id: str, run_id: str) -> None:
        with self._connect() as connection:
            connection.execute(
                "UPDATE sessions SET status = 'active', active_run_id = ?, updated_at = ? WHERE id = ?",
                (run_id, _now(), session_id),
            )

    def clear_session_active(self, session_id: str, run_id: str | None = None) -> None:
        with self._connect() as connection:
            if run_id:
                connection.execute(
                    "UPDATE sessions SET status = 'idle', active_run_id = NULL, updated_at = ? "
                    "WHERE id = ? AND active_run_id = ?",
                    (_now(), session_id, run_id),
                )
            else:
                connection.execute(
                    "UPDATE sessions SET status = 'idle', active_run_id = NULL, updated_at = ? WHERE id = ?",
                    (_now(), session_id),
                )

    # ---- messages ----
    def append_message(
        self, session_id: str, role: str, content: str, run_id: str | None = None
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO messages (id, session_id, role, content, run_id, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (uuid.uuid4().hex, session_id, role, content, run_id, _now()),
            )

    def list_messages(self, session_id: str) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id, role, content, run_id, created_at FROM messages "
                "WHERE session_id = ? ORDER BY rowid ASC",
                (session_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    # ---- runs / commands ----
    def create_run(
        self, session_id: str, command_id: str, run_type: str, payload: dict[str, Any]
    ) -> Run:
        now = _now()
        run = Run(
            id=uuid.uuid4().hex,
            session_id=session_id,
            command_id=command_id,
            type=run_type,
            status=RunStatus.QUEUED,
            input=payload,
            created_at=now,
        )
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO runs (id, session_id, command_id, type, status, input_json, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    run.id,
                    run.session_id,
                    run.command_id,
                    run.type,
                    run.status.value,
                    json.dumps(payload, ensure_ascii=False),
                    now,
                ),
            )
        return run

    def get_run(self, run_id: str) -> Run | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        return self._row_to_run(row) if row else None

    def get_command(self, command_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT response_json FROM commands WHERE command_id = ?", (command_id,)
            ).fetchone()
        if not row:
            return None
        return json.loads(row["response_json"])

    def record_command(
        self,
        command_id: str,
        session_id: str,
        run_id: str,
        run_type: str,
        response: dict[str, Any],
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                "INSERT OR IGNORE INTO commands (command_id, session_id, run_id, type, response_json, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    command_id,
                    session_id,
                    run_id,
                    run_type,
                    json.dumps(response, ensure_ascii=False),
                    _now(),
                ),
            )

    def update_run_status(
        self,
        run_id: str,
        status: str,
        *,
        result: dict[str, Any] | None = None,
        error: str | None = None,
        started: bool = False,
        finished: bool = False,
    ) -> None:
        fields = ["status = ?"]
        values: list[Any] = [status]
        if result is not None:
            fields.append("result_json = ?")
            values.append(json.dumps(result, ensure_ascii=False))
        if error is not None:
            fields.append("error = ?")
            values.append(error)
        if started:
            fields.append("started_at = ?")
            values.append(_now())
        if finished:
            fields.append("finished_at = ?")
            values.append(_now())
        values.append(run_id)
        with self._connect() as connection:
            connection.execute(f"UPDATE runs SET {', '.join(fields)} WHERE id = ?", values)

    def request_cancel(self, run_id: str) -> None:
        with self._connect() as connection:
            connection.execute("UPDATE runs SET cancel_requested = 1 WHERE id = ?", (run_id,))

    # ---- events ----
    def append_event(
        self,
        session_id: str,
        event_type: str,
        data: dict[str, Any],
        run_id: str | None = None,
    ) -> Event:
        now = _now()
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT last_seq FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()
            if not row:
                raise KeyError(f"session not found: {session_id}")
            seq = int(row["last_seq"]) + 1
            event = Event(
                event_id=uuid.uuid4().hex,
                session_id=session_id,
                seq=seq,
                run_id=run_id,
                type=event_type,
                data=data,
                created_at=now,
            )
            connection.execute(
                "UPDATE sessions SET last_seq = ?, updated_at = ? WHERE id = ?",
                (seq, now, session_id),
            )
            connection.execute(
                "INSERT INTO events (session_id, seq, event_id, run_id, type, data_json, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    event.session_id,
                    event.seq,
                    event.event_id,
                    event.run_id,
                    event.type,
                    json.dumps(event.data, ensure_ascii=False),
                    event.created_at,
                ),
            )
            connection.commit()
            return event
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def list_events(self, session_id: str, after: int = 0, limit: int = 200) -> list[Event]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM events WHERE session_id = ? AND seq > ? ORDER BY seq ASC LIMIT ?",
                (session_id, after, limit),
            ).fetchall()
        return [self._row_to_event(row) for row in rows]

    # ---- snapshot / recovery ----
    def snapshot(self, session_id: str) -> dict[str, Any] | None:
        session = self.get_session(session_id)
        if session is None:
            return None
        active_run = self.get_run(session.active_run_id) if session.active_run_id else None
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM runs WHERE session_id = ? ORDER BY created_at DESC LIMIT 10",
                (session_id,),
            ).fetchall()
        return {
            "session": session.to_dict(),
            "messages": self.list_messages(session_id),
            "active_run": active_run.to_dict() if active_run else None,
            "runs": [self._row_to_run(row).to_dict() for row in rows],
            "last_seq": session.last_seq,
        }

    def recover_incomplete_runs(self) -> list[Task]:
        tasks: list[Task] = []
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM runs WHERE status IN (?, ?) ORDER BY created_at ASC",
                (RunStatus.QUEUED.value, RunStatus.RUNNING.value),
            ).fetchall()
            for row in rows:
                run = self._row_to_run(row)
                if run.status is RunStatus.RUNNING:
                    connection.execute(
                        "UPDATE runs SET status = ?, started_at = NULL WHERE id = ?",
                        (RunStatus.QUEUED.value, run.id),
                    )
                tasks.append(Task(run_id=run.id, session_id=run.session_id, type=run.type, input=run.input))
        return tasks

    # ---- row mappers ----
    @staticmethod
    def _row_to_session(row: sqlite3.Row) -> Session:
        return Session(
            id=row["id"],
            user_id=row["user_id"],
            status=row["status"],
            active_run_id=row["active_run_id"],
            last_seq=int(row["last_seq"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @staticmethod
    def _row_to_run(row: sqlite3.Row) -> Run:
        return Run(
            id=row["id"],
            session_id=row["session_id"],
            command_id=row["command_id"],
            type=row["type"],
            status=RunStatus(row["status"]),
            input=json.loads(row["input_json"] or "{}"),
            result=json.loads(row["result_json"]) if row["result_json"] else None,
            error=row["error"],
            cancel_requested=bool(row["cancel_requested"]),
            created_at=row["created_at"],
            started_at=row["started_at"],
            finished_at=row["finished_at"],
        )

    @staticmethod
    def _row_to_event(row: sqlite3.Row) -> Event:
        return Event(
            event_id=row["event_id"],
            session_id=row["session_id"],
            seq=int(row["seq"]),
            run_id=row["run_id"],
            type=row["type"],
            data=json.loads(row["data_json"] or "{}"),
            created_at=row["created_at"],
        )
