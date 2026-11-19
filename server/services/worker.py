"""执行层 worker：消费任务、执行 AnswerUnit、写结果、发事件。

worker 与 web 进程解耦；MVP 是进程内线程，后续可替换为 Redis/Celery worker。
"""

from __future__ import annotations

import logging
import threading
from typing import Any, Callable

from server.domain.models import AnswerResult, Run, RunStatus, Task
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

        self.store.update_run_status(run.id, RunStatus.RUNNING.value, started=True)
        self.store.append_event(
            run.session_id,
            "run.started",
            {"run_id": run.id, "type": run.type, "input": run.input},
            run.id,
        )

        def emit(event_type: str, data: dict[str, Any]) -> None:
            self.store.append_event(run.session_id, event_type, data, run.id)

        def cancel_check() -> bool:
            current = self.store.get_run(run.id)
            return bool(current and current.cancel_requested)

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
                emit=emit,
                cancel_check=cancel_check,
            )
        except Exception as exc:  # noqa: BLE001
            if cancel_check():
                self._finish_cancelled(run, "cancelled_during_run")
                return
            message = f"{type(exc).__name__}: {exc}"
            self.store.update_run_status(run.id, RunStatus.FAILED.value, error=message, finished=True)
            self.store.clear_session_active(run.session_id, run.id)
            self.store.append_event(
                run.session_id,
                "run.failed",
                {"run_id": run.id, "error": message},
                run.id,
            )
            return

        if cancel_check():
            self._finish_cancelled(run, "cancelled_during_run")
            return

        payload = {"run_id": run.id, **result.to_dict()}
        # 先把消息/事件/会话状态写完，再把 run 标记为 completed；否则轮询到
        # completed 的客户端可能还看不到 answer.completed 事件。
        self.store.append_message(run.session_id, "assistant", result.answer, run.id)
        self.store.clear_session_active(run.session_id, run.id)
        self.store.append_event(run.session_id, "answer.completed", payload, run.id)
        self.store.update_run_status(
            run.id,
            RunStatus.COMPLETED.value,
            result=result.to_dict(),
            finished=True,
        )

    def _finish_cancelled(self, run: Run, reason: str) -> None:
        self.store.update_run_status(run.id, RunStatus.CANCELLED.value, finished=True)
        self.store.clear_session_active(run.session_id, run.id)
        self.store.append_event(
            run.session_id,
            "run.cancelled",
            {"run_id": run.id, "reason": reason},
            run.id,
        )
