"""RAG 执行器适配层：把 rag 库包装成 AnswerUnit 端口。

这是 server 唯一直接依赖 rag 包的模块；替换成其他执行器不影响调度/worker。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from assistant.runtime.agent_loop import AgentRunner
from assistant.workspace import current_snapshot_id
from rag import config as rag_config
from rag.answer_service import answer_question
from rag.llm import build_llm_client
from rag.retriever import Retriever

from server.domain.models import AnswerResult


class RagAnswerUnit:
    def __init__(
        self,
        index_dir: str | Path,
        *,
        provider: str | None = None,
        model: str | None = None,
        model_path: str | None = None,
        base_url: str | None = None,
        api_key: str | None = None,
        device: str | None = None,
        max_tokens: int | None = None,
        enable_thinking: bool | None = None,
        model_registry: Any | None = None,
        prompt_registry: Any | None = None,
        prompt_ref: str = "answer@v4",
        retrieval_config: Any | None = None,
        answer_config: Any | None = None,
    ) -> None:
        self.index_dir = Path(index_dir)
        self.provider = provider or rag_config.LLM_BACKEND
        self.model = model if model is not None else rag_config.LLM_MODEL
        self.model_path = model_path if model_path is not None else rag_config.LLM_MODEL_PATH
        self.base_url = base_url if base_url is not None else rag_config.LLM_BASE_URL
        self.api_key = api_key if api_key is not None else rag_config.LLM_API_KEY
        self.device = device or rag_config.DEVICE
        self.max_tokens = max_tokens or (
            answer_config.max_tokens if answer_config is not None else rag_config.LLM_MAX_TOKENS
        )
        self.enable_thinking = (
            rag_config.LLM_ENABLE_THINKING if enable_thinking is None else enable_thinking
        )
        self.model_registry = model_registry
        self.prompt_registry = prompt_registry
        self.prompt_ref = prompt_ref
        self.retrieval_config = retrieval_config
        self.answer_config = answer_config
        self._retriever: Retriever | None = None
        self._llm = None
        self._agent: AgentRunner | None = None
        self._index_snapshot_id: str | None = None

    def _ensure(self) -> None:
        snapshot = current_snapshot_id(self.index_dir)
        if self._retriever is None or snapshot != self._index_snapshot_id:
            embedder = (
                self.model_registry.embedding()
                if self.model_registry is not None
                else None
            )
            kwargs: dict[str, Any] = {"embedder": embedder}
            if self.retrieval_config is not None:
                cfg = self.retrieval_config
                kwargs.update(
                    retrieval_mode=cfg.mode,
                    candidate_k=cfg.candidate_k,
                    rrf_k=cfg.rrf_k,
                    bm25_weight=cfg.bm25_weight,
                    bm25_k1=cfg.bm25_k1,
                    bm25_b=cfg.bm25_b,
                    rerank=cfg.rerank,
                    rerank_model=cfg.rerank_model,
                    rerank_top_n=cfg.rerank_top_n,
                    rerank_batch_size=cfg.rerank_batch_size,
                    rerank_max_length=cfg.rerank_max_length,
                )
            self._retriever = Retriever(str(self.index_dir), **kwargs)
            self._index_snapshot_id = snapshot
            self._agent = None
        if self._llm is None:
            if self.model_registry is not None:
                self._llm = self.model_registry.chat()
            else:
                self._llm = build_llm_client(
                    self.provider,
                    base_url=self.base_url,
                    api_key=self.api_key,
                    model=self.model,
                    model_path=self.model_path,
                    device=self.device,
                    max_tokens=self.max_tokens,
                    enable_thinking=self.enable_thinking,
                )
        if self._agent is None and self._retriever is not None and self._llm is not None:
            self._agent = AgentRunner(
                self._retriever,
                self._llm,
                prompts=self.prompt_registry,
                max_context_chars=(
                    self.answer_config.max_context_chars
                    if self.answer_config is not None
                    else rag_config.ANSWER_MAX_CONTEXT_CHARS
                ),
                temperature=(
                    self.answer_config.temperature
                    if self.answer_config is not None
                    else rag_config.LLM_TEMPERATURE
                ),
                max_tokens=self.max_tokens,
            )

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
        self._ensure()
        assert self._retriever is not None
        assert self._llm is not None
        if task_type in {"compare", "summarize", "deep_analysis"}:
            assert self._agent is not None
            result = self._agent.run(
                query,
                task_type=task_type,
                paper_ids=paper_ids or ([paper_id] if paper_id else []),
                top_k=top_k,
                emit=emit,
                cancel_check=cancel_check,
                poll_inbox=poll_inbox,
            )
            return self._to_answer_result(result)
        prompt = (
            self.prompt_registry.get(self.prompt_ref)
            if self.prompt_registry is not None
            else None
        )
        result = answer_question(
            self._retriever,
            self._llm,
            query,
            top_k=top_k,
            paper_id=paper_id,
            year=year,
            section=section,
            keyword=keyword,
            neighbors=neighbors,
            use_parents=use_parents,
            max_context_chars=(
                self.answer_config.max_context_chars
                if self.answer_config is not None
                else rag_config.ANSWER_MAX_CONTEXT_CHARS
            ),
            temperature=(
                self.answer_config.temperature
                if self.answer_config is not None
                else rag_config.LLM_TEMPERATURE
            ),
            max_tokens=self.max_tokens,
            prompt=prompt,
            history=history,
            summary=summary,
            retrieval_query=retrieval_query,
            emit=emit,
            cancel_check=cancel_check,
        )
        return self._to_answer_result(result)

    @staticmethod
    def _to_answer_result(result: Any) -> AnswerResult:
        return AnswerResult(
            answer=result.answer,
            citations=result.citations,
            invalid_citations=result.invalid_citations,
            sources=result.sources,
            provider=result.provider,
            model=result.model,
            prompt_id=result.prompt_id,
            prompt_version=result.prompt_version,
            prompt_hash=result.prompt_hash,
            retrieval_query=result.retrieval_query,
            context=result.context,
            retrieved=result.retrieved,
            context_chars=result.context_chars,
        )
