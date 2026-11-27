"""进程内任务队列（测试/单进程模式）。"""

from __future__ import annotations

import queue

from server.domain.models import Task


class MemoryTaskQueue:
    def __init__(self) -> None:
        self._queue: queue.Queue[Task] = queue.Queue()
        self._tasks: dict[str, Task] = {}

    def put(self, task: Task) -> None:
        self._tasks[task.run_id] = task
        self._queue.put(task)

    def get(self, timeout: float | None = None) -> Task | None:
        try:
            return self._queue.get(timeout=timeout)
        except queue.Empty:
            return None

    def claim(
        self,
        worker_id: str | None = None,
        lease_seconds: int | None = None,
    ) -> Task | None:
        return self.get(timeout=0)

    def extend(
        self,
        run_id: str,
        lease_seconds: int | None = None,
        worker_id: str | None = None,
    ) -> bool:
        return run_id in self._tasks

    def ack(self, run_id: str) -> None:
        self._tasks.pop(run_id, None)

    def nack(self, run_id: str, error: str, retry_after: float = 1.0) -> str:
        task = self._tasks.get(run_id)
        if task is None:
            return "missing"
        self._queue.put(task)
        return "queued"

    def size(self) -> int:
        return self._queue.qsize()
