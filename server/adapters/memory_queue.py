"""进程内任务队列（MVP）。接口与 Redis/Celery 版本一致，可直接替换。"""

from __future__ import annotations

import queue

from server.domain.models import Task


class MemoryTaskQueue:
    def __init__(self) -> None:
        self._queue: queue.Queue[Task] = queue.Queue()

    def put(self, task: Task) -> None:
        self._queue.put(task)

    def get(self, timeout: float | None = None) -> Task | None:
        try:
            return self._queue.get(timeout=timeout)
        except queue.Empty:
            return None

    def size(self) -> int:
        return self._queue.qsize()
