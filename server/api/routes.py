"""接入层路由：POST 命令、快照、SSE 事件、run 查询。"""

from __future__ import annotations

import asyncio
import json
import time
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse

from server.api.schemas import CommandRequest, CreateSessionRequest
from server.domain.models import Session
from server.services.scheduler import Scheduler, SchedulerError
from server.services.uploads import UploadError, UploadService


router = APIRouter(prefix="/api/v1")


def _container(request: Request):
    return request.app.state.container


def _user_id(x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None) -> str:
    return (x_user_id or "anonymous").strip() or "anonymous"


def _rate_limit(request: Request, user_id: str = Depends(_user_id)) -> None:
    limiter = _container(request).rate_limiter
    if not limiter.allow(user_id):
        raise HTTPException(status_code=429, detail={"code": "rate_limited", "message": "请求过于频繁"})


def _owned_session(request: Request, session_id: str, user_id: str) -> Session:
    store = _container(request).store
    session = store.get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail={"code": "session_not_found", "message": "会话不存在"})
    if session.user_id != user_id:
        raise HTTPException(status_code=403, detail={"code": "forbidden", "message": "无权访问该会话"})
    return session


def _raise_scheduler(exc: SchedulerError) -> None:
    raise HTTPException(
        status_code=exc.status_code,
        detail={"code": exc.code, "message": exc.message},
    )


@router.get("/sessions")
def list_sessions(
    request: Request,
    user_id: str = Depends(_user_id),
    limit: int = Query(30, ge=1, le=100),
) -> dict:
    return {
        "items": _container(request).store.list_sessions(user_id, limit=limit)
    }


@router.post("/sessions")
def create_session(
    body: CreateSessionRequest,
    request: Request,
    user_id: str = Depends(_user_id),
) -> dict:
    scheduler: Scheduler = _container(request).scheduler
    # 会话归属只认请求身份；body.user_id 仅为旧客户端兼容保留，不参与授权。
    return scheduler.create_session(user_id.strip() or "anonymous").to_dict()


@router.post("/uploads")
def create_upload(
    request: Request,
    file: UploadFile = File(...),
    session_id: str = Form(...),
    user_id: str = Depends(_user_id),
    _: None = Depends(_rate_limit),
):
    container = _container(request)
    session = _owned_session(request, session_id, user_id)
    service: UploadService = container.uploads
    try:
        record = service.save(
            user_id=user_id,
            session_id=session.id,
            filename=file.filename or "upload.pdf",
            fileobj=file.file,
        )
    except UploadError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc

    if record.get("duplicate"):
        return JSONResponse(
            {
                "upload_id": record["upload_id"],
                "status": "duplicate",
                "paper_id": record.get("paper_id"),
                "run_id": record.get("run_id"),
            },
            status_code=200,
        )

    try:
        response, run = container.scheduler.submit_ingest(
            session.id,
            user_id,
            str(record["upload_id"]),
            str(record["original_name"]),
        )
    except SchedulerError as exc:
        container.store.update_upload(
            str(record["upload_id"]),
            status="failed",
            error_code=exc.code,
            error_message=exc.message,
        )
        _raise_scheduler(exc)

    container.store.update_upload(
        str(record["upload_id"]),
        status="queued",
        run_id=run.id,
    )
    return JSONResponse(
        {
            "upload_id": record["upload_id"],
            "run_id": run.id,
            "status": "queued",
            "sha256": record["sha256"],
            "bytes": record["bytes"],
        },
        status_code=202,
    )


@router.get("/uploads/{upload_id}")
def get_upload(
    upload_id: str,
    request: Request,
    user_id: str = Depends(_user_id),
):
    container = _container(request)
    record = container.store.get_upload(upload_id)
    if record is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "upload_not_found", "message": "上传不存在"},
        )
    if record["user_id"] != user_id:
        raise HTTPException(
            status_code=403,
            detail={"code": "forbidden", "message": "无权访问该上传"},
        )
    return record


@router.post("/sessions/{session_id}/commands")
def create_command(
    session_id: str,
    body: CommandRequest,
    request: Request,
    user_id: str = Depends(_user_id),
    _: None = Depends(_rate_limit),
):
    scheduler: Scheduler = _container(request).scheduler
    try:
        response = scheduler.handle_command(
            session_id,
            user_id,
            body.command_id,
            body.type,
            body.payload,
        )
    except SchedulerError as exc:
        _raise_scheduler(exc)
    status_code = (
        202
        if body.type in {"submit_query", "submit_task"}
        and response.get("status") == "queued"
        else 200
    )
    return JSONResponse(response, status_code=status_code)


@router.get("/sessions/{session_id}/context")
def get_session_context(
    session_id: str,
    request: Request,
    user_id: str = Depends(_user_id),
) -> dict:
    _owned_session(request, session_id, user_id)
    return _container(request).store.get_session_context(session_id) or {}


@router.get("/sessions/{session_id}/snapshot")
def get_snapshot(session_id: str, request: Request, user_id: str = Depends(_user_id)):
    _owned_session(request, session_id, user_id)
    snapshot = _container(request).store.snapshot(session_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail={"code": "session_not_found", "message": "会话不存在"})
    return snapshot


@router.get("/sessions/{session_id}/events")
async def stream_events(
    session_id: str,
    request: Request,
    after: int = Query(0, ge=0),
    stream_user: str = Query("", alias="user_id"),
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
):
    container = _container(request)
    user_id = (x_user_id or stream_user or "anonymous").strip() or "anonymous"
    session = container.store.get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail={"code": "session_not_found", "message": "会话不存在"})
    if session.user_id != user_id:
        raise HTTPException(status_code=403, detail={"code": "forbidden", "message": "无权访问该会话"})

    last_event_id = request.headers.get("Last-Event-ID")
    try:
        cursor = max(after, int(last_event_id or 0))
    except ValueError:
        cursor = after

    store = container.store
    poll = container.settings.sse_poll_seconds

    async def generator():
        nonlocal cursor
        last_ping = time.monotonic()
        yield "retry: 3000\n\n"
        while True:
            if await request.is_disconnected():
                break
            events = await asyncio.to_thread(store.list_events, session_id, cursor, 200)
            for event in events:
                payload = json.dumps(event.to_dict(), ensure_ascii=False)
                yield f"id: {event.seq}\ndata: {payload}\n\n"
                cursor = event.seq
                last_ping = time.monotonic()
            if not events and time.monotonic() - last_ping >= 15:
                yield ": ping\n\n"
                last_ping = time.monotonic()
            await asyncio.sleep(poll)

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/runs/{run_id}")
def get_run(run_id: str, request: Request, user_id: str = Depends(_user_id)):
    container = _container(request)
    run = container.store.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail={"code": "run_not_found", "message": "run 不存在"})
    session = container.store.get_session(run.session_id)
    if session is None or session.user_id != user_id:
        raise HTTPException(status_code=403, detail={"code": "forbidden", "message": "无权访问该 run"})
    return run.to_dict()


@router.get("/health")
def health(request: Request) -> dict:
    container = _container(request)
    return {
        "status": "ok",
        "queue_depth": container.queue.size(),
        "profile": container.config.profile,
    }


@router.get("/health/ready")
def health_ready(request: Request) -> JSONResponse:
    container = _container(request)
    summary = container.diagnostics.summary()
    return JSONResponse(
        summary,
        status_code=200 if summary["ready"] else 503,
    )


@router.get("/diagnostics")
def diagnostics(request: Request) -> dict:
    return _container(request).diagnostics.summary()
