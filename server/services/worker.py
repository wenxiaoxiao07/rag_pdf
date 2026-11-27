"""执行层 worker：消费任务、执行 AnswerUnit、写结果、发事件。

worker 与 web 进程解耦；MVP 是进程内线程，后续可替换为 Redis/Celery worker。
"""

from __future__ import annotations

import logging
import threading
import time
import uuid
from typing import Any, Callable

from assistant.context import (
    build_history,
    build_summary,
    has_self_reference,
    infer_active_paper,
    rewrite_query,
)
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
        lease_seconds: int = 60,
        worker_id: str | None = None,
    ) -> None:
        self.store = store
        self.queue = queue
        self.answer_unit = answer_unit
        self.poll_seconds = poll_seconds
        self.lease_seconds = max(1, int(lease_seconds))
        self.worker_id = worker_id or f"worker-{uuid.uuid4().hex[:8]}"
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._heartbeat_thread: threading.Thread | None = None
        self._active_lock = threading.Lock()
        self._active_run_id: str | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="rag-worker", daemon=True)
        self._thread.start()
        self._heartbeat_thread = threading.Thread(
            target=self._heartbeat_loop,
            name="rag-worker-heartbeat",
            daemon=True,
        )
        self._heartbeat_thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=timeout)
            self._thread = None
        if self._heartbeat_thread:
            self._heartbeat_thread.join(timeout=timeout)
            self._heartbeat_thread = None

    def _heartbeat_loop(self) -> None:
        interval = max(2.0, self.lease_seconds / 3.0)
        while not self._stop.wait(interval):
            with self._active_lock:
                run_id = self._active_run_id
            if not run_id:
                continue
            try:
                self.queue.extend(run_id, self.lease_seconds, self.worker_id)
            except Exception:  # noqa: BLE001
                logger.exception("worker lease extend failed: %s", run_id)

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                task = self.queue.claim(self.worker_id, self.lease_seconds)
            except Exception:  # noqa: BLE001
                logger.exception("worker claim failed")
                time.sleep(self.poll_seconds)
                continue
            if task is None:
                time.sleep(self.poll_seconds)
                continue
            try:
                self.process(task)
            except Exception as exc:  # noqa: BLE001
                logger.exception("worker task failed: %s", task.run_id)
                try:
                    self.queue.nack(
                        task.run_id,
                        f"{type(exc).__name__}: {exc}",
                        retry_after=self.poll_seconds,
                    )
                except Exception:  # noqa: BLE001
                    logger.exception("worker nack failed: %s", task.run_id)
            else:
                self.queue.ack(task.run_id)

    def process(self, task: Task) -> None:
        with self._active_lock:
            self._active_run_id = task.run_id
        try:
            self._process(task)
        finally:
            with self._active_lock:
                self._active_run_id = None

    def _process(self, task: Task) -> None:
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

        def poll_inbox() -> list[dict[str, Any]]:
            consume = getattr(self.store, "consume_inbox", None)
            return consume(run.id) if consume is not None else []

        messages = self.store.list_messages(run.session_id)
        history = build_history(messages, exclude_run_id=run.id)
        context = self.store.get_session_context(run.session_id) or {}
        query = str(run.input.get("query") or "")
        retrieval_query = rewrite_query(query, history)
        paper_id = str(run.input.get("paper_id") or "")
        if not paper_id and has_self_reference(query):
            paper_id = str(context.get("active_paper_id") or "")
        try:
            result: AnswerResult = self.answer_unit.run(
                query,
                top_k=int(run.input.get("top_k", 6)),
                paper_id=paper_id,
                year=int(run.input.get("year", 0) or 0),
                section=str(run.input.get("section") or ""),
                keyword=str(run.input.get("keyword") or ""),
                neighbors=int(run.input.get("neighbors", 0) or 0),
                use_parents=bool(run.input.get("use_parents", True)),
                history=history,
                summary=str(context.get("summary") or ""),
                retrieval_query=retrieval_query,
                task_type=run.type if run.kind is RunKind.TASK else "",
                paper_ids=[
                    str(item)
                    for item in (run.input.get("paper_ids") or [])
                    if str(item)
                ],
                upload_id=str(run.input.get("upload_id") or ""),
                poll_inbox=poll_inbox,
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
            "retrieval_query": result.retrieval_query,
            "retrieved": result.retrieved,
            "context_chars": result.context_chars,
        }
        context_update = self._build_context_update(run, result)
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
            context_update=context_update,
        )

    def _build_context_update(self, run: Run, result: AnswerResult) -> dict[str, Any]:
        previous = self.store.get_session_context(run.session_id) or {}
        messages = self.store.list_messages(run.session_id)
        summary_messages = [
            *messages,
            {"role": "assistant", "content": result.answer},
        ]
        summary = build_summary(summary_messages)
        active_paper = infer_active_paper(
            result.sources,
            previous=str(previous.get("active_paper_id") or ""),
        )
        entities = list(previous.get("entities") or [])
        if active_paper and active_paper not in entities:
            entities.append(active_paper)
        return {
            "summary": summary,
            "summary_upto_message_id": str(messages[-1]["id"]) if messages else None,
            "active_paper_id": active_paper,
            "entities": entities,
            "last_citations": list(result.citations),
            "turn_count": int(previous.get("turn_count") or 0) + 1,
        }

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
