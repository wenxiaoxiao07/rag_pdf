"""Phase 1A: typed config, prompt registry, and lazy model registry."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from jinja2 import UndefinedError
from pydantic import ValidationError

from assistant.config import ConfigError, load_config
from assistant.context import (
    build_history,
    build_summary,
    has_self_reference,
    infer_active_paper,
    rewrite_query,
)
from assistant.models import ModelError, ModelRegistry
from assistant.prompts import PromptError, PromptRegistry
from rag.answer_service import _build_messages, answer_question
from rag.embedder import HashEmbedder
from rag.llm import EchoClient
from rag.steps import StepRecorder


class _FakeRetriever:
    def search(self, *args, **kwargs):
        return [
            {
                "chunkId": "p:c1",
                "paperId": "p",
                "title": "论文",
                "section": "1 方法",
                "section_path": "1 方法",
                "page_start": 1,
                "page_end": 1,
                "content": "片段内容",
                "score": 0.9,
            }
        ]

    def parent(self, chunk_id: str):
        return None

    def neighbors(self, chunk_id: str, radius: int = 1):
        return []


class _FakeLLM:
    provider = "fake"
    model = "fake"

    def __init__(self) -> None:
        self.messages: list[dict] = []

    def chat(self, messages, **kwargs):
        self.messages = messages
        return "答案 [p:c1]"


class ConfigTest(unittest.TestCase):
    def test_default_profile(self) -> None:
        config = load_config(env={})
        self.assertEqual(config.profile, "dev")
        self.assertEqual(config.models.chat.default, "echo")
        self.assertEqual(config.models.embedding.default, "qwen3")
        self.assertEqual(config.runtime.queue_backend, "sqlite")
        self.assertTrue(config.config_hash)
        self.assertTrue(config.storage.db_path.is_absolute())

    def test_profile_and_nested_env_overlay(self) -> None:
        config = load_config(
            profile="test",
            env={"ASSISTANT__SERVER__PORT": "9001"},
        )
        self.assertEqual(config.models.chat.default, "echo")
        self.assertEqual(config.models.embedding.default, "hash")
        self.assertEqual(config.server.port, 9001)

    def test_legacy_rag_env_is_mapped(self) -> None:
        config = load_config(
            env={
                "RAG_LLM_BACKEND": "local",
                "RAG_LLM_MODEL_PATH": "/tmp/fake-model",
                "RAG_DEVICE": "cpu",
                "RAG_EMBEDDING_BACKEND": "hash",
                "RAG_RERANK": "1",
                "SERVER_QUEUE_BACKEND": "memory",
            }
        )
        self.assertEqual(config.models.chat.default, "local-qwen")
        local = config.models.chat.definitions["local-qwen"]
        self.assertEqual(local.model_path, "/tmp/fake-model")
        self.assertEqual(local.device, "cpu")
        self.assertEqual(config.models.embedding.default, "hash")
        self.assertTrue(config.retrieval.rerank)
        self.assertEqual(config.runtime.queue_backend, "memory")

    def test_secret_is_only_an_env_reference(self) -> None:
        config = load_config(env={"RAG_LLM_API_KEY": "super-secret"})
        snapshot = config.to_snapshot()
        text = str(snapshot)
        self.assertIn("RAG_LLM_API_KEY", text)
        self.assertNotIn("super-secret", text)

    def test_unknown_key_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.yaml"
            path.write_text(
                """
defaults:
  schema_version: 1
  server:
    port: 8000
  storage:
    db_path: data/server.sqlite3
    index_dir: data/index
  models:
    chat:
      default: echo
      definitions:
        echo: {provider: echo}
    embedding:
      default: hash
      definitions:
        hash: {provider: hash}
  prompts:
    dir: config/prompts
  retrieval: {}
  answer: {}
  unknown_section: true
profiles:
  dev: {}
""",
                encoding="utf-8",
            )
            with self.assertRaises(ValidationError):
                load_config(path, env={})

    def test_unknown_profile(self) -> None:
        with self.assertRaises(ConfigError):
            load_config(profile="missing", env={})


class PromptTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.config = load_config(env={})
        cls.registry = PromptRegistry(cls.config.prompts.dir)

    def test_answer_v4_matches_hardcoded_messages(self) -> None:
        spec = self.registry.get("answer@v4")
        self.assertIs(spec, self.registry.get("answer@4"))
        for question, context in [
            ("测试问题", "片段内容"),
            ("Q\nline", "C1\n\nC2"),
        ]:
            self.assertEqual(
                spec.render_messages(question=question, context=context),
                _build_messages(question, context),
            )

    def test_unknown_prompt(self) -> None:
        with self.assertRaises(PromptError):
            self.registry.get("missing@v1")

    def test_strict_undefined_variable(self) -> None:
        spec = self.registry.get("answer@v4")
        with self.assertRaises(UndefinedError):
            spec.render_messages(question="缺少 context")

    def test_prompt_hash_is_stable(self) -> None:
        spec = self.registry.get("answer@v4")
        second = PromptRegistry(self.config.prompts.dir).get("answer@v4")
        self.assertEqual(spec.sha256, second.sha256)

    def test_answer_question_uses_prompt_and_records_identity(self) -> None:
        spec = self.registry.get("answer@v4")
        llm = _FakeLLM()
        result = answer_question(
            _FakeRetriever(),
            llm,
            "测试问题",
            top_k=1,
            prompt=spec,
        )
        self.assertEqual(result.prompt_id, "answer")
        self.assertEqual(result.prompt_version, "v4")
        self.assertEqual(result.prompt_hash, spec.sha256)
        self.assertEqual(llm.messages, spec.render_messages(question="测试问题", context=result.context))

    def test_step_events_and_history(self) -> None:
        events: list[tuple[str, dict]] = []
        result = answer_question(
            _FakeRetriever(),
            _FakeLLM(),
            "测试问题",
            top_k=1,
            history=[{"role": "user", "content": "上一问"}, {"role": "assistant", "content": "上一答"}],
            emit=lambda event_type, data: events.append((event_type, data)),
        )
        types = [event_type for event_type, _ in events]
        self.assertIn("step.started", types)
        self.assertIn("step.completed", types)
        names = [data.get("name") for event_type, data in events if event_type == "step.started"]
        self.assertEqual(names, ["retrieve", "generate", "cite.validate"])
        self.assertIn("step.completed", types)
        self.assertEqual(result.answer, "答案 [p:c1]")

    def test_step_recorder_marks_failure(self) -> None:
        events: list[tuple[str, dict]] = []
        with self.assertRaises(RuntimeError):
            with StepRecorder(lambda event_type, data: events.append((event_type, data))).step("bad"):
                raise RuntimeError("boom")
        self.assertEqual([event_type for event_type, _ in events], ["step.started", "step.failed"])
        self.assertEqual(events[-1][1]["status"], "failed")


class ContextTest(unittest.TestCase):
    def test_build_history_excludes_current_run_and_bounds_size(self) -> None:
        messages = [
            {"role": "user", "content": "旧问题", "run_id": "old"},
            {"role": "assistant", "content": "旧答案", "run_id": "old"},
            {"role": "user", "content": "当前问题", "run_id": "current"},
        ]
        history = build_history(messages, exclude_run_id="current", max_turns=2)
        self.assertEqual(
            history,
            [
                {"role": "user", "content": "旧问题"},
                {"role": "assistant", "content": "旧答案"},
            ],
        )

    def test_rewrite_and_summary(self) -> None:
        history = [{"role": "user", "content": "这篇论文的方法是什么？"}]
        self.assertTrue(has_self_reference("它的实验结果如何？"))
        self.assertEqual(
            rewrite_query("它的实验结果如何？", history),
            "这篇论文的方法是什么？ 它的实验结果如何？",
        )
        summary = build_summary(
            [
                {"role": "user", "content": "第一问"},
                {"role": "assistant", "content": "第一答"},
            ]
        )
        self.assertIn("用户：第一问", summary)
        self.assertIn("助手：第一答", summary)

    def test_infer_active_paper(self) -> None:
        self.assertEqual(
            infer_active_paper(
                [{"paperId": "p1"}, {"paperId": "p1"}, {"paperId": "p2"}],
                previous="p0",
            ),
            "p1",
        )
        self.assertEqual(infer_active_paper([], previous="p0"), "p0")


class ModelRegistryTest(unittest.TestCase):
    def test_test_profile_uses_echo_and_hash(self) -> None:
        config = load_config(profile="test", env={})
        registry = ModelRegistry(config)
        self.assertIsInstance(registry.chat(), EchoClient)
        self.assertIsInstance(registry.embedding(), HashEmbedder)
        self.assertIs(registry.chat(), registry.chat())
        self.assertIs(registry.embedding(), registry.embedding())
        self.assertTrue(registry.health("chat")["ok"])
        self.assertTrue(registry.health("embedding")["ok"])

    def test_unknown_model(self) -> None:
        registry = ModelRegistry(load_config(profile="test", env={}))
        with self.assertRaises(ModelError):
            registry.chat("missing")

    def test_api_key_health_without_secret(self) -> None:
        registry = ModelRegistry(load_config(profile="api", env={}))
        health = registry.health("chat")
        self.assertFalse(health["ok"])
        self.assertTrue(any("RAG_LLM_API_KEY" in item for item in health["issues"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
