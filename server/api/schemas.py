"""API 请求模型。"""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field


class CreateSessionRequest(BaseModel):
    user_id: str | None = None


class CommandRequest(BaseModel):
    command_id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    type: Literal[
        "submit_query",
        "submit_task",
        "steer_run",
        "interrupt_run",
        "cancel_run",
    ]
    payload: dict[str, Any] = Field(default_factory=dict)
