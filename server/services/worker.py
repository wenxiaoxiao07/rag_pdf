"""执行层 worker：消费任务、执行 AnswerUnit、写结果、发事件。

worker 与 web 进程解耦；MVP 是进程内线程，后续可替换为 Redis/Celery worker。
"""

from __future__ import annotations

import logging
import threading
from typing import Any, Callable

from assistant.context import build_history
from server.domain.models import AnswerResult, Run, RunKind, RunStatus, Task
from server.domain.ports import AnswerUnit, Store, TaskQueue

logger = logging.getLogger(__name__)


class Worker:
    def __init__(
        self,
        store: Store,
        queue: TaskQueue,
        answer_unit: AnswerUnit,
        *,
        poll_seconds: float = 0.5,
    ) -> None:
        self.store = store
        self.queue = queue
        self.answer_unit = answer_unit
        self.poll_seconds = poll_seconds
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="rag-worker", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=timeout)
            self._thread = None

    def _loop(self) -> None:
        while not self._stop.is_set():
            task = self.queue.get(timeout=self.poll_seconds)
            if task is None:
                continue
            try:
                self.process(task)
            except Exception:  # noqa: BLE001
                logger.exception("worker task failed: %s", task.run_id)

    def process(self, task: Task) -> None:
        run = self.store.get_run(task.run_id)
        if run is None or run.status.terminal:
            return

        if run.cancel_requested:
            self._finish_cancelled(run, "cancelled_before_start")
            return

        started = self.store.start_run(run.id)
        if started is None:
            return
        run = started
        if run.cancel_requested:
            self._finish_cancelled(run, "cancelled_before_start")
            return

        def emit(event_type: str, data: dict[str, Any]) -> None:
            self.store.append_event(run.session_id, event_type, data, run.id)
            if event_type.startswith("step."):
                progress = data.get("progress")
                self.store.update_run_progress(
                    run.id,
                    run.session_id,
                    current_step=str(data.get("name") or data.get("step_id") or ""),
                    status=str(data.get("status") or ""),
                    progress=float(progress) if progress is not None else None,
                )

        def cancel_check() -> bool:
            current = self.store.get_run(run.id)
            return bool(current and current.cancel_requested)

        history = build_history(
            self.store.list_messages(run.session_id),
            exclude_run_id=run.id,
        )
        try:
            result: AnswerResult = self.answer_unit.run(
                str(run.input.get("query") or ""),
                top_k=int(run.input.get("top_k", 6)),
                paper_id=str(run.input.get("paper_id") or ""),
                year=int(run.input.get("year", 0) or 0),
                section=str(run.input.get("section") or ""),
                keyword=str(run.input.get("keyword") or ""),
                neighbors=int(run.input.get("neighbors", 0) or 0),
                use_parents=bool(run.input.get("use_parents", True)),
                history=history,
                emit=emit,
                cancel_check=cancel_check,
            )
        except Exception as exc:  # noqa: BLE001
            if cancel_check():
                self._finish_cancelled(run, "cancelled_during_run")
                return
            message = f"{type(exc).__name__}: {exc}"
            self.store.finish_run(
                run.id,
                RunStatus.FAILED,
                error=message,
                error_code=type(exc).__name__,
                event_type="run.failed",
                event_data={
                    "run_id": run.id,
                    "kind": run.kind.value,
                    "lane": run.lane.value,
                    "error": message,
                    "error_code": type(exc).__name__,
                },
            )
            return

        if cancel_check():
            self._finish_cancelled(run, "cancelled_during_run")
            return

        result_dict = result.to_dict()
        message_kind = "task_result" if run.kind is RunKind.TASK else "chat"
        dedupe_key = (
            f"task_result:{run.id}" if run.kind is RunKind.TASK else f"assistant:{run.id}"
        )
        metadata = {
            "citations": result.citations,
            "invalid_citations": result.invalid_citations,
            "sources": result.sources,
            "provider": result.provider,
            "model": result.model,
            "prompt_id": result.prompt_id,
            "prompt_version": result.prompt_version,
            "prompt_hash": result.prompt_hash,
            "retrieved": result.retrieved,
            "context_chars": result.context_chars,
        }
        self.store.finish_run(
            run.id,
            RunStatus.COMPLETED,
            result=result_dict,
            message={
                "role": "assistant",
                "content": result.answer,
                "kind": message_kind,
                "metadata": metadata,
                "dedupe_key": dedupe_key,
            },
            event_type="run.completed",
            event_data=result_dict,
            alias_event_type="answer.completed" if run.kind is RunKind.CHAT else None,
        )

    def _finish_cancelled(self, run: Run, reason: str) -> None:
        self.store.finish_run(
            run.id,
            RunStatus.CANCELLED,
            event_type="run.cancelled",
            event_data={
                "run_id": run.id,
                "kind": run.kind.value,
                "lane": run.lane.value,
                "reason": reason,
            },
        )
