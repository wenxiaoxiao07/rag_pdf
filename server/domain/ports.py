"""端口协议：services 只依赖这些接口，不关心 SQLite/Redis/rag 实现。"""

from __future__ import annotations

from typing import Any, Callable, Protocol

from .models import AnswerResult, Event, Run, RunKind, RunLane, RunStatus, Session, Task


class Store(Protocol):
    def create_session(self, user_id: str) -> Session: ...
    def get_session(self, session_id: str) -> Session | None: ...
    def list_sessions(self, user_id: str, limit: int = 30) -> list[dict[str, Any]]: ...
    def count_active_background(self, session_id: str) -> int: ...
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
    ) -> dict[str, Any]: ...
    def get_upload(self, upload_id: str) -> dict[str, Any] | None: ...
    def find_upload_by_sha(
        self, sha256: str, user_id: str | None = None
    ) -> dict[str, Any] | None: ...
    def count_uploads(self, user_id: str) -> int: ...
    def update_upload(
        self,
        upload_id: str,
        *,
        status: str | None = None,
        paper_id: str | None = None,
        run_id: str | None = None,
        error_code: str | None = None,
        error_message: str | None = None,
    ) -> None: ...
    def append_inbox(
        self,
        run_id: str,
        session_id: str,
        mode: str,
        content: str,
    ) -> dict[str, Any]: ...
    def consume_inbox(self, run_id: str) -> list[dict[str, Any]]: ...
    def get_session_context(self, session_id: str) -> dict[str, Any] | None: ...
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
    ) -> None: ...
    def set_session_active(self, session_id: str, run_id: str) -> None: ...
    def clear_session_active(self, session_id: str, run_id: str | None = None) -> None: ...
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
    ) -> str: ...
    def list_messages(self, session_id: str) -> list[dict[str, Any]]: ...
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
    ) -> tuple[dict[str, Any], Run, bool]: ...
    def create_run(
        self,
        session_id: str,
        command_id: str,
        run_type: str,
        payload: dict[str, Any],
        *,
        kind: RunKind = RunKind.CHAT,
        lane: RunLane = RunLane.FOREGROUND,
    ) -> Run: ...
    def get_run(self, run_id: str) -> Run | None: ...
    def get_command_record(self, command_id: str) -> dict[str, Any] | None: ...
    def get_command(self, command_id: str) -> dict[str, Any] | None: ...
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
    ) -> None: ...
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
    ) -> None: ...
    def request_cancel(self, run_id: str) -> Run | None: ...
    def start_run(self, run_id: str) -> Run | None: ...
    def update_run_progress(
        self,
        run_id: str,
        session_id: str,
        *,
        current_step: str | None = None,
        status: str | None = None,
        progress: float | None = None,
        partial_answer: str | None = None,
    ) -> None: ...
    def get_run_progress(self, run_id: str) -> dict[str, Any] | None: ...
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
    ) -> bool: ...
    def append_event(
        self,
        session_id: str,
        event_type: str,
        data: dict[str, Any],
        run_id: str | None = None,
    ) -> Event: ...
    def list_events(self, session_id: str, after: int = 0, limit: int = 200) -> list[Event]: ...
    def snapshot(self, session_id: str) -> dict[str, Any] | None: ...
    def recover_incomplete_runs(self) -> list[Task]: ...


class TaskQueue(Protocol):
    def put(self, task: Task) -> None: ...
    def get(self, timeout: float | None = None) -> Task | None: ...
    def claim(
        self,
        worker_id: str | None = None,
        lease_seconds: int | None = None,
    ) -> Task | None: ...
    def extend(
        self,
        run_id: str,
        lease_seconds: int | None = None,
        worker_id: str | None = None,
    ) -> bool: ...
    def ack(self, run_id: str) -> None: ...
    def nack(self, run_id: str, error: str, retry_after: float = 1.0) -> str: ...
    def size(self) -> int: ...


class AnswerUnit(Protocol):
    def run(
        self,
        query: str,
        *,
        top_k: int,
        paper_id: str,
        year: int,
        section: str,
        keyword: str = "",
        neighbors: int = 0,
        use_parents: bool = True,
        history: list[dict[str, Any]] | None = None,
        summary: str | None = None,
        retrieval_query: str | None = None,
        task_type: str = "",
        paper_ids: list[str] | None = None,
        upload_id: str = "",
        poll_inbox: Callable[[], list[dict[str, Any]]] | None = None,
        emit: Callable[[str, dict[str, Any]], None] | None = None,
        cancel_check: Callable[[], bool] | None = None,
    ) -> AnswerResult: ...
