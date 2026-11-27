"""FastAPI 应用工厂与 uvicorn 入口。

启动：
    uvicorn server.main:app --host 127.0.0.1 --port 8000
    # 或
    python -m server
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from types import SimpleNamespace

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from assistant.config import AppConfig, load_config
from assistant.diagnostics import DiagnosticService
from assistant.models import ModelRegistry
from assistant.prompts import PromptRegistry
from server.adapters.composite_unit import CompositeAnswerUnit
from server.adapters.ingest_unit import IngestRunner
from server.adapters.memory_queue import MemoryTaskQueue
from server.adapters.rag_unit import RagAnswerUnit
from server.adapters.sqlite_queue import SQLiteTaskQueue
from server.adapters.sqlite_store import SQLiteStore
from server.api.routes import router
from server.api.security import InMemoryRateLimiter
from server.config import Settings
from server.services.scheduler import Scheduler
from server.services.uploads import UploadService
from server.services.worker import Worker

logger = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    *,
    store=None,
    queue=None,
    answer_unit=None,
    config: AppConfig | None = None,
) -> FastAPI:
    app_config = config or load_config()
    settings = settings or Settings.from_app_config(app_config)
    model_registry = ModelRegistry(app_config)
    prompt_registry = PromptRegistry(app_config.prompts.dir)
    prompt_registry.get(app_config.answer.prompt)
    store = store or SQLiteStore(settings.db_path)
    diagnostics = DiagnosticService(
        app_config,
        models=model_registry,
        prompts=prompt_registry,
        index_dir=settings.index_dir,
        db_health=getattr(store, "health", None),
    )
    if queue is None:
        if settings.queue_backend == "memory":
            queue = MemoryTaskQueue()
        else:
            queue = SQLiteTaskQueue(
                settings.db_path,
                max_attempts=settings.max_attempts,
                default_lease_seconds=settings.lease_seconds,
            )
    if answer_unit is None:
        answer_unit = CompositeAnswerUnit(
            RagAnswerUnit(
                settings.index_dir,
                model_registry=model_registry,
                prompt_registry=prompt_registry,
                prompt_ref=app_config.answer.prompt,
                retrieval_config=app_config.retrieval,
                answer_config=app_config.answer,
            ),
            IngestRunner(store, app_config),
        )
    scheduler = Scheduler(
        store,
        queue,
        config_snapshot=app_config.to_snapshot(),
        max_background_runs=settings.max_background_runs,
    )
    worker = Worker(
        store,
        queue,
        answer_unit,
        poll_seconds=settings.worker_poll_seconds,
        lease_seconds=settings.lease_seconds,
    )

    container = SimpleNamespace(
        settings=settings,
        config=app_config,
        models=model_registry,
        prompts=prompt_registry,
        diagnostics=diagnostics,
        store=store,
        queue=queue,
        uploads=UploadService(store, app_config),
        answer_unit=answer_unit,
        scheduler=scheduler,
        worker=worker,
        rate_limiter=InMemoryRateLimiter(settings.rate_limit_per_minute),
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if settings.start_worker:
            recovered = store.recover_incomplete_runs()
            if recovered:
                logger.warning("recovered %s incomplete runs", len(recovered))
            for task in recovered:
                queue.put(task)
            reconcile = getattr(queue, "reconcile", None)
            if reconcile is not None:
                inserted = reconcile()
                if inserted:
                    logger.warning("reconciled %s queued runs into tasks", inserted)
            worker.start()
        try:
            yield
        finally:
            worker.stop()

    app = FastAPI(
        title="RAG Assistant API",
        version="0.1.0",
        description="PDF 知识库 RAG：命令提交、SSE 事件、状态快照。",
        lifespan=lifespan,
    )
    app.state.container = container
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(router)
    return app


app = create_app()


def run() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = Settings.from_app_config(load_config())
    uvicorn.run(
        "server.main:app",
        host=settings.host,
        port=settings.port,
        reload=False,
    )


if __name__ == "__main__":
    run()
