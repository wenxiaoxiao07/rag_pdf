"""Phase 0 契约测试：命令幂等、终态幂等、seq、迁移、双车道。"""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from server.adapters.sqlite_queue import SQLiteTaskQueue
from server.adapters.sqlite_store import SQLiteStore
from server.domain.models import (
    ActiveRunConflictError,
    CommandConflictError,
    RunKind,
    RunLane,
    RunStatus,
    Task,
    payload_fingerprint,
)


class ContractTestBase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = SQLiteStore(Path(self.tmp.name) / "contracts.sqlite3")
        self.session = self.store.create_session("u1")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def submit(
        self,
        *,
        command_id: str = "cmd-1",
        query: str = "测试问题",
        kind: RunKind = RunKind.CHAT,
        lane: RunLane = RunLane.FOREGROUND,
        run_type: str = "answer",
    ):
        return self.store.accept_submit(
            session_id=self.session.id,
            user_id="u1",
            command_id=command_id,
            command_type="submit_query",
            payload={"query": query, "top_k": 3},
            run_type=run_type,
            kind=kind,
            lane=lane,
            user_message=query,
        )


class CommandContractTest(ContractTestBase):
    def test_idempotent_command_returns_same_run(self) -> None:
        first, run, created = self.submit()
        second, same_run, created_again = self.submit()

        self.assertTrue(created)
        self.assertFalse(created_again)
        self.assertEqual(first["run_id"], second["run_id"])
        self.assertEqual(run.id, same_run.id)

    def test_same_command_different_payload_conflicts(self) -> None:
        self.submit()
        with self.assertRaises(CommandConflictError):
            self.store.accept_submit(
                session_id=self.session.id,
                user_id="u1",
                command_id="cmd-1",
                command_type="submit_query",
                payload={"query": "另一个问题"},
                run_type="answer",
                kind=RunKind.CHAT,
                lane=RunLane.FOREGROUND,
                user_message="另一个问题",
            )

    def test_foreground_conflict_but_background_allowed(self) -> None:
        self.submit()
        with self.assertRaises(ActiveRunConflictError):
            self.submit(command_id="cmd-2")

        _, task, created = self.submit(
            command_id="task-1",
            kind=RunKind.TASK,
            lane=RunLane.BACKGROUND,
            run_type="compare",
        )
        self.assertTrue(created)
        self.assertEqual(task.kind, RunKind.TASK)
        self.assertEqual(task.lane, RunLane.BACKGROUND)

        snapshot = self.store.snapshot(self.session.id)
        assert snapshot is not None
        self.assertIsNotNone(snapshot["active_foreground_run"])
        self.assertEqual(len(snapshot["active_background_runs"]), 1)

    def test_run_input_keeps_filters(self) -> None:
        payload = {
            "query": "测试",
            "top_k": 6,
            "keyword": "安全",
            "neighbors": 1,
            "use_parents": False,
        }
        response = self.store.accept_submit(
            session_id=self.session.id,
            user_id="u1",
            command_id="cmd-filters",
            command_type="submit_query",
            payload=payload,
            run_type="answer",
            kind=RunKind.CHAT,
            lane=RunLane.FOREGROUND,
            user_message="测试",
        )
        self.assertEqual(response[1].input["keyword"], "安全")
        self.assertEqual(response[1].input["neighbors"], 1)
        self.assertFalse(response[1].input["use_parents"])


class FinishContractTest(ContractTestBase):
    def test_start_run_is_conditional(self) -> None:
        _, run, _ = self.submit()
        self.assertIsNotNone(self.store.start_run(run.id))
        self.assertIsNone(self.store.start_run(run.id))
        events = self.store.list_events(self.session.id)
        self.assertEqual(sum(1 for event in events if event.type == "run.started"), 1)

    def test_inbox_consume_once(self) -> None:
        _, run, _ = self.submit()
        item = self.store.append_inbox(
            run.id, self.session.id, "queue", "请补充对比实验结果"
        )
        self.assertEqual(item["state"], "pending")
        consumed = self.store.consume_inbox(run.id)
        self.assertEqual(len(consumed), 1)
        self.assertEqual(consumed[0]["content"], "请补充对比实验结果")
        self.assertEqual(self.store.consume_inbox(run.id), [])

    def test_session_context_roundtrip(self) -> None:
        self.store.upsert_session_context(
            self.session.id,
            summary="前文摘要",
            summary_upto_message_id="m1",
            active_paper_id="p1",
            entities=["p1"],
            last_citations=["p1:c1"],
            turn_count=2,
        )
        context = self.store.get_session_context(self.session.id)
        assert context is not None
        self.assertEqual(context["summary"], "前文摘要")
        self.assertEqual(context["active_paper_id"], "p1")
        self.assertEqual(context["last_citations"], ["p1:c1"])
        self.assertEqual(context["turn_count"], 2)
        snapshot = self.store.snapshot(self.session.id)
        assert snapshot is not None
        self.assertEqual(snapshot["context"]["summary"], "前文摘要")

    def test_run_progress_upsert(self) -> None:
        _, run, _ = self.submit()
        self.store.start_run(run.id)
        self.store.update_run_progress(
            run.id,
            self.session.id,
            current_step="retrieve",
            status="running",
            progress=0.4,
        )
        self.store.update_run_progress(
            run.id,
            self.session.id,
            current_step="generate",
            status="running",
        )
        progress = self.store.get_run_progress(run.id)
        assert progress is not None
        self.assertEqual(progress["current_step"], "generate")
        self.assertEqual(progress["progress"], 0.4)
        snapshot = self.store.snapshot(self.session.id)
        assert snapshot is not None
        self.assertIn(run.id, snapshot["run_progress"])

    def test_finish_is_idempotent_and_writes_one_message(self) -> None:
        _, run, _ = self.submit()
        message = {
            "role": "assistant",
            "content": "答案 [c1]",
            "kind": "chat",
            "metadata": {"citations": ["c1"]},
            "dedupe_key": f"assistant:{run.id}",
        }
        first = self.store.finish_run(
            run.id,
            RunStatus.COMPLETED,
            result={"answer": "答案 [c1]", "prompt_id": "answer", "prompt_version": "v4"},
            message=message,
            event_type="run.completed",
            event_data={"answer": "答案 [c1]"},
            alias_event_type="answer.completed",
        )
        second = self.store.finish_run(
            run.id,
            RunStatus.COMPLETED,
            result={"answer": "答案 [c1]"},
            message=message,
            event_type="run.completed",
            event_data={"answer": "答案 [c1]"},
        )

        self.assertTrue(first)
        self.assertFalse(second)
        messages = self.store.list_messages(self.session.id)
        self.assertEqual([item["role"] for item in messages], ["user", "assistant"])
        self.assertEqual(sum(1 for item in messages if item["role"] == "assistant"), 1)

        events = self.store.list_events(self.session.id)
        types = [event.type for event in events]
        self.assertEqual(types.count("run.completed"), 1)
        self.assertEqual(types.count("message.created"), 2)
        self.assertIn("answer.completed", types)
        self.assertTrue(all(event.event_version == 1 for event in events))
        self.assertTrue(all(event.durable for event in events))

        finished = self.store.get_run(run.id)
        assert finished is not None
        self.assertEqual(finished.status, RunStatus.COMPLETED)
        self.assertEqual(finished.prompt_id, "answer")
        self.assertEqual(finished.prompt_version, "v4")
        snapshot = self.store.snapshot(self.session.id)
        assert snapshot is not None
        self.assertIsNone(snapshot["active_foreground_run"])
        self.assertEqual(snapshot["session"]["status"], "idle")

    def test_background_finish_does_not_clear_foreground(self) -> None:
        _, foreground, _ = self.submit()
        _, background, _ = self.submit(
            command_id="task-1",
            kind=RunKind.TASK,
            lane=RunLane.BACKGROUND,
            run_type="compare",
        )

        self.store.finish_run(
            background.id,
            RunStatus.COMPLETED,
            result={"answer": "task done"},
            message={
                "role": "assistant",
                "content": "task done",
                "kind": "task_result",
                "dedupe_key": f"task_result:{background.id}",
            },
        )
        snapshot = self.store.snapshot(self.session.id)
        assert snapshot is not None
        self.assertEqual(snapshot["active_foreground_run"]["id"], foreground.id)
        self.assertEqual(snapshot["active_background_runs"], [])


class SeqContractTest(ContractTestBase):
    def test_event_seq_is_monotonic(self) -> None:
        for index in range(20):
            self.store.append_event(self.session.id, "test.event", {"index": index})
        events = self.store.list_events(self.session.id)
        self.assertEqual([event.seq for event in events], list(range(1, 21)))


class MigrationContractTest(unittest.TestCase):
    def test_old_database_can_be_migrated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "old.sqlite3"
            connection = sqlite3.connect(db_path)
            connection.executescript(
                """
                CREATE TABLE sessions (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    active_run_id TEXT,
                    last_seq INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE messages (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    run_id TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE runs (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    command_id TEXT NOT NULL,
                    type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    input_json TEXT NOT NULL,
                    result_json TEXT,
                    error TEXT,
                    cancel_requested INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    started_at TEXT,
                    finished_at TEXT
                );
                CREATE TABLE commands (
                    command_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    run_id TEXT NOT NULL,
                    type TEXT NOT NULL,
                    response_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE events (
                    session_id TEXT NOT NULL,
                    seq INTEGER NOT NULL,
                    event_id TEXT NOT NULL,
                    run_id TEXT,
                    type TEXT NOT NULL,
                    data_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (session_id, seq)
                );
                INSERT INTO sessions VALUES
                    ('s1', 'u1', 'idle', NULL, 1, '2026-01-01', '2026-01-01');
                INSERT INTO messages VALUES
                    ('m1', 's1', 'user', 'old question', NULL, '2026-01-01');
                INSERT INTO runs VALUES
                    ('r1', 's1', 'c1', 'submit_query', 'completed', '{}', NULL, NULL, 0,
                     '2026-01-01', '2026-01-01', '2026-01-01');
                INSERT INTO commands VALUES
                    ('c1', 's1', 'r1', 'submit_query', '{"run_id":"r1"}', '2026-01-01');
                INSERT INTO events VALUES
                    ('s1', 1, 'e1', 'r1', 'run.queued', '{}', '2026-01-01');
                """
            )
            connection.commit()
            connection.close()

            store = SQLiteStore(db_path)
            store_again = SQLiteStore(db_path)
            self.assertIsNotNone(store_again.get_run("r1"))
            run = store.get_run("r1")
            assert run is not None
            self.assertEqual(run.kind, RunKind.CHAT)
            self.assertEqual(run.lane, RunLane.FOREGROUND)
            self.assertEqual(run.attempt, 1)

            messages = store.list_messages("s1")
            self.assertEqual(messages[0]["kind"], "chat")
            events = store.list_events("s1")
            self.assertEqual(events[0].event_version, 1)
            self.assertTrue(events[0].durable)

            command = store.get_command_record("c1")
            assert command is not None
            self.assertEqual(command["user_id"], "u1")

            connection = sqlite3.connect(db_path)
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            connection.close()
            self.assertEqual(version, 6)

    def test_fingerprint_is_stable(self) -> None:
        first = payload_fingerprint("submit_query", {"query": "a", "top_k": 3})
        second = payload_fingerprint("submit_query", {"top_k": 3, "query": "a"})
        third = payload_fingerprint("submit_query", {"query": "b", "top_k": 3})
        self.assertEqual(first, second)
        self.assertNotEqual(first, third)


class TaskQueueContractTest(unittest.TestCase):
    def test_claim_ack_and_reconcile(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "queue.sqlite3"
            store = SQLiteStore(db_path)
            queue = SQLiteTaskQueue(db_path, max_attempts=2)
            session = store.create_session("u1")
            _, run, _ = store.accept_submit(
                session_id=session.id,
                user_id="u1",
                command_id="task-1",
                command_type="submit_task",
                payload={"query": "任务"},
                run_type="compare",
                kind=RunKind.TASK,
                lane=RunLane.BACKGROUND,
                user_message="任务",
            )
            # Simulate a crash between the run commit and task insert.
            self.assertEqual(queue.reconcile(), 1)
            task = queue.claim("w1", 60)
            assert task is not None
            self.assertEqual(task.run_id, run.id)
            self.assertTrue(queue.extend(run.id, 60, "w1"))
            self.assertFalse(queue.extend(run.id, 60, "w2"))
            self.assertIsNone(queue.claim("w2", 60))
            queue.ack(run.id)
            self.assertEqual(queue.size(), 0)

    def test_nack_requeues_until_max_attempts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "queue.sqlite3"
            store = SQLiteStore(db_path)
            queue = SQLiteTaskQueue(db_path, max_attempts=2)
            session = store.create_session("u1")
            _, run, _ = store.accept_submit(
                session_id=session.id,
                user_id="u1",
                command_id="task-2",
                command_type="submit_task",
                payload={"query": "任务"},
                run_type="summarize",
                kind=RunKind.TASK,
                lane=RunLane.BACKGROUND,
                user_message="任务",
            )
            queue.put(
                Task(
                    run_id=run.id,
                    session_id=run.session_id,
                    type=run.type,
                    input=run.input,
                )
            )
            self.assertIsNotNone(queue.claim("w1", 60))
            self.assertEqual(queue.nack(run.id, "boom", retry_after=0), "queued")
            self.assertIsNotNone(queue.claim("w2", 60))
            self.assertEqual(queue.nack(run.id, "boom", retry_after=0), "dead")


if __name__ == "__main__":
    unittest.main(verbosity=2)
