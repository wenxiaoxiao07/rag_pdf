"""SQLite 实现：会话、run、命令幂等、事件日志、快照。

MVP 用 SQLite + WAL；接口与 Postgres 版本保持一致，后续可替换。

Phase 0 的关键约束见 doc/contracts.md：
- command/run/user message/run.queued 在同一个事务里写入；
- 终态消息、终态事件、run 状态在同一个事务里写入；
- event seq 按 session 单调递增；
- foreground run 有部分唯一索引。
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from server.domain.models import (
    ActiveRunConflictError,
    CommandConflictError,
    CommandOwnershipError,
    Event,
    Run,
    RunKind,
    RunLane,
    RunStatus,
    Session,
    Task,
    payload_fingerprint,
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class SQLiteStore:
    def __init__(self, db_path: str | Path) -> None:
        self.path = Path(db_path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()
        self._migrate()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=5.0, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA busy_timeout=5000")
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    # ------------------------------------------------------------------
    # schema / migrations
    # ------------------------------------------------------------------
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
                    kind TEXT NOT NULL DEFAULT 'chat',
                    metadata_json TEXT,
                    dedupe_key TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id);
                CREATE TABLE IF NOT EXISTS runs (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    command_id TEXT NOT NULL,
                    type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    kind TEXT NOT NULL DEFAULT 'chat',
                    lane TEXT NOT NULL DEFAULT 'foreground',
                    input_json TEXT NOT NULL,
                    result_json TEXT,
                    error TEXT,
                    error_code TEXT,
                    cancel_requested INTEGER NOT NULL DEFAULT 0,
                    attempt INTEGER NOT NULL DEFAULT 1,
                    available_at TEXT,
                    lease_owner TEXT,
                    lease_expires_at TEXT,
                    heartbeat_at TEXT,
                    config_json TEXT,
                    prompt_id TEXT,
                    prompt_version TEXT,
                    index_snapshot_id TEXT,
                    created_at TEXT NOT NULL,
                    started_at TEXT,
                    finished_at TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_runs_session ON runs(session_id, created_at);
                CREATE TABLE IF NOT EXISTS commands (
                    command_id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL DEFAULT '',
                    session_id TEXT NOT NULL,
                    run_id TEXT,
                    type TEXT NOT NULL,
                    payload_hash TEXT NOT NULL DEFAULT '',
                    response_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS events (
                    session_id TEXT NOT NULL,
                    seq INTEGER NOT NULL,
                    event_id TEXT NOT NULL,
                    run_id TEXT,
                    type TEXT NOT NULL,
                    event_version INTEGER NOT NULL DEFAULT 1,
                    durable INTEGER NOT NULL DEFAULT 1,
                    data_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (session_id, seq)
                );
                CREATE TABLE IF NOT EXISTS run_progress (
                    run_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    current_step TEXT,
                    status TEXT,
                    progress REAL,
                    partial_answer TEXT,
                    heartbeat_at TEXT,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_run_progress_session
                    ON run_progress(session_id);
                CREATE TABLE IF NOT EXISTS session_context (
                    session_id TEXT PRIMARY KEY,
                    summary TEXT,
                    summary_upto_message_id TEXT,
                    active_paper_id TEXT,
                    entities_json TEXT,
                    last_citations_json TEXT,
                    turn_count INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS tasks (
                    run_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    type TEXT NOT NULL,
                    input_json TEXT NOT NULL,
                    state TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    available_at TEXT NOT NULL,
                    lease_owner TEXT,
                    lease_expires_at TEXT,
                    last_error TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_tasks_claim
                    ON tasks(state, available_at, lease_expires_at);
                CREATE TABLE IF NOT EXISTS run_inbox (
                    id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    content TEXT NOT NULL,
                    state TEXT NOT NULL DEFAULT 'pending',
                    created_at TEXT NOT NULL,
                    consumed_at TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_run_inbox_pending
                    ON run_inbox(run_id, state);
                CREATE TABLE IF NOT EXISTS uploads (
                    upload_id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    original_name TEXT NOT NULL,
                    bytes INTEGER NOT NULL,
                    sha256 TEXT NOT NULL,
                    status TEXT NOT NULL,
                    paper_id TEXT,
                    run_id TEXT,
                    error_code TEXT,
                    error_message TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_uploads_sha
                    ON uploads(sha256);
                CREATE INDEX IF NOT EXISTS idx_uploads_user
                    ON uploads(user_id, created_at);
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY,
                    applied_at TEXT NOT NULL
                );
                """
            )

    @staticmethod
    def _columns(connection: sqlite3.Connection, table: str) -> set[str]:
        return {str(row["name"]) for row in connection.execute(f"PRAGMA table_info({table})")}

    def _ensure_column(
        self,
        connection: sqlite3.Connection,
        table: str,
        column: str,
        definition: str,
    ) -> None:
        if column not in self._columns(connection, table):
            connection.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    def _migrate(self) -> None:
        """Additive Phase 0 migration for both new and existing databases."""

        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                self._ensure_column(connection, "runs", "kind", "TEXT NOT NULL DEFAULT 'chat'")
                self._ensure_column(connection, "runs", "lane", "TEXT NOT NULL DEFAULT 'foreground'")
                self._ensure_column(connection, "runs", "error_code", "TEXT")
                self._ensure_column(connection, "runs", "attempt", "INTEGER NOT NULL DEFAULT 1")
                self._ensure_column(connection, "runs", "available_at", "TEXT")
                self._ensure_column(connection, "runs", "lease_owner", "TEXT")
                self._ensure_column(connection, "runs", "lease_expires_at", "TEXT")
                self._ensure_column(connection, "runs", "heartbeat_at", "TEXT")
                self._ensure_column(connection, "runs", "config_json", "TEXT")
                self._ensure_column(connection, "runs", "prompt_id", "TEXT")
                self._ensure_column(connection, "runs", "prompt_version", "TEXT")
                self._ensure_column(connection, "runs", "index_snapshot_id", "TEXT")

                self._ensure_column(connection, "messages", "kind", "TEXT NOT NULL DEFAULT 'chat'")
                self._ensure_column(connection, "messages", "metadata_json", "TEXT")
                self._ensure_column(connection, "messages", "dedupe_key", "TEXT")

                self._ensure_column(connection, "commands", "user_id", "TEXT NOT NULL DEFAULT ''")
                self._ensure_column(connection, "commands", "payload_hash", "TEXT NOT NULL DEFAULT ''")

                self._ensure_column(connection, "events", "event_version", "INTEGER NOT NULL DEFAULT 1")
                self._ensure_column(connection, "events", "durable", "INTEGER NOT NULL DEFAULT 1")

                connection.execute(
                    "UPDATE runs SET kind = 'chat' WHERE kind IS NULL OR kind = ''"
                )
                connection.execute(
                    "UPDATE runs SET lane = 'foreground' WHERE lane IS NULL OR lane = ''"
                )
                connection.execute(
                    "UPDATE messages SET kind = 'chat' WHERE kind IS NULL OR kind = ''"
                )
                connection.execute(
                    "UPDATE commands SET user_id = COALESCE(("
                    "SELECT s.user_id FROM sessions s WHERE s.id = commands.session_id"
                    "), '') WHERE user_id = ''"
                )

                connection.execute(
                    "CREATE UNIQUE INDEX IF NOT EXISTS ux_runs_command "
                    "ON runs(session_id, command_id)"
                )
                try:
                    connection.execute(
                        "CREATE UNIQUE INDEX IF NOT EXISTS ux_runs_one_foreground "
                        "ON runs(session_id) "
                        "WHERE lane = 'foreground' AND status IN ('queued', 'running')"
                    )
                except sqlite3.IntegrityError as exc:
                    raise RuntimeError(
                        "存在多个非终态 foreground run；请先清理数据再迁移"
                    ) from exc
                connection.execute(
                    "CREATE UNIQUE INDEX IF NOT EXISTS ux_messages_dedupe "
                    "ON messages(dedupe_key) WHERE dedupe_key IS NOT NULL"
                )
                connection.execute(
                    "CREATE UNIQUE INDEX IF NOT EXISTS ux_events_event_id "
                    "ON events(event_id)"
                )
                connection.execute(
                    "CREATE INDEX IF NOT EXISTS ix_runs_claim "
                    "ON runs(status, available_at, lease_expires_at)"
                )
                connection.execute(
                    "CREATE INDEX IF NOT EXISTS ix_events_run ON events(run_id, seq)"
                )
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS run_progress ("
                    "run_id TEXT PRIMARY KEY, session_id TEXT NOT NULL, "
                    "current_step TEXT, status TEXT, progress REAL, "
                    "partial_answer TEXT, heartbeat_at TEXT, updated_at TEXT NOT NULL)"
                )
                connection.execute(
                    "CREATE INDEX IF NOT EXISTS idx_run_progress_session "
                    "ON run_progress(session_id)"
                )
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS session_context ("
                    "session_id TEXT PRIMARY KEY, summary TEXT, "
                    "summary_upto_message_id TEXT, active_paper_id TEXT, "
                    "entities_json TEXT, last_citations_json TEXT, "
                    "turn_count INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL)"
                )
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
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS run_inbox ("
                    "id TEXT PRIMARY KEY, run_id TEXT NOT NULL, session_id TEXT NOT NULL, "
                    "mode TEXT NOT NULL, content TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'pending', "
                    "created_at TEXT NOT NULL, consumed_at TEXT)"
                )
                connection.execute(
                    "CREATE INDEX IF NOT EXISTS idx_run_inbox_pending "
                    "ON run_inbox(run_id, state)"
                )
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS uploads ("
                    "upload_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, "
                    "session_id TEXT NOT NULL, original_name TEXT NOT NULL, "
                    "bytes INTEGER NOT NULL, sha256 TEXT NOT NULL, status TEXT NOT NULL, "
                    "paper_id TEXT, run_id TEXT, error_code TEXT, error_message TEXT, "
                    "created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
                )
                connection.execute(
                    "CREATE INDEX IF NOT EXISTS idx_uploads_sha ON uploads(sha256)"
                )
                connection.execute(
                    "CREATE INDEX IF NOT EXISTS idx_uploads_user "
                    "ON uploads(user_id, created_at)"
                )

                connection.execute("PRAGMA user_version = 7")
                connection.execute(
                    "INSERT OR IGNORE INTO schema_migrations(version, applied_at) VALUES (?, ?)",
                    (2, _now()),
                )
                connection.execute(
                    "INSERT OR IGNORE INTO schema_migrations(version, applied_at) VALUES (?, ?)",
                    (3, _now()),
                )
                connection.execute(
                    "INSERT OR IGNORE INTO schema_migrations(version, applied_at) VALUES (?, ?)",
                    (4, _now()),
                )
                connection.execute(
                    "INSERT OR IGNORE INTO schema_migrations(version, applied_at) VALUES (?, ?)",
                    (5, _now()),
                )
                connection.execute(
                    "INSERT OR IGNORE INTO schema_migrations(version, applied_at) VALUES (?, ?)",
                    (6, _now()),
                )
                connection.execute(
                    "INSERT OR IGNORE INTO schema_migrations(version, applied_at) VALUES (?, ?)",
                    (7, _now()),
                )
                connection.commit()
            except Exception:
                connection.rollback()
                raise

    def health(self) -> dict[str, Any]:
        try:
            with self._connect() as connection:
                connection.execute("SELECT 1").fetchone()
                version = int(
                    connection.execute("PRAGMA user_version").fetchone()[0]
                )
            return {
                "ok": True,
                "path": str(self.path),
                "schema_version": version,
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "ok": False,
                "path": str(self.path),
                "error": f"{type(exc).__name__}: {exc}",
            }

    # ------------------------------------------------------------------
    # sessions
    # ------------------------------------------------------------------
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

    def list_sessions(self, user_id: str, limit: int = 30) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT s.*, "
                "(SELECT content FROM messages m WHERE m.session_id = s.id "
                " ORDER BY m.rowid ASC LIMIT 1) AS title, "
                "(SELECT content FROM messages m WHERE m.session_id = s.id "
                " ORDER BY m.rowid DESC LIMIT 1) AS last_message, "
                "(SELECT created_at FROM messages m WHERE m.session_id = s.id "
                " ORDER BY m.rowid DESC LIMIT 1) AS last_message_at "
                "FROM sessions s WHERE s.user_id = ? "
                "ORDER BY s.updated_at DESC LIMIT ?",
                (user_id, max(1, min(100, int(limit)))),
            ).fetchall()
        items: list[dict[str, Any]] = []
        for row in rows:
            session = self._row_to_session(row)
            item = session.to_dict()
            item.update(
                title=str(row["title"] or "")[:120],
                last_message=str(row["last_message"] or "")[:200],
                last_message_at=row["last_message_at"],
            )
            items.append(item)
        return items

    def append_inbox(
        self,
        run_id: str,
        session_id: str,
        mode: str,
        content: str,
    ) -> dict[str, Any]:
        now = _now()
        item = {
            "id": uuid.uuid4().hex,
            "run_id": run_id,
            "session_id": session_id,
            "mode": mode,
            "content": content,
            "state": "pending",
            "created_at": now,
            "consumed_at": None,
        }
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO run_inbox "
                "(id, run_id, session_id, mode, content, state, created_at, consumed_at) "
                "VALUES (?, ?, ?, ?, ?, 'pending', ?, NULL)",
                (item["id"], run_id, session_id, mode, content, now),
            )
        return item

    def consume_inbox(self, run_id: str) -> list[dict[str, Any]]:
        now = _now()
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            rows = connection.execute(
                "SELECT * FROM run_inbox WHERE run_id = ? AND state = 'pending' "
                "ORDER BY created_at ASC",
                (run_id,),
            ).fetchall()
            if rows:
                ids = [str(row["id"]) for row in rows]
                placeholders = ",".join("?" for _ in ids)
                connection.execute(
                    f"UPDATE run_inbox SET state = 'consumed', consumed_at = ? "
                    f"WHERE id IN ({placeholders})",
                    [now, *ids],
                )
            connection.commit()
            return [dict(row) for row in rows]
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def create_upload(
        self,
        *,
        upload_id: str,
        user_id: str,
        session_id: str,
        original_name: str,
        size: int,
        sha256: str,
        status: str = "stored",
    ) -> dict[str, Any]:
        now = _now()
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO uploads "
                "(upload_id, user_id, session_id, original_name, bytes, sha256, "
                "status, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    upload_id,
                    user_id,
                    session_id,
                    original_name,
                    int(size),
                    sha256,
                    status,
                    now,
                    now,
                ),
            )
        return self.get_upload(upload_id) or {}

    def get_upload(self, upload_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM uploads WHERE upload_id = ?", (upload_id,)
            ).fetchone()
        return dict(row) if row else None

    def find_upload_by_sha(
        self, sha256: str, user_id: str | None = None
    ) -> dict[str, Any] | None:
        with self._connect() as connection:
            if user_id is None:
                row = connection.execute(
                    "SELECT * FROM uploads WHERE sha256 = ? AND status = 'indexed' "
                    "ORDER BY created_at DESC LIMIT 1",
                    (sha256,),
                ).fetchone()
            else:
                row = connection.execute(
                    "SELECT * FROM uploads WHERE sha256 = ? AND user_id = ? "
                    "AND status = 'indexed' ORDER BY created_at DESC LIMIT 1",
                    (sha256, user_id),
                ).fetchone()
        return dict(row) if row else None

    def count_uploads(self, user_id: str) -> int:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS count FROM uploads WHERE user_id = ?",
                (user_id,),
            ).fetchone()
        return int(row["count"] if row else 0)

    def update_upload(
        self,
        upload_id: str,
        *,
        status: str | None = None,
        paper_id: str | None = None,
        run_id: str | None = None,
        error_code: str | None = None,
        error_message: str | None = None,
    ) -> None:
        fields = ["updated_at = ?"]
        values: list[Any] = [_now()]
        for name, value in (
            ("status", status),
            ("paper_id", paper_id),
            ("run_id", run_id),
            ("error_code", error_code),
            ("error_message", error_message),
        ):
            if value is not None:
                fields.append(f"{name} = ?")
                values.append(value)
        values.append(upload_id)
        with self._connect() as connection:
            connection.execute(
                f"UPDATE uploads SET {', '.join(fields)} WHERE upload_id = ?",
                values,
            )

    def count_active_background(self, session_id: str) -> int:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS count FROM runs WHERE session_id = ? "
                "AND lane = 'background' AND status IN ('queued', 'running')",
                (session_id,),
            ).fetchone()
        return int(row["count"] if row else 0)

    def get_session_context(self, session_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM session_context WHERE session_id = ?", (session_id,)
            ).fetchone()
        if not row:
            return None
        return {
            "session_id": row["session_id"],
            "summary": row["summary"] or "",
            "summary_upto_message_id": row["summary_upto_message_id"],
            "active_paper_id": row["active_paper_id"] or "",
            "entities": json.loads(row["entities_json"] or "[]"),
            "last_citations": json.loads(row["last_citations_json"] or "[]"),
            "turn_count": int(row["turn_count"] or 0),
            "updated_at": row["updated_at"],
        }

    @staticmethod
    def _upsert_session_context_conn(
        connection: sqlite3.Connection,
        session_id: str,
        *,
        summary: str = "",
        summary_upto_message_id: str | None = None,
        active_paper_id: str = "",
        entities: list[Any] | None = None,
        last_citations: list[str] | None = None,
        turn_count: int = 0,
        now: str | None = None,
    ) -> None:
        connection.execute(
            "INSERT INTO session_context "
            "(session_id, summary, summary_upto_message_id, active_paper_id, "
            "entities_json, last_citations_json, turn_count, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(session_id) DO UPDATE SET "
            "summary = excluded.summary, "
            "summary_upto_message_id = excluded.summary_upto_message_id, "
            "active_paper_id = excluded.active_paper_id, "
            "entities_json = excluded.entities_json, "
            "last_citations_json = excluded.last_citations_json, "
            "turn_count = excluded.turn_count, "
            "updated_at = excluded.updated_at",
            (
                session_id,
                summary,
                summary_upto_message_id,
                active_paper_id,
                json.dumps(entities or [], ensure_ascii=False),
                json.dumps(last_citations or [], ensure_ascii=False),
                max(0, int(turn_count)),
                now or _now(),
            ),
        )

    def upsert_session_context(
        self,
        session_id: str,
        *,
        summary: str = "",
        summary_upto_message_id: str | None = None,
        active_paper_id: str = "",
        entities: list[Any] | None = None,
        last_citations: list[str] | None = None,
        turn_count: int = 0,
    ) -> None:
        with self._connect() as connection:
            self._upsert_session_context_conn(
                connection,
                session_id,
                summary=summary,
                summary_upto_message_id=summary_upto_message_id,
                active_paper_id=active_paper_id,
                entities=entities,
                last_citations=last_citations,
                turn_count=turn_count,
            )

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

    # ------------------------------------------------------------------
    # messages
    # ------------------------------------------------------------------
    @staticmethod
    def _insert_message(
        connection: sqlite3.Connection,
        session_id: str,
        role: str,
        content: str,
        run_id: str | None = None,
        *,
        kind: str = "chat",
        metadata: dict[str, Any] | None = None,
        dedupe_key: str | None = None,
        now: str | None = None,
    ) -> tuple[str, bool]:
        if dedupe_key:
            existing = connection.execute(
                "SELECT id FROM messages WHERE dedupe_key = ?", (dedupe_key,)
            ).fetchone()
            if existing:
                return str(existing["id"]), False
        message_id = uuid.uuid4().hex
        created_at = now or _now()
        connection.execute(
            "INSERT INTO messages "
            "(id, session_id, role, content, run_id, kind, metadata_json, dedupe_key, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                message_id,
                session_id,
                role,
                content,
                run_id,
                kind,
                json.dumps(metadata or {}, ensure_ascii=False),
                dedupe_key,
                created_at,
            ),
        )
        return message_id, True

    def append_message(
        self,
        session_id: str,
        role: str,
        content: str,
        run_id: str | None = None,
        *,
        kind: str = "chat",
        metadata: dict[str, Any] | None = None,
        dedupe_key: str | None = None,
    ) -> str:
        with self._connect() as connection:
            message_id, _ = self._insert_message(
                connection,
                session_id,
                role,
                content,
                run_id,
                kind=kind,
                metadata=metadata,
                dedupe_key=dedupe_key,
            )
        return message_id

    def list_messages(self, session_id: str) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id, role, content, run_id, kind, metadata_json, created_at FROM messages "
                "WHERE session_id = ? ORDER BY rowid ASC",
                (session_id,),
            ).fetchall()
        return [self._row_to_message(row) for row in rows]

    # ------------------------------------------------------------------
    # runs / commands
    # ------------------------------------------------------------------
    def accept_submit(
        self,
        *,
        session_id: str,
        user_id: str,
        command_id: str,
        command_type: str,
        payload: dict[str, Any],
        run_type: str,
        kind: RunKind,
        lane: RunLane,
        user_message: str,
        config_snapshot: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any], Run, bool]:
        """Atomically accept submit_query and create its run.

        Returns (response, run, created). If the command already exists, returns the
        existing response with the current run status and created=False.
        """

        now = _now()
        fingerprint = payload_fingerprint(command_type, payload)
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")

            existing = connection.execute(
                "SELECT * FROM commands WHERE command_id = ?", (command_id,)
            ).fetchone()
            if existing is not None:
                existing_user = str(existing["user_id"] or "")
                if existing["session_id"] != session_id or (
                    existing_user and existing_user != user_id
                ):
                    raise CommandOwnershipError("command_id 属于其他会话")
                existing_hash = str(existing["payload_hash"] or "")
                if existing_hash and existing_hash != fingerprint:
                    raise CommandConflictError("同一 command_id 使用了不同 payload")
                response = json.loads(existing["response_json"] or "{}")
                run = self._get_run_conn(connection, str(existing["run_id"] or ""))
                if run is not None:
                    response.update(
                        run_id=run.id,
                        status=run.status.value,
                        kind=run.kind.value,
                        lane=run.lane.value,
                    )
                connection.commit()
                return response, run, False

            session = connection.execute(
                "SELECT * FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()
            if session is None:
                raise KeyError(f"session not found: {session_id}")
            if str(session["user_id"]) != user_id:
                raise CommandOwnershipError("无权访问该会话")

            if lane is RunLane.FOREGROUND:
                active = connection.execute(
                    "SELECT id FROM runs WHERE session_id = ? AND lane = 'foreground' "
                    "AND status IN ('queued', 'running') ORDER BY created_at ASC LIMIT 1",
                    (session_id,),
                ).fetchone()
                if active is not None:
                    raise ActiveRunConflictError(str(active["id"]))

            run_id = uuid.uuid4().hex
            response = {
                "command_id": command_id,
                "run_id": run_id,
                "status": RunStatus.QUEUED.value,
                "kind": kind.value,
                "lane": lane.value,
            }
            connection.execute(
                "INSERT INTO runs "
                "(id, session_id, command_id, type, status, kind, lane, input_json, "
                "config_json, cancel_requested, attempt, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 1, ?)",
                (
                    run_id,
                    session_id,
                    command_id,
                    run_type,
                    RunStatus.QUEUED.value,
                    kind.value,
                    lane.value,
                    json.dumps(payload, ensure_ascii=False),
                    json.dumps(config_snapshot, ensure_ascii=False)
                    if config_snapshot is not None
                    else None,
                    now,
                ),
            )
            connection.execute(
                "INSERT INTO commands "
                "(command_id, user_id, session_id, run_id, type, payload_hash, response_json, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    command_id,
                    user_id,
                    session_id,
                    run_id,
                    command_type,
                    fingerprint,
                    json.dumps(response, ensure_ascii=False),
                    now,
                ),
            )

            message_id, _ = self._insert_message(
                connection,
                session_id,
                "user",
                user_message,
                run_id,
                kind="chat",
                metadata={"command_type": command_type},
                dedupe_key=f"user:{command_id}",
                now=now,
            )
            self._append_event_conn(
                connection,
                session_id,
                "message.created",
                {
                    "message": {
                        "id": message_id,
                        "role": "user",
                        "content": user_message,
                        "run_id": run_id,
                        "kind": "chat",
                        "metadata": {"command_type": command_type},
                        "created_at": now,
                    }
                },
                run_id,
                now=now,
            )
            self._append_event_conn(
                connection,
                session_id,
                "run.queued",
                {
                    "run_id": run_id,
                    "type": run_type,
                    "kind": kind.value,
                    "lane": lane.value,
                    "input": payload,
                },
                run_id,
                now=now,
            )
            if lane is RunLane.FOREGROUND:
                connection.execute(
                    "UPDATE sessions SET status = 'active', active_run_id = ?, updated_at = ? "
                    "WHERE id = ?",
                    (run_id, now, session_id),
                )
            else:
                connection.execute(
                    "UPDATE sessions SET updated_at = ? WHERE id = ?", (now, session_id)
                )

            connection.commit()
            run = self._get_run_conn(connection, run_id)
            if run is None:
                raise RuntimeError("run insert did not persist")
            return response, run, True
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def create_run(
        self,
        session_id: str,
        command_id: str,
        run_type: str,
        payload: dict[str, Any],
        *,
        kind: RunKind = RunKind.CHAT,
        lane: RunLane = RunLane.FOREGROUND,
    ) -> Run:
        """Compatibility helper; prefer accept_submit for new commands."""

        now = _now()
        run = Run(
            id=uuid.uuid4().hex,
            session_id=session_id,
            command_id=command_id,
            type=run_type,
            status=RunStatus.QUEUED,
            kind=kind,
            lane=lane,
            input=payload,
            created_at=now,
        )
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO runs "
                "(id, session_id, command_id, type, status, kind, lane, input_json, "
                "cancel_requested, attempt, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, 1, ?)",
                (
                    run.id,
                    run.session_id,
                    run.command_id,
                    run.type,
                    run.status.value,
                    run.kind.value,
                    run.lane.value,
                    json.dumps(payload, ensure_ascii=False),
                    now,
                ),
            )
        return run

    def _get_run_conn(self, connection: sqlite3.Connection, run_id: str) -> Run | None:
        row = connection.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        return self._row_to_run(row) if row else None

    def get_run(self, run_id: str) -> Run | None:
        with self._connect() as connection:
            return self._get_run_conn(connection, run_id)

    def get_command_record(self, command_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM commands WHERE command_id = ?", (command_id,)
            ).fetchone()
        return dict(row) if row else None

    def get_command(self, command_id: str) -> dict[str, Any] | None:
        record = self.get_command_record(command_id)
        if record is None:
            return None
        return json.loads(record.get("response_json") or "{}")

    def record_command(
        self,
        command_id: str,
        session_id: str,
        run_id: str,
        run_type: str,
        response: dict[str, Any],
        *,
        user_id: str = "",
        payload_hash: str = "",
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                "INSERT OR IGNORE INTO commands "
                "(command_id, user_id, session_id, run_id, type, payload_hash, response_json, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    command_id,
                    user_id,
                    session_id,
                    run_id,
                    run_type,
                    payload_hash,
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
        error_code: str | None = None,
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
        if error_code is not None:
            fields.append("error_code = ?")
            values.append(error_code)
        if started:
            fields.append("started_at = ?")
            values.append(_now())
        if finished:
            fields.append("finished_at = ?")
            values.append(_now())
        values.append(run_id)
        with self._connect() as connection:
            connection.execute(f"UPDATE runs SET {', '.join(fields)} WHERE id = ?", values)

    def request_cancel(self, run_id: str) -> Run | None:
        """Set cancel_requested atomically and return the latest run state.

        For a running run, run.cancelling is written in the same transaction so a
        fast worker cannot emit run.cancelled before the cancelling intent.
        """

        now = _now()
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            run = self._get_run_conn(connection, run_id)
            if run is None:
                connection.rollback()
                return None
            if not run.status.terminal:
                connection.execute(
                    "UPDATE runs SET cancel_requested = 1 WHERE id = ?", (run_id,)
                )
                run = self._get_run_conn(connection, run_id)
                if run is not None and run.status is RunStatus.RUNNING:
                    self._append_event_conn(
                        connection,
                        run.session_id,
                        "run.cancelling",
                        {
                            "run_id": run.id,
                            "kind": run.kind.value,
                            "lane": run.lane.value,
                        },
                        run.id,
                        now=now,
                    )
            connection.commit()
            return run
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def start_run(self, run_id: str) -> Run | None:
        """Move queued -> running and emit run.started atomically."""

        now = _now()
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            run = self._get_run_conn(connection, run_id)
            if run is None or run.status is not RunStatus.QUEUED:
                connection.rollback()
                return None
            connection.execute(
                "UPDATE runs SET status = ?, started_at = ?, heartbeat_at = ? WHERE id = ?",
                (RunStatus.RUNNING.value, now, now, run.id),
            )
            connection.execute(
                "INSERT INTO run_progress "
                "(run_id, session_id, current_step, status, progress, partial_answer, "
                "heartbeat_at, updated_at) VALUES (?, ?, 'start', 'running', 0, NULL, ?, ?) "
                "ON CONFLICT(run_id) DO UPDATE SET "
                "status = 'running', heartbeat_at = excluded.heartbeat_at, "
                "updated_at = excluded.updated_at",
                (run.id, run.session_id, now, now),
            )
            self._append_event_conn(
                connection,
                run.session_id,
                "run.started",
                {
                    "run_id": run.id,
                    "type": run.type,
                    "kind": run.kind.value,
                    "lane": run.lane.value,
                    "input": run.input,
                },
                run.id,
                now=now,
            )
            connection.commit()
            return self._get_run_conn(connection, run.id)
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def update_run_progress(
        self,
        run_id: str,
        session_id: str,
        *,
        current_step: str | None = None,
        status: str | None = None,
        progress: float | None = None,
        partial_answer: str | None = None,
    ) -> None:
        now = _now()
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO run_progress "
                "(run_id, session_id, current_step, status, progress, partial_answer, "
                "heartbeat_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(run_id) DO UPDATE SET "
                "current_step = COALESCE(excluded.current_step, run_progress.current_step), "
                "status = COALESCE(excluded.status, run_progress.status), "
                "progress = COALESCE(excluded.progress, run_progress.progress), "
                "partial_answer = COALESCE(excluded.partial_answer, run_progress.partial_answer), "
                "heartbeat_at = excluded.heartbeat_at, "
                "updated_at = excluded.updated_at",
                (
                    run_id,
                    session_id,
                    current_step,
                    status,
                    progress,
                    partial_answer,
                    now,
                    now,
                ),
            )

    def get_run_progress(self, run_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM run_progress WHERE run_id = ?", (run_id,)
            ).fetchone()
        return dict(row) if row else None

    def finish_run(
        self,
        run_id: str,
        status: RunStatus | str,
        *,
        result: dict[str, Any] | None = None,
        error: str | None = None,
        error_code: str | None = None,
        message: dict[str, Any] | None = None,
        event_type: str = "run.completed",
        event_data: dict[str, Any] | None = None,
        alias_event_type: str | None = None,
        context_update: dict[str, Any] | None = None,
    ) -> bool:
        """Finalize a run exactly once, atomically with message and terminal event."""

        terminal = status.value if isinstance(status, RunStatus) else str(status)
        now = _now()
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            run = self._get_run_conn(connection, run_id)
            if run is None or run.status.terminal:
                connection.rollback()
                return False

            message_id: str | None = None
            if message is not None:
                message_id, created = self._insert_message(
                    connection,
                    run.session_id,
                    str(message.get("role") or "assistant"),
                    str(message.get("content") or ""),
                    run.id,
                    kind=str(message.get("kind") or "chat"),
                    metadata=message.get("metadata"),
                    dedupe_key=message.get("dedupe_key"),
                    now=now,
                )
                if created:
                    self._append_event_conn(
                        connection,
                        run.session_id,
                        "message.created",
                        {
                            "message": {
                                "id": message_id,
                                "role": str(message.get("role") or "assistant"),
                                "content": str(message.get("content") or ""),
                                "run_id": run.id,
                                "kind": str(message.get("kind") or "chat"),
                                "metadata": message.get("metadata") or {},
                                "created_at": now,
                            }
                        },
                        run.id,
                        now=now,
                    )

            if context_update:
                context_payload = dict(context_update)
                if message_id is not None:
                    context_payload["summary_upto_message_id"] = message_id
                self._upsert_session_context_conn(
                    connection,
                    run.session_id,
                    summary=str(context_payload.get("summary") or ""),
                    summary_upto_message_id=context_payload.get("summary_upto_message_id"),
                    active_paper_id=str(context_update.get("active_paper_id") or ""),
                    entities=context_update.get("entities") or [],
                    last_citations=context_update.get("last_citations") or [],
                    turn_count=int(context_update.get("turn_count") or 0),
                    now=now,
                )

            payload: dict[str, Any] = {
                "run_id": run.id,
                "status": terminal,
                "kind": run.kind.value,
                "lane": run.lane.value,
            }
            if message_id is not None:
                payload["message_id"] = message_id
            if event_data:
                payload.update(event_data)

            self._append_event_conn(
                connection, run.session_id, event_type, payload, run.id, now=now
            )
            if alias_event_type:
                self._append_event_conn(
                    connection, run.session_id, alias_event_type, payload, run.id, now=now
                )

            if run.lane is RunLane.FOREGROUND:
                connection.execute(
                    "UPDATE sessions SET status = 'idle', active_run_id = NULL, updated_at = ? "
                    "WHERE id = ? AND active_run_id = ?",
                    (now, run.session_id, run.id),
                )

            fields = [
                "status = ?",
                "result_json = ?",
                "error = ?",
                "error_code = ?",
                "finished_at = ?",
                "lease_owner = NULL",
                "lease_expires_at = NULL",
                "heartbeat_at = NULL",
            ]
            values: list[Any] = [
                terminal,
                json.dumps(result, ensure_ascii=False) if result is not None else None,
                error,
                error_code,
                now,
            ]
            if result:
                if result.get("prompt_id"):
                    fields.append("prompt_id = ?")
                    values.append(str(result["prompt_id"]))
                if result.get("prompt_version"):
                    fields.append("prompt_version = ?")
                    values.append(str(result["prompt_version"]))
                if result.get("index_snapshot_id"):
                    fields.append("index_snapshot_id = ?")
                    values.append(str(result["index_snapshot_id"]))
            values.extend([run.id, RunStatus.COMPLETED.value, RunStatus.FAILED.value, RunStatus.CANCELLED.value])
            connection.execute(
                f"UPDATE runs SET {', '.join(fields)} "
                "WHERE id = ? AND status NOT IN (?, ?, ?)",
                values,
            )
            connection.execute(
                "UPDATE run_progress SET status = ?, updated_at = ? WHERE run_id = ?",
                (terminal, now, run.id),
            )
            connection.commit()
            return True
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    # ------------------------------------------------------------------
    # events
    # ------------------------------------------------------------------
    def _append_event_conn(
        self,
        connection: sqlite3.Connection,
        session_id: str,
        event_type: str,
        data: dict[str, Any],
        run_id: str | None = None,
        *,
        now: str | None = None,
    ) -> Event:
        created_at = now or _now()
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
            created_at=created_at,
        )
        connection.execute(
            "UPDATE sessions SET last_seq = ?, updated_at = ? WHERE id = ?",
            (seq, created_at, session_id),
        )
        connection.execute(
            "INSERT INTO events "
            "(session_id, seq, event_id, run_id, type, event_version, durable, data_json, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                event.session_id,
                event.seq,
                event.event_id,
                event.run_id,
                event.type,
                event.event_version,
                1 if event.durable else 0,
                json.dumps(event.data, ensure_ascii=False),
                event.created_at,
            ),
        )
        return event

    def append_event(
        self,
        session_id: str,
        event_type: str,
        data: dict[str, Any],
        run_id: str | None = None,
    ) -> Event:
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            event = self._append_event_conn(connection, session_id, event_type, data, run_id)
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

    # ------------------------------------------------------------------
    # snapshot / recovery
    # ------------------------------------------------------------------
    def snapshot(self, session_id: str) -> dict[str, Any] | None:
        connection = self._connect()
        try:
            connection.execute("BEGIN")
            session_row = connection.execute(
                "SELECT * FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()
            if session_row is None:
                connection.rollback()
                return None
            session = self._row_to_session(session_row)

            message_rows = connection.execute(
                "SELECT id, role, content, run_id, kind, metadata_json, created_at "
                "FROM messages WHERE session_id = ? ORDER BY rowid ASC",
                (session_id,),
            ).fetchall()
            run_rows = connection.execute(
                "SELECT * FROM runs WHERE session_id = ? ORDER BY created_at DESC LIMIT 20",
                (session_id,),
            ).fetchall()
            active_background_rows = connection.execute(
                "SELECT * FROM runs WHERE session_id = ? AND lane = 'background' "
                "AND status IN ('queued', 'running') ORDER BY created_at ASC",
                (session_id,),
            ).fetchall()
            progress_rows = connection.execute(
                "SELECT * FROM run_progress WHERE session_id = ?", (session_id,)
            ).fetchall()
            context_row = connection.execute(
                "SELECT * FROM session_context WHERE session_id = ?", (session_id,)
            ).fetchone()

            active_run = None
            if session.active_run_id:
                active_row = connection.execute(
                    "SELECT * FROM runs WHERE id = ?", (session.active_run_id,)
                ).fetchone()
                active_run = self._row_to_run(active_row) if active_row else None

            runs = [self._row_to_run(row) for row in run_rows]
            payload = {
                "session": session.to_dict(),
                "messages": [self._row_to_message(row) for row in message_rows],
                "runs": [run.to_dict() for run in runs],
                "active_run": active_run.to_dict() if active_run else None,
                "active_foreground_run": active_run.to_dict() if active_run else None,
                "active_background_runs": [
                    self._row_to_run(row).to_dict() for row in active_background_rows
                ],
                "run_progress": {
                    str(row["run_id"]): dict(row) for row in progress_rows
                },
                "context": (
                    {
                        "session_id": context_row["session_id"],
                        "summary": context_row["summary"] or "",
                        "summary_upto_message_id": context_row["summary_upto_message_id"],
                        "active_paper_id": context_row["active_paper_id"] or "",
                        "entities": json.loads(context_row["entities_json"] or "[]"),
                        "last_citations": json.loads(
                            context_row["last_citations_json"] or "[]"
                        ),
                        "turn_count": int(context_row["turn_count"] or 0),
                        "updated_at": context_row["updated_at"],
                    }
                    if context_row
                    else None
                ),
                "last_seq": session.last_seq,
                "has_more_messages": False,
                "next_before": None,
            }
            connection.commit()
            return payload
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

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
                        "UPDATE runs SET status = ?, started_at = NULL, "
                        "lease_owner = NULL, lease_expires_at = NULL, heartbeat_at = NULL "
                        "WHERE id = ?",
                        (RunStatus.QUEUED.value, run.id),
                    )
                tasks.append(Task(run_id=run.id, session_id=run.session_id, type=run.type, input=run.input))
        return tasks

    # ------------------------------------------------------------------
    # row mappers
    # ------------------------------------------------------------------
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
            kind=RunKind(row["kind"] or RunKind.CHAT.value),
            lane=RunLane(row["lane"] or RunLane.FOREGROUND.value),
            input=json.loads(row["input_json"] or "{}"),
            result=json.loads(row["result_json"]) if row["result_json"] else None,
            error=row["error"],
            error_code=row["error_code"],
            cancel_requested=bool(row["cancel_requested"]),
            attempt=int(row["attempt"] or 1),
            available_at=row["available_at"],
            lease_owner=row["lease_owner"],
            lease_expires_at=row["lease_expires_at"],
            heartbeat_at=row["heartbeat_at"],
            config=json.loads(row["config_json"]) if row["config_json"] else None,
            prompt_id=str(row["prompt_id"] or ""),
            prompt_version=str(row["prompt_version"] or ""),
            index_snapshot_id=str(row["index_snapshot_id"] or ""),
            created_at=row["created_at"],
            started_at=row["started_at"],
            finished_at=row["finished_at"],
        )

    @staticmethod
    def _row_to_message(row: sqlite3.Row) -> dict[str, Any]:
        metadata = row["metadata_json"]
        return {
            "id": row["id"],
            "role": row["role"],
            "content": row["content"],
            "run_id": row["run_id"],
            "kind": row["kind"] or "chat",
            "metadata": json.loads(metadata) if metadata else {},
            "created_at": row["created_at"],
        }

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
            event_version=int(row["event_version"] or 1),
            durable=bool(row["durable"]),
        )
