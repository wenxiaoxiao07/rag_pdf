"""Small, dependency-free step recorder for the RAG pipeline.

``answer_question`` emits step events through the same callback used for
retrieval events. Keeping this helper inside ``rag`` means the core does not
depend on the server or the assistant package.
"""

from __future__ import annotations

import time
from contextlib import contextmanager
from typing import Any, Callable, Iterator

Emit = Callable[[str, dict[str, Any]], None]


class StepRecorder:
    def __init__(self, emit: Emit | None) -> None:
        self.emit = emit
        self._counts: dict[str, int] = {}

    def _step_id(self, name: str) -> str:
        count = self._counts.get(name, 0) + 1
        self._counts[name] = count
        return name if count == 1 else f"{name}#{count}"

    @contextmanager
    def step(
        self,
        name: str,
        *,
        kind: str = "pipeline",
        data: dict[str, Any] | None = None,
    ) -> Iterator[None]:
        if self.emit is None:
            yield
            return

        step_id = self._step_id(name)
        base = {
            "step_id": step_id,
            "name": name,
            "kind": kind,
            "status": "running",
            **(data or {}),
        }
        self.emit("step.started", base)
        started = time.perf_counter()
        try:
            yield
        except Exception as exc:
            failed = {
                **base,
                "status": "failed",
                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                "error_type": type(exc).__name__,
                "error": str(exc),
            }
            self.emit("step.failed", failed)
            raise
        else:
            completed = {
                **base,
                "status": "completed",
                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            }
            self.emit("step.completed", completed)
