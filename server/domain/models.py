"""领域模型：会话、运行、事件、任务、答案结果。

这一层不依赖 FastAPI、SQLite、Redis 或 rag 包，方便替换和测试。
"""

from __future__ import annotations

import hashlib
import json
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


class RunKind(str, Enum):
    CHAT = "chat"
    TASK = "task"


class RunLane(str, Enum):
    FOREGROUND = "foreground"
    BACKGROUND = "background"


class CommandOwnershipError(Exception):
    """命令属于其他用户或会话。"""


class CommandConflictError(Exception):
    """同一个 command_id 被不同 payload 复用。"""


class ActiveRunConflictError(Exception):
    """会话已有非终态 foreground run。"""


def payload_fingerprint(command_type: str, payload: dict[str, Any]) -> str:
    """命令幂等指纹：只包含 type 和 payload，不包含 command_id。"""

    canonical = json.dumps(
        {"type": command_type, "payload": payload},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(slots=True)
class Session:
    id: str
    user_id: str
    status: str = "idle"  # idle | active（只反映前台 run）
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
    kind: RunKind = RunKind.CHAT
    lane: RunLane = RunLane.FOREGROUND
    input: dict[str, Any] = field(default_factory=dict)
    result: dict[str, Any] | None = None
    error: str | None = None
    error_code: str | None = None
    cancel_requested: bool = False
    attempt: int = 1
    available_at: str | None = None
    lease_owner: str | None = None
    lease_expires_at: str | None = None
    heartbeat_at: str | None = None
    config: dict[str, Any] | None = None
    prompt_id: str = ""
    prompt_version: str = ""
    index_snapshot_id: str = ""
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
            "kind": self.kind.value,
            "lane": self.lane.value,
            "input": self.input,
            "result": self.result,
            "error": self.error,
            "error_code": self.error_code,
            "cancel_requested": self.cancel_requested,
            "attempt": self.attempt,
            "available_at": self.available_at,
            "lease_owner": self.lease_owner,
            "lease_expires_at": self.lease_expires_at,
            "heartbeat_at": self.heartbeat_at,
            "config": self.config,
            "prompt_id": self.prompt_id,
            "prompt_version": self.prompt_version,
            "index_snapshot_id": self.index_snapshot_id,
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
    event_version: int = 1
    durable: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "event_version": self.event_version,
            "session_id": self.session_id,
            "seq": self.seq,
            "run_id": self.run_id,
            "type": self.type,
            "durable": self.durable,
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
    prompt_id: str = "answer"
    prompt_version: str = "v4"
    prompt_hash: str = ""
    retrieval_query: str = ""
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
            "prompt_id": self.prompt_id,
            "prompt_version": self.prompt_version,
            "prompt_hash": self.prompt_hash,
            "retrieval_query": self.retrieval_query,
            "retrieved": self.retrieved,
            "context_chars": self.context_chars,
        }
