"""Bounded background agent loop tests."""

from __future__ import annotations

import unittest

from assistant.config import load_config
from assistant.prompts import PromptRegistry
from assistant.runtime.agent_loop import AgentRunner


class FakeRetriever:
    def __init__(self) -> None:
        self.records = {
            "p1": {
                "chunkId": "p1:c1",
                "paperId": "p1",
                "title": "论文一",
                "section": "1 方法",
                "section_path": "1 方法",
                "page_start": 1,
                "page_end": 1,
                "content": "论文一的方法内容",
                "score": 0.9,
            },
            "p2": {
                "chunkId": "p2:c1",
                "paperId": "p2",
                "title": "论文二",
                "section": "1 方法",
                "section_path": "1 方法",
                "page_start": 1,
                "page_end": 1,
                "content": "论文二的方法内容",
                "score": 0.8,
            },
        }

    def search(self, query, *, top_k=6, paper_id="", **_kwargs):
        if paper_id:
            return [self.records[paper_id]] if paper_id in self.records else []
        return list(self.records.values())[:top_k]


class FakeLLM:
    provider = "fake"
    model = "fake"

    def __init__(self) -> None:
        self.messages: list[dict] = []

    def chat(self, messages, **_kwargs):
        self.messages = messages
        return "对比结论 [p1:c1]"


class AgentRunnerTest(unittest.TestCase):
    def setUp(self) -> None:
        config = load_config(profile="test", env={})
        self.prompts = PromptRegistry(config.prompts.dir)
        self.llm = FakeLLM()
        self.runner = AgentRunner(
            FakeRetriever(),
            self.llm,
            prompts=self.prompts,
            max_context_chars=4000,
        )

    def test_compare_emits_steps_and_citations(self) -> None:
        events: list[tuple[str, dict]] = []
        result = self.runner.run(
            "比较方法",
            task_type="compare",
            paper_ids=["p1", "p2"],
            emit=lambda event_type, data: events.append((event_type, data)),
        )
        self.assertEqual(result.prompt_id, "compare")
        self.assertEqual(result.citations, ["p1:c1"])
        self.assertIn("论文 p1", result.context)
        names = [data.get("name") for event_type, data in events if event_type == "step.started"]
        self.assertEqual(names, ["retrieve", "compare", "cite.validate"])

    def test_summarize_uses_prompt(self) -> None:
        result = self.runner.run("总结方法", task_type="summarize")
        self.assertEqual(result.prompt_id, "summarize")
        self.assertEqual(result.citations, ["p1:c1"])

    def test_steer_is_injected_into_prompt(self) -> None:
        # First poll is before retrieval; second poll is after retrieval.
        queue = [
            [{"content": "补充对比实验结果"}],
            [{"content": "不要展开背景"}],
            [],
        ]

        def poll():
            return queue.pop(0) if queue else []

        result = self.runner.run(
            "比较方法",
            task_type="compare",
            paper_ids=["p1"],
            poll_inbox=poll,
        )
        self.assertEqual(result.answer, "对比结论 [p1:c1]")
        user_message = self.llm.messages[-1]["content"]
        self.assertIn("补充对比实验结果", user_message)
        self.assertIn("不要展开背景", user_message)


if __name__ == "__main__":
    unittest.main(verbosity=2)
