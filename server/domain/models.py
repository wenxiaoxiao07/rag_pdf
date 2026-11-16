"""领域模型：会话、运行、事件、任务、答案结果。

这一层不依赖 FastAPI、SQLite、Redis 或 rag 包，方便替换和测试。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class RunStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"

    @property
    def terminal(self) -> bool:
        return self in {self.COMPLETED, self.FAILED, self.CANCELLED}


@dataclass(slots=True)
class Session:
    id: str
    user_id: str
    status: str = "idle"  # idle | active
    active_run_id: str | None = None
    last_seq: int = 0
    created_at: str = ""
    updated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "status": self.status,
            "active_run_id": self.active_run_id,
            "last_seq": self.last_seq,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass(slots=True)
class Run:
    id: str
    session_id: str
    command_id: str
    type: str
    status: RunStatus
    input: dict[str, Any] = field(default_factory=dict)
    result: dict[str, Any] | None = None
    error: str | None = None
    cancel_requested: bool = False
    created_at: str = ""
    started_at: str | None = None
    finished_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "session_id": self.session_id,
            "command_id": self.command_id,
            "type": self.type,
            "status": self.status.value,
            "input": self.input,
            "result": self.result,
            "error": self.error,
            "cancel_requested": self.cancel_requested,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
        }


@dataclass(slots=True)
class Event:
    event_id: str
    session_id: str
    seq: int
    run_id: str | None
    type: str
    data: dict[str, Any]
    created_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "session_id": self.session_id,
            "seq": self.seq,
            "run_id": self.run_id,
            "type": self.type,
            "data": self.data,
            "created_at": self.created_at,
        }


@dataclass(slots=True)
class Task:
    run_id: str
    session_id: str
    type: str
    input: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class AnswerResult:
    """执行层返回给 worker 的结构化答案。"""

    answer: str
    citations: list[str] = field(default_factory=list)
    invalid_citations: list[str] = field(default_factory=list)
    sources: list[dict[str, Any]] = field(default_factory=list)
    provider: str = ""
    model: str = ""
    context: str = ""
    retrieved: int = 0
    context_chars: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "answer": self.answer,
            "citations": list(self.citations),
            "invalid_citations": list(self.invalid_citations),
            "sources": list(self.sources),
            "provider": self.provider,
            "model": self.model,
            "retrieved": self.retrieved,
            "context_chars": self.context_chars,
        }
