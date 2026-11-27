"""Worker-only entry point for single-host multi-process mode.

API process:
    SERVER_START_WORKER=0 uvicorn server.main:app --port 8000

Worker process:
    python -m server.worker_main
"""

from __future__ import annotations

import logging
import signal
import threading

from assistant.config import load_config
from assistant.models import ModelRegistry
from assistant.prompts import PromptRegistry
from server.adapters.composite_unit import CompositeAnswerUnit
from server.adapters.ingest_unit import IngestRunner
from server.adapters.rag_unit import RagAnswerUnit
from server.adapters.sqlite_queue import SQLiteTaskQueue
from server.adapters.sqlite_store import SQLiteStore
from server.config import Settings
from server.services.worker import Worker


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    config = load_config()
    settings = Settings.from_app_config(config)
    if settings.queue_backend != "sqlite":
        raise RuntimeError("worker_main 需要 runtime.queue_backend=sqlite")
    store = SQLiteStore(settings.db_path)
    queue = SQLiteTaskQueue(
        settings.db_path,
        max_attempts=settings.max_attempts,
        default_lease_seconds=settings.lease_seconds,
    )

    recovered = store.recover_incomplete_runs()
    for task in recovered:
        queue.put(task)
    inserted = queue.reconcile()
    logging.getLogger(__name__).info(
        "worker starting: recovered=%s reconciled=%s db=%s",
        len(recovered),
        inserted,
        settings.db_path,
    )

    models = ModelRegistry(config)
    prompts = PromptRegistry(config.prompts.dir)
    answer_unit = CompositeAnswerUnit(
        RagAnswerUnit(
            settings.index_dir,
            model_registry=models,
            prompt_registry=prompts,
            prompt_ref=config.answer.prompt,
            retrieval_config=config.retrieval,
            answer_config=config.answer,
        ),
        IngestRunner(store, config),
    )
    worker = Worker(
        store,
        queue,
        answer_unit,
        poll_seconds=settings.worker_poll_seconds,
        lease_seconds=settings.lease_seconds,
    )

    stop = threading.Event()

    def handle_signal(signum, _frame) -> None:  # noqa: ANN001
        logging.getLogger(__name__).info("received signal %s, stopping", signum)
        stop.set()

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)
    worker.start()
    try:
        while not stop.wait(1.0):
            pass
    finally:
        worker.stop()


if __name__ == "__main__":
    main()
