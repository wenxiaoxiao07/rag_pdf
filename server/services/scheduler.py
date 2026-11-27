"""调度层：命令校验、幂等、会话状态机、入队。

只依赖 Store / TaskQueue 端口，不关心 FastAPI 或 SQLite。
"""

from __future__ import annotations

import json
from typing import Any

from server.domain.models import (
    ActiveRunConflictError,
    CommandConflictError,
    CommandOwnershipError,
    Run,
    RunKind,
    RunLane,
    RunStatus,
    Session,
    Task,
    payload_fingerprint,
)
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


class CommandIdConflict(SchedulerError):
    status_code = 409
    code = "command_id_conflict"


class BackgroundLimit(SchedulerError):
    status_code = 409
    code = "background_limit"


class InvalidCommand(SchedulerError):
    status_code = 400
    code = "invalid_command"


class Scheduler:
    def __init__(
        self,
        store: Store,
        queue: TaskQueue,
        *,
        config_snapshot: dict[str, Any] | None = None,
        max_background_runs: int = 2,
    ) -> None:
        self.store = store
        self.queue = queue
        self.config_snapshot = config_snapshot
        self.max_background_runs = max(1, int(max_background_runs))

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

        session = self.store.get_session(session_id)
        if session is None:
            raise SessionNotFound("会话不存在")
        if session.user_id != user_id:
            raise Forbidden("无权访问该会话")

        existing = self.store.get_command_record(command_id)
        if existing is not None:
            if existing.get("session_id") != session_id:
                raise Forbidden("command_id 属于其他会话")
            existing_user = str(existing.get("user_id") or "")
            if existing_user and existing_user != user_id:
                raise Forbidden("command_id 属于其他用户")
            if command_type == "submit_query":
                # accept_submit also verifies payload_hash and returns the existing run.
                return self._submit(session, user_id, command_id, payload)
            if command_type == "submit_task":
                return self._submit_task(
                    session, user_id, command_id, payload, check_limit=False
                )
            if command_type == "cancel_run":
                resolved_run_id = str(
                    payload.get("run_id") or session.active_run_id or ""
                ).strip()
                expected = payload_fingerprint("cancel_run", {"run_id": resolved_run_id})
                existing_hash = str(existing.get("payload_hash") or "")
                if existing_hash and existing_hash != expected:
                    raise CommandIdConflict("同一 command_id 使用了不同 payload")
            response = json.loads(str(existing.get("response_json") or "{}"))
            run = self.store.get_run(str(existing.get("run_id") or ""))
            if run is not None:
                response.update(
                    run_id=run.id,
                    status=run.status.value,
                    kind=run.kind.value,
                    lane=run.lane.value,
                )
            return response

        if command_type == "submit_query":
            return self._submit(session, user_id, command_id, payload)
        if command_type == "submit_task":
            return self._submit_task(session, user_id, command_id, payload)
        if command_type == "steer_run":
            return self._steer(session, user_id, command_id, payload)
        if command_type == "interrupt_run":
            return self._interrupt(session, user_id, command_id, payload)
        if command_type == "cancel_run":
            return self._cancel(session, user_id, command_id, payload)
        raise InvalidCommand(f"未知命令类型：{command_type}")

    def _submit(
        self,
        session: Session,
        user_id: str,
        command_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        query = str(payload.get("query") or "").strip()
        if not query:
            raise InvalidCommand("query 不能为空")

        try:
            top_k = max(1, min(20, int(payload.get("top_k", 6))))
            neighbors = max(0, min(3, int(payload.get("neighbors", 0))))
            year = int(payload.get("year", 0) or 0)
        except (TypeError, ValueError) as exc:
            raise InvalidCommand(f"参数类型错误：{exc}") from exc

        run_input = {
            "query": query,
            "top_k": top_k,
            "paper_id": str(payload.get("paper_id") or ""),
            "year": year,
            "section": str(payload.get("section") or ""),
            "keyword": str(payload.get("keyword") or ""),
            "neighbors": neighbors,
            "use_parents": bool(payload.get("use_parents", True)),
        }

        try:
            response, run, created = self.store.accept_submit(
                session_id=session.id,
                user_id=user_id,
                command_id=command_id,
                command_type="submit_query",
                payload=run_input,
                run_type="answer",
                kind=RunKind.CHAT,
                lane=RunLane.FOREGROUND,
                user_message=query,
                config_snapshot=self.config_snapshot,
            )
        except ActiveRunConflictError as exc:
            raise Conflict(f"会话已有运行中的任务：{exc}") from exc
        except CommandConflictError as exc:
            raise CommandIdConflict(str(exc)) from exc
        except CommandOwnershipError as exc:
            raise Forbidden(str(exc)) from exc

        if created and run is not None:
            self.queue.put(
                Task(run_id=run.id, session_id=run.session_id, type=run.type, input=run.input)
            )
        return response

    def _submit_task(
        self,
        session: Session,
        user_id: str,
        command_id: str,
        payload: dict[str, Any],
        *,
        check_limit: bool = True,
    ) -> dict[str, Any]:
        query = str(payload.get("query") or "").strip()
        if not query:
            raise InvalidCommand("query 不能为空")
        task_type = str(payload.get("task_type") or "compare").strip()
        if task_type not in {"compare", "summarize", "deep_analysis"}:
            raise InvalidCommand(f"未知 task_type：{task_type}")
        if (
            check_limit
            and self.store.count_active_background(session.id) >= self.max_background_runs
        ):
            raise BackgroundLimit("后台任务数量已达上限")

        try:
            top_k = max(1, min(20, int(payload.get("top_k", 6))))
        except (TypeError, ValueError) as exc:
            raise InvalidCommand(f"参数类型错误：{exc}") from exc

        paper_ids = payload.get("paper_ids") or []
        if not isinstance(paper_ids, list):
            paper_ids = []
        run_input = {
            "query": query,
            "top_k": top_k,
            "task_type": task_type,
            "paper_ids": [str(item) for item in paper_ids],
            "paper_id": str(paper_ids[0]) if paper_ids else "",
        }
        try:
            response, run, created = self.store.accept_submit(
                session_id=session.id,
                user_id=user_id,
                command_id=command_id,
                command_type="submit_task",
                payload=run_input,
                run_type=task_type,
                kind=RunKind.TASK,
                lane=RunLane.BACKGROUND,
                user_message=query,
                config_snapshot=self.config_snapshot,
            )
        except CommandConflictError as exc:
            raise CommandIdConflict(str(exc)) from exc
        except CommandOwnershipError as exc:
            raise Forbidden(str(exc)) from exc

        if created and run is not None:
            self.queue.put(
                Task(run_id=run.id, session_id=run.session_id, type=run.type, input=run.input)
            )
        return response

    def submit_ingest(
        self,
        session_id: str,
        user_id: str,
        upload_id: str,
        original_name: str,
    ) -> tuple[dict[str, Any], Run]:
        session = self.store.get_session(session_id)
        if session is None:
            raise SessionNotFound("会话不存在")
        if session.user_id != user_id:
            raise Forbidden("无权访问该会话")
        payload = {
            "upload_id": upload_id,
            "original_name": original_name,
            "query": f"入库论文：{original_name}",
        }
        response, run, created = self.store.accept_submit(
            session_id=session.id,
            user_id=user_id,
            command_id=f"upload:{upload_id}",
            command_type="ingest_upload",
            payload=payload,
            run_type="ingest",
            kind=RunKind.TASK,
            lane=RunLane.BACKGROUND,
            user_message=f"上传论文：{original_name}",
            config_snapshot=self.config_snapshot,
        )
        if run is None:
            raise InvalidCommand("ingest run 创建失败")
        if created:
            self.queue.put(
                Task(run_id=run.id, session_id=run.session_id, type=run.type, input=run.input)
            )
        return response, run

    def _steer(
        self,
        session: Session,
        user_id: str,
        command_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        run_id = str(payload.get("run_id") or "").strip()
        message = str(payload.get("message") or "").strip()
        mode = str(payload.get("mode") or "queue").strip()
        if not run_id or not message:
            raise InvalidCommand("run_id 和 message 不能为空")
        if mode not in {"queue", "interrupt"}:
            raise InvalidCommand(f"未知 steer mode：{mode}")
        run = self.store.get_run(run_id)
        if run is None or run.session_id != session.id:
            raise InvalidCommand("run 不存在或不属于该会话")
        if run.kind is not RunKind.TASK:
            raise InvalidCommand("steer_run 仅支持后台任务")
        if run.status.terminal:
            raise InvalidCommand("run 已结束，不能注入消息")

        item = self.store.append_inbox(run.id, session.id, mode, message)
        self.store.append_event(
            session.id,
            "message.injected",
            {
                "run_id": run.id,
                "inbox_id": item["id"],
                "mode": mode,
                "content": message,
            },
            run.id,
        )
        status = run.status.value
        if mode == "interrupt":
            if run.status is RunStatus.QUEUED:
                self.store.finish_run(
                    run.id,
                    RunStatus.CANCELLED,
                    event_type="run.cancelled",
                    event_data={"run_id": run.id, "reason": "interrupted_before_start"},
                )
                status = RunStatus.CANCELLED.value
            else:
                self.store.request_cancel(run.id)
                self.store.append_event(
                    session.id,
                    "run.interrupting",
                    {"run_id": run.id},
                    run.id,
                )
                status = "cancelling"

        response = {
            "command_id": command_id,
            "run_id": run.id,
            "status": status,
            "kind": run.kind.value,
            "lane": run.lane.value,
        }
        fingerprint = payload_fingerprint(
            "steer_run", {"run_id": run.id, "message": message, "mode": mode}
        )
        self.store.record_command(
            command_id,
            session.id,
            run.id,
            "steer_run",
            response,
            user_id=user_id,
            payload_hash=fingerprint,
        )
        return response

    def _interrupt(
        self,
        session: Session,
        user_id: str,
        command_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        run_id = str(payload.get("run_id") or "").strip()
        if not run_id:
            raise InvalidCommand("run_id 不能为空")
        run = self.store.get_run(run_id)
        if run is None or run.session_id != session.id:
            raise InvalidCommand("run 不存在或不属于该会话")
        if run.status.terminal:
            status = run.status.value
        elif run.status is RunStatus.QUEUED:
            self.store.finish_run(
                run.id,
                RunStatus.CANCELLED,
                event_type="run.cancelled",
                event_data={"run_id": run.id, "reason": "interrupted_before_start"},
            )
            status = RunStatus.CANCELLED.value
        else:
            self.store.request_cancel(run.id)
            self.store.append_event(
                session.id,
                "run.interrupting",
                {"run_id": run.id},
                run.id,
            )
            status = "cancelling"
        response = {
            "command_id": command_id,
            "run_id": run.id,
            "status": status,
            "kind": run.kind.value,
            "lane": run.lane.value,
        }
        self.store.record_command(
            command_id,
            session.id,
            run.id,
            "interrupt_run",
            response,
            user_id=user_id,
            payload_hash=payload_fingerprint(
                "interrupt_run", {"run_id": run.id}
            ),
        )
        return response

    def _cancel(
        self,
        session: Session,
        user_id: str,
        command_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        run_id = str(payload.get("run_id") or session.active_run_id or "").strip()
        if not run_id:
            raise InvalidCommand("没有可取消的 run")
        run: Run | None = self.store.get_run(run_id)
        if run is None or run.session_id != session.id:
            raise InvalidCommand("run 不存在或不属于该会话")

        command_payload = {"run_id": run_id}
        fingerprint = payload_fingerprint("cancel_run", command_payload)

        if not run.status.terminal:
            run = self.store.request_cancel(run.id) or run

        if run.status.terminal:
            response = {
                "command_id": command_id,
                "run_id": run.id,
                "status": run.status.value,
                "kind": run.kind.value,
                "lane": run.lane.value,
            }
            self.store.record_command(
                command_id,
                session.id,
                run.id,
                "cancel_run",
                response,
                user_id=user_id,
                payload_hash=fingerprint,
            )
            return response

        if run.status is RunStatus.QUEUED:
            self.store.finish_run(
                run.id,
                RunStatus.CANCELLED,
                event_type="run.cancelled",
                event_data={"run_id": run.id, "reason": "cancelled_before_start"},
            )
            ack = getattr(self.queue, "ack", None)
            if ack is not None:
                ack(run.id)
            status = RunStatus.CANCELLED.value
        else:
            # request_cancel 已在同一事务里写入 run.cancelling。
            status = "cancelling"

        response = {
            "command_id": command_id,
            "run_id": run.id,
            "status": status,
            "kind": run.kind.value,
            "lane": run.lane.value,
        }
        self.store.record_command(
            command_id,
            session.id,
            run.id,
            "cancel_run",
            response,
            user_id=user_id,
            payload_hash=fingerprint,
        )
        return response
