"""调度层：命令校验、幂等、会话状态机、入队。

只依赖 Store / TaskQueue 端口，不关心 FastAPI 或 SQLite。
"""

from __future__ import annotations

from typing import Any

from server.domain.models import Run, RunStatus, Session, Task
from server.domain.ports import Store, TaskQueue


class SchedulerError(Exception):
    status_code = 400
    code = "bad_request"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class SessionNotFound(SchedulerError):
    status_code = 404
    code = "session_not_found"


class Forbidden(SchedulerError):
    status_code = 403
    code = "forbidden"


class Conflict(SchedulerError):
    status_code = 409
    code = "active_run_exists"


class InvalidCommand(SchedulerError):
    status_code = 400
    code = "invalid_command"


class Scheduler:
    def __init__(self, store: Store, queue: TaskQueue) -> None:
        self.store = store
        self.queue = queue

    def create_session(self, user_id: str) -> Session:
        return self.store.create_session(user_id)

    def handle_command(
        self,
        session_id: str,
        user_id: str,
        command_id: str,
        command_type: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        command_id = str(command_id or "").strip()
        if not command_id:
            raise InvalidCommand("command_id 不能为空")

        existing = self.store.get_command(command_id)
        if existing is not None:
            # 幂等返回，但 status 用 run 的当前状态，避免永远是 queued。
            run = self.store.get_run(str(existing.get("run_id") or ""))
            if run is not None:
                existing = {**existing, "status": run.status.value}
            return existing

        session = self.store.get_session(session_id)
        if session is None:
            raise SessionNotFound("会话不存在")
        if session.user_id != user_id:
            raise Forbidden("无权访问该会话")

        if command_type == "submit_query":
            return self._submit(session, command_id, payload)
        if command_type == "cancel_run":
            return self._cancel(session, command_id, payload)
        raise InvalidCommand(f"未知命令类型：{command_type}")

    def _submit(self, session: Session, command_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        query = str(payload.get("query") or "").strip()
        if not query:
            raise InvalidCommand("query 不能为空")

        try:
            top_k = max(1, min(20, int(payload.get("top_k", 6))))
            neighbors = max(0, min(3, int(payload.get("neighbors", 0))))
            year = int(payload.get("year", 0) or 0)
        except (TypeError, ValueError) as exc:
            raise InvalidCommand(f"参数类型错误：{exc}") from exc

        if session.active_run_id:
            active = self.store.get_run(session.active_run_id)
            if active is not None and not active.status.terminal:
                raise Conflict(f"会话已有运行中的任务：{active.id}")
            self.store.clear_session_active(session.id)

        run = self.store.create_run(
            session.id,
            command_id,
            "submit_query",
            {
                "query": query,
                "top_k": top_k,
                "paper_id": str(payload.get("paper_id") or ""),
                "year": year,
                "section": str(payload.get("section") or ""),
                "neighbors": neighbors,
            },
        )
        self.store.set_session_active(session.id, run.id)
        self.store.append_message(session.id, "user", query, run.id)
        self.store.append_event(
            session.id,
            "run.queued",
            {"run_id": run.id, "type": run.type, "input": run.input},
            run.id,
        )
        self.queue.put(Task(run_id=run.id, session_id=session.id, type=run.type, input=run.input))

        response = {"command_id": command_id, "run_id": run.id, "status": RunStatus.QUEUED.value}
        self.store.record_command(command_id, session.id, run.id, "submit_query", response)
        return response

    def _cancel(self, session: Session, command_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        run_id = str(payload.get("run_id") or session.active_run_id or "").strip()
        if not run_id:
            raise InvalidCommand("没有可取消的 run")
        run: Run | None = self.store.get_run(run_id)
        if run is None or run.session_id != session.id:
            raise InvalidCommand("run 不存在或不属于该会话")

        if run.status.terminal:
            response = {
                "command_id": command_id,
                "run_id": run.id,
                "status": run.status.value,
            }
            self.store.record_command(command_id, session.id, run.id, "cancel_run", response)
            return response

        self.store.request_cancel(run.id)
        if run.status is RunStatus.QUEUED:
            self.store.update_run_status(run.id, RunStatus.CANCELLED.value, finished=True)
            self.store.clear_session_active(session.id, run.id)
            self.store.append_event(
                session.id,
                "run.cancelled",
                {"run_id": run.id, "reason": "cancelled_before_start"},
                run.id,
            )
            status = RunStatus.CANCELLED.value
        else:
            self.store.append_event(
                session.id,
                "run.cancelling",
                {"run_id": run.id},
                run.id,
            )
            status = "cancelling"

        response = {"command_id": command_id, "run_id": run.id, "status": status}
        self.store.record_command(command_id, session.id, run.id, "cancel_run", response)
        return response
