"""后端 API 测试（不加载 embedding/LLM，使用 FakeAnswerUnit）。

运行：
    python -m unittest discover -s server/tests -v
"""

from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path
from typing import Any, Callable

from fastapi.testclient import TestClient

from assistant.config import load_config
from server.config import Settings
from server.domain.models import AnswerResult
from server.main import create_app

SOURCE = {
    "chunkId": "c1",
    "title": "测试论文",
    "year": 2025,
    "section": "1 测试",
    "section_path": "1 测试",
    "page_start": 1,
    "page_end": 1,
    "score": 0.9,
    "is_neighbor": False,
}


class FakeAnswerUnit:
    def __init__(self) -> None:
        self.calls = 0
        self.last_kwargs: dict[str, Any] = {}

    def run(
        self,
        query: str,
        *,
        top_k: int,
        paper_id: str,
        year: int,
        section: str,
        keyword: str = "",
        neighbors: int = 0,
        use_parents: bool = True,
        history: list[dict[str, Any]] | None = None,
        summary: str | None = None,
        retrieval_query: str | None = None,
        task_type: str = "",
        paper_ids: list[str] | None = None,
        upload_id: str = "",
        poll_inbox: Callable[[], list[dict[str, Any]]] | None = None,
        emit: Callable[[str, dict[str, Any]], None] | None = None,
        cancel_check: Callable[[], bool] | None = None,
    ) -> AnswerResult:
        self.calls += 1
        if emit is not None:
            emit(
                "step.started",
                {"step_id": "retrieve", "name": "retrieve", "kind": "retrieval", "status": "running"},
            )
            emit(
                "step.completed",
                {
                    "step_id": "retrieve",
                    "name": "retrieve",
                    "kind": "retrieval",
                    "status": "completed",
                    "duration_ms": 1.0,
                },
            )
        self.last_kwargs = {
            "query": query,
            "top_k": top_k,
            "paper_id": paper_id,
            "year": year,
            "section": section,
            "keyword": keyword,
            "neighbors": neighbors,
            "use_parents": use_parents,
            "history": history,
            "summary": summary,
            "retrieval_query": retrieval_query,
            "task_type": task_type,
            "paper_ids": paper_ids,
        }
        emit(
            "retrieval.completed",
            {"retrieved": 1, "neighbors": 0, "context_chars": 10, "sources": [SOURCE]},
        )
        return AnswerResult(
            answer=f"答案：{query} [c1]",
            citations=["c1"],
            invalid_citations=[],
            sources=[SOURCE],
            provider="fake",
            model="fake",
            retrieved=1,
            context_chars=10,
        )


class ApiTestBase(unittest.TestCase):
    start_worker = True

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.settings = Settings(
            db_path=root / "test.sqlite3",
            index_dir=root / "index",
            start_worker=self.start_worker,
            worker_poll_seconds=0.02,
            sse_poll_seconds=0.02,
            rate_limit_per_minute=0,
            cors_origins=["*"],
        )
        self.answer = FakeAnswerUnit()
        self.app = create_app(
            self.settings,
            answer_unit=self.answer,
            config=load_config(profile="test", env={}),
        )
        self.client = TestClient(self.app)
        self.client.__enter__()
        self.headers = {"X-User-Id": "u1"}

    def tearDown(self) -> None:
        self.client.__exit__(None, None, None)
        self.tmp.cleanup()

    def create_session(self, user: str = "u1") -> str:
        response = self.client.post(
            "/api/v1/sessions",
            json={},
            headers={"X-User-Id": user},
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["id"]

    def submit(self, session_id: str, command_id: str = "cmd-1", query: str = "测试问题") -> dict:
        response = self.client.post(
            f"/api/v1/sessions/{session_id}/commands",
            json={
                "command_id": command_id,
                "type": "submit_query",
                "payload": {"query": query, "top_k": 3},
            },
            headers=self.headers,
        )
        self.assertIn(response.status_code, {200, 202}, response.text)
        return response.json()

    def wait_run(self, run_id: str, timeout: float = 5.0) -> dict:
        deadline = time.time() + timeout
        while time.time() < deadline:
            response = self.client.get(f"/api/v1/runs/{run_id}", headers=self.headers)
            self.assertEqual(response.status_code, 200, response.text)
            payload = response.json()
            if payload["status"] in {"completed", "failed", "cancelled"}:
                return payload
            time.sleep(0.02)
        self.fail(f"run {run_id} did not finish in {timeout}s")


class ApiFlowTest(ApiTestBase):
    def test_submit_completes_and_snapshot_is_consistent(self) -> None:
        session_id = self.create_session()
        accepted = self.submit(session_id)
        run = self.wait_run(accepted["run_id"])

        self.assertEqual(run["status"], "completed")
        self.assertEqual(run["kind"], "chat")
        self.assertEqual(run["lane"], "foreground")
        self.assertEqual(run["prompt_version"], "v4")
        self.assertEqual(run["config"]["profile"], "test")
        self.assertEqual(run["config"]["models"]["chat"]["default"], "echo")
        self.assertEqual(run["result"]["answer"], "答案：测试问题 [c1]")
        self.assertEqual(run["result"]["citations"], ["c1"])
        self.assertEqual(self.answer.calls, 1)

        snapshot = self.client.get(
            f"/api/v1/sessions/{session_id}/snapshot", headers=self.headers
        ).json()
        self.assertIsNone(snapshot["active_run"])
        self.assertIsNone(snapshot["active_foreground_run"])
        self.assertEqual(snapshot["active_background_runs"], [])
        self.assertEqual(snapshot["session"]["status"], "idle")
        self.assertEqual([message["role"] for message in snapshot["messages"]], ["user", "assistant"])
        self.assertEqual([message["kind"] for message in snapshot["messages"]], ["chat", "chat"])
        self.assertGreater(snapshot["last_seq"], 0)

        events = self.app.state.container.store.list_events(session_id)
        types = [event.type for event in events]
        self.assertIn("run.queued", types)
        self.assertIn("run.started", types)
        self.assertIn("retrieval.completed", types)
        self.assertIn("run.completed", types)
        self.assertIn("message.created", types)
        self.assertIn("step.started", types)
        self.assertIn("step.completed", types)
        self.assertIn("answer.completed", types)
        self.assertTrue(all(event.event_version == 1 for event in events))
        progress = snapshot["run_progress"][run["id"]]
        self.assertEqual(progress["status"], "completed")
        self.assertEqual(progress["current_step"], "retrieve")

    def test_command_id_is_idempotent(self) -> None:
        session_id = self.create_session()
        first = self.submit(session_id, command_id="same")
        second = self.submit(session_id, command_id="same")
        self.assertEqual(first["run_id"], second["run_id"])
        self.wait_run(first["run_id"])

    def test_sse_replays_events(self) -> None:
        session_id = self.create_session()
        accepted = self.submit(session_id)
        self.wait_run(accepted["run_id"])

        lines: list[str] = []
        with self.client.stream(
            "GET",
            f"/api/v1/sessions/{session_id}/events?after=0",
            headers=self.headers,
        ) as response:
            self.assertEqual(response.status_code, 200)
            self.assertIn("text/event-stream", response.headers["content-type"])
            for line in response.iter_lines():
                if not line:
                    continue
                lines.append(line)
                if "answer.completed" in line:
                    break
        self.assertTrue(any(line.startswith("id: ") for line in lines))
        self.assertTrue(any("retrieval.completed" in line for line in lines))
        self.assertTrue(any("run.completed" in line for line in lines))
        self.assertTrue(any("answer.completed" in line for line in lines))

    def test_same_command_different_payload_conflicts(self) -> None:
        session_id = self.create_session()
        self.submit(session_id, command_id="same-command")
        response = self.client.post(
            f"/api/v1/sessions/{session_id}/commands",
            json={
                "command_id": "same-command",
                "type": "submit_query",
                "payload": {"query": "另一个问题", "top_k": 3},
            },
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(response.json()["detail"]["code"], "command_id_conflict")

    def test_submit_task_runs_in_background(self) -> None:
        session_id = self.create_session()
        response = self.client.post(
            f"/api/v1/sessions/{session_id}/commands",
            json={
                "command_id": "task-1",
                "type": "submit_task",
                "payload": {
                    "task_type": "compare",
                    "query": "比较两篇论文",
                    "paper_ids": ["p1", "p2"],
                },
            },
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 202, response.text)
        run_id = response.json()["run_id"]
        run = self.wait_run(run_id)
        self.assertEqual(run["kind"], "task")
        self.assertEqual(run["lane"], "background")
        self.assertEqual(run["type"], "compare")
        self.assertEqual(self.answer.last_kwargs["task_type"], "compare")
        self.assertEqual(self.answer.last_kwargs["paper_ids"], ["p1", "p2"])

        snapshot = self.client.get(
            f"/api/v1/sessions/{session_id}/snapshot", headers=self.headers
        ).json()
        task_messages = [
            message for message in snapshot["messages"] if message["kind"] == "task_result"
        ]
        self.assertEqual(len(task_messages), 1)

    def test_session_context_after_turn(self) -> None:
        session_id = self.create_session()
        accepted = self.submit(session_id, query="上下文问题")
        self.wait_run(accepted["run_id"])
        response = self.client.get(
            f"/api/v1/sessions/{session_id}/context", headers=self.headers
        )
        self.assertEqual(response.status_code, 200, response.text)
        context = response.json()
        self.assertEqual(context["turn_count"], 1)
        self.assertIn("上下文问题", context["summary"])

    def test_second_turn_receives_bounded_history(self) -> None:
        session_id = self.create_session()
        first = self.submit(session_id, command_id="turn-1", query="第一问")
        self.wait_run(first["run_id"])
        second = self.submit(session_id, command_id="turn-2", query="它的方法是什么？")
        self.wait_run(second["run_id"])

        history = self.answer.last_kwargs["history"]
        self.assertEqual([item["role"] for item in history], ["user", "assistant"])
        self.assertEqual(history[0]["content"], "第一问")
        self.assertIn("答案：第一问", history[1]["content"])
        self.assertIn("第一问", self.answer.last_kwargs["summary"])
        self.assertTrue(
            self.answer.last_kwargs["retrieval_query"].startswith("第一问")
        )

    def test_submit_passes_filters_to_answer_unit(self) -> None:
        session_id = self.create_session()
        response = self.client.post(
            f"/api/v1/sessions/{session_id}/commands",
            json={
                "command_id": "filters",
                "type": "submit_query",
                "payload": {
                    "query": "测试",
                    "top_k": 4,
                    "keyword": "安全",
                    "neighbors": 1,
                    "use_parents": False,
                },
            },
            headers=self.headers,
        )
        self.assertIn(response.status_code, {200, 202}, response.text)
        self.wait_run(response.json()["run_id"])
        self.assertEqual(self.answer.last_kwargs["keyword"], "安全")
        self.assertEqual(self.answer.last_kwargs["neighbors"], 1)
        self.assertFalse(self.answer.last_kwargs["use_parents"])

    def test_session_list(self) -> None:
        session_id = self.create_session()
        accepted = self.submit(session_id, query="列表问题")
        self.wait_run(accepted["run_id"])
        response = self.client.get("/api/v1/sessions", headers=self.headers)
        self.assertEqual(response.status_code, 200, response.text)
        items = response.json()["items"]
        self.assertEqual(items[0]["id"], session_id)
        self.assertEqual(items[0]["title"], "列表问题")
        self.assertIn("答案", items[0]["last_message"])

    def test_forbidden_for_other_user(self) -> None:
        session_id = self.create_session(user="u1")
        response = self.client.post(
            f"/api/v1/sessions/{session_id}/commands",
            json={
                "command_id": "cmd-x",
                "type": "submit_query",
                "payload": {"query": "x"},
            },
            headers={"X-User-Id": "u2"},
        )
        self.assertEqual(response.status_code, 403, response.text)

    def test_create_session_ignores_body_user_id(self) -> None:
        response = self.client.post(
            "/api/v1/sessions",
            json={"user_id": "u2"},
            headers={"X-User-Id": "u1"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["user_id"], "u1")

    def test_health(self) -> None:
        response = self.client.get("/api/v1/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")
        self.assertEqual(response.json()["profile"], "test")

    def test_readiness_and_diagnostics(self) -> None:
        ready = self.client.get("/api/v1/health/ready")
        self.assertIn(ready.status_code, {200, 503})
        self.assertIn("ready", ready.json())
        diagnostics = self.client.get("/api/v1/diagnostics")
        self.assertEqual(diagnostics.status_code, 200)
        self.assertIn("items", diagnostics.json())


class QueuedCancelTest(ApiTestBase):
    start_worker = False

    def test_steer_queued_task(self) -> None:
        session_id = self.create_session()
        response = self.client.post(
            f"/api/v1/sessions/{session_id}/commands",
            json={
                "command_id": "task-steer",
                "type": "submit_task",
                "payload": {"task_type": "compare", "query": "比较"},
            },
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 202, response.text)
        run_id = response.json()["run_id"]

        steered = self.client.post(
            f"/api/v1/sessions/{session_id}/commands",
            json={
                "command_id": "steer-1",
                "type": "steer_run",
                "payload": {
                    "run_id": run_id,
                    "message": "补充实验结果",
                    "mode": "queue",
                },
            },
            headers=self.headers,
        )
        self.assertEqual(steered.status_code, 200, steered.text)
        inbox = self.app.state.container.store.consume_inbox(run_id)
        self.assertEqual(inbox[0]["content"], "补充实验结果")

    def test_cancel_queued_run(self) -> None:
        session_id = self.create_session()
        accepted = self.submit(session_id)
        run_id = accepted["run_id"]

        queued = self.client.get(f"/api/v1/runs/{run_id}", headers=self.headers).json()
        self.assertEqual(queued["status"], "queued")

        response = self.client.post(
            f"/api/v1/sessions/{session_id}/commands",
            json={
                "command_id": "cancel-1",
                "type": "cancel_run",
                "payload": {"run_id": run_id},
            },
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["status"], "cancelled")

        run = self.client.get(f"/api/v1/runs/{run_id}", headers=self.headers).json()
        self.assertEqual(run["status"], "cancelled")
        snapshot = self.client.get(
            f"/api/v1/sessions/{session_id}/snapshot", headers=self.headers
        ).json()
        self.assertIsNone(snapshot["active_run"])
        self.assertEqual(snapshot["session"]["status"], "idle")


if __name__ == "__main__":
    unittest.main()
