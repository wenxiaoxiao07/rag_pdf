"""后端配置。"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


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
    queue_backend: str = os.environ.get("SERVER_QUEUE_BACKEND", "sqlite")
    lease_seconds: int = int(os.environ.get("SERVER_LEASE_SECONDS", "60"))
    max_attempts: int = int(os.environ.get("SERVER_MAX_ATTEMPTS", "2"))
    max_background_runs: int = int(os.environ.get("SERVER_MAX_BACKGROUND_RUNS", "2"))

    @classmethod
    def from_app_config(cls, config: Any) -> "Settings":
        """Compatibility view over the typed AppConfig."""

        return cls(
            db_path=Path(config.storage.db_path),
            index_dir=Path(config.storage.index_dir),
            cors_origins=list(config.server.cors_origins),
            sse_poll_seconds=float(config.server.sse_poll_seconds),
            worker_poll_seconds=float(config.server.worker_poll_seconds),
            rate_limit_per_minute=int(config.server.rate_limit_per_minute),
            start_worker=bool(config.server.start_worker),
            host=str(config.server.host),
            port=int(config.server.port),
            queue_backend=str(config.runtime.queue_backend),
            lease_seconds=int(config.runtime.lease_seconds),
            max_attempts=int(config.runtime.max_attempts),
            max_background_runs=int(config.runtime.max_background_runs),
        )
