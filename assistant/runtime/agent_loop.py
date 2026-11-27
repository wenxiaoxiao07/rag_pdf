"""Bounded background agent tasks.

This is intentionally not a general planner. Each task is a fixed, auditable
pipeline over four read-only capabilities:

    retrieve -> (summarize | compare) -> cite.validate

The loop checks cancellation and the run inbox between steps, so a long task can
be steered without sharing mutable process state.
"""

from __future__ import annotations

from typing import Any, Callable

from rag.answer_service import (
    AnswerCancelled,
    AnswerResult,
    NoResultsError,
    _extract_citations,
    _format_context,
    _normalise_answer,
    _sources,
    model_label,
)
from rag.steps import StepRecorder

InboxPoller = Callable[[], list[dict[str, Any]]]


class AgentRunner:
    def __init__(
        self,
        retriever: Any,
        llm: Any,
        *,
        prompts: Any | None = None,
        max_context_chars: int = 12000,
        temperature: float = 0.0,
        max_tokens: int = 2048,
    ) -> None:
        self.retriever = retriever
        self.llm = llm
        self.prompts = prompts
        self.max_context_chars = max_context_chars
        self.temperature = temperature
        self.max_tokens = max_tokens

    def run(
        self,
        question: str,
        *,
        task_type: str,
        paper_ids: list[str] | None = None,
        top_k: int = 6,
        emit: Callable[[str, dict[str, Any]], None] | None = None,
        cancel_check: Callable[[], bool] | None = None,
        poll_inbox: InboxPoller | None = None,
    ) -> AnswerResult:
        steps = StepRecorder(emit)
        steers = self._drain_inbox(poll_inbox)
        task_question = question
        if steers:
            task_question = (
                question
                + "\n\n用户在任务执行期间追加的要求：\n"
                + "\n".join(f"- {item}" for item in steers)
            )

        mode = task_type
        if mode == "deep_analysis":
            mode = "compare" if paper_ids else "summarize"
        if mode not in {"compare", "summarize"}:
            raise ValueError(f"未知后台任务类型：{task_type}")

        with steps.step("retrieve", kind="retrieval"):
            items, results = self._retrieve(
                task_question,
                paper_ids=paper_ids or [],
                top_k=top_k,
            )
            if not items:
                raise NoResultsError("没有检索到符合条件的内容")
            context = self._build_context(items, paper_ids or [])
            sources = _sources(items)
            if emit is not None:
                emit(
                    "retrieval.completed",
                    {
                        "retrieved": len(results),
                        "neighbors": 0,
                        "parents": 0,
                        "context_chars": len(context),
                        "sources": sources,
                    },
                )

        if cancel_check is not None and cancel_check():
            raise AnswerCancelled("用户取消了本次运行")

        # A steer may arrive while retrieval is running.
        late_steers = self._drain_inbox(poll_inbox)
        if late_steers:
            task_question += "\n\n用户在任务执行期间追加的要求：\n" + "\n".join(
                f"- {item}" for item in late_steers
            )

        prompt_id = mode
        prompt = None
        if self.prompts is not None:
            prompt = self.prompts.get(f"{mode}@v1")
            prompt_id = prompt.id
        with steps.step(mode, kind="llm"):
            messages = self._messages(
                prompt,
                question=task_question,
                context=context,
                papers="、".join(self._paper_ids(items)),
            )
            answer = self.llm.chat(
                messages,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
            )

        if cancel_check is not None and cancel_check():
            raise AnswerCancelled("用户取消了本次运行")

        with steps.step("cite.validate", kind="validation"):
            answer = _normalise_answer(answer)
            if not answer:
                raise ValueError("模型没有输出最终答案")
            valid_ids = {str(item.get("chunkId")) for item in items}
            cited, invalid = _extract_citations(answer, valid_ids)

        return AnswerResult(
            question=question,
            answer=answer,
            citations=cited,
            invalid_citations=invalid,
            sources=sources,
            provider=getattr(self.llm, "provider", "unknown"),
            model=model_label(self.llm),
            prompt_id=prompt_id,
            prompt_version=str(getattr(prompt, "version", "v1")),
            prompt_hash=str(getattr(prompt, "sha256", "")),
            retrieval_query=question,
            context=context,
            retrieved=len(results),
            context_chars=len(context),
        )

    # ------------------------------------------------------------------
    # tools
    # ------------------------------------------------------------------
    def _retrieve(
        self,
        question: str,
        *,
        paper_ids: list[str],
        top_k: int,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        if not paper_ids:
            results = self.retriever.search(question, top_k=top_k)
            return list(results), list(results)

        results: list[dict[str, Any]] = []
        for paper_id in paper_ids[:4]:
            found = self.retriever.search(
                question,
                top_k=min(top_k, 4),
                paper_id=paper_id,
            )
            results.extend(found)
        return list(results), list(results)

    def _build_context(self, items: list[dict[str, Any]], paper_ids: list[str]) -> str:
        if not paper_ids:
            return _format_context(items, self.max_context_chars)
        groups: dict[str, list[dict[str, Any]]] = {}
        for item in items:
            paper_id = str(item.get("paperId") or "unknown")
            groups.setdefault(paper_id, []).append(item)
        remaining = self.max_context_chars
        blocks: list[str] = []
        for paper_id, group in groups.items():
            block = _format_context(group, max(500, remaining // max(1, len(groups))))
            blocks.append(f"论文 {paper_id}：\n{block}")
            remaining -= len(block)
            if remaining <= 0:
                break
        return "\n\n".join(blocks)

    @staticmethod
    def _paper_ids(items: list[dict[str, Any]]) -> list[str]:
        seen: list[str] = []
        for item in items:
            paper_id = str(item.get("paperId") or "").strip()
            if paper_id and paper_id not in seen:
                seen.append(paper_id)
        return seen

    @staticmethod
    def _drain_inbox(poll_inbox: InboxPoller | None) -> list[str]:
        if poll_inbox is None:
            return []
        messages: list[str] = []
        for item in poll_inbox() or []:
            content = str(item.get("content") or "").strip()
            if content:
                messages.append(content)
        return messages

    @staticmethod
    def _messages(
        prompt: Any | None,
        *,
        question: str,
        context: str,
        papers: str,
    ) -> list[dict[str, str]]:
        if prompt is not None:
            return prompt.render_messages(
                question=question,
                context=context,
                papers=papers,
            )
        return [
            {
                "role": "system",
                "content": (
                    "你是论文知识库助手，只能依据检索片段回答，"
                    "每个结论后标注 [chunkId]，不要编造。"
                ),
            },
            {
                "role": "user",
                "content": f"任务：{question}\n\n论文：{papers}\n\n片段：\n{context}",
            },
        ]
