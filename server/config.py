"""后端配置。"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _cors_origins() -> list[str]:
    raw = os.environ.get("SERVER_CORS_ORIGINS", "*")
    return [item.strip() for item in raw.split(",") if item.strip()]


@dataclass(slots=True)
class Settings:
    db_path: Path = PROJECT_ROOT / "data" / "server.sqlite3"
    index_dir: Path = PROJECT_ROOT / "data" / "index"
    cors_origins: list[str] = field(default_factory=_cors_origins)
    sse_poll_seconds: float = float(os.environ.get("SERVER_SSE_POLL_SECONDS", "0.5"))
    worker_poll_seconds: float = float(os.environ.get("SERVER_WORKER_POLL_SECONDS", "0.5"))
    rate_limit_per_minute: int = int(os.environ.get("SERVER_RATE_LIMIT_PER_MINUTE", "120"))
    start_worker: bool = os.environ.get("SERVER_START_WORKER", "1") == "1"
    host: str = os.environ.get("SERVER_HOST", "127.0.0.1")
    port: int = int(os.environ.get("SERVER_PORT", "8000"))
