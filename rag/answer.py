"""RAG 答案生成 CLI。

核心逻辑在 rag/answer_service.py，后端 worker 复用同一份服务。

用法：
    python -m rag.answer "多智能体系统有哪些安全防护技术？" --provider echo --show-context
    RAG_LLM_BACKEND=openai RAG_LLM_BASE_URL=http://127.0.0.1:8000/v1 \
    RAG_LLM_MODEL=Qwen3-8B python -m rag.answer "..."
    RAG_LLM_BACKEND=local RAG_LLM_MODEL_PATH=/path/to/Qwen3-1.7B \
    python -m rag.answer "..."
"""

from __future__ import annotations

import argparse
import json
import sys

from .answer_service import AnswerError, answer_question
from .config import (
    ANSWER_MAX_CONTEXT_CHARS,
    ANSWER_TOP_K,
    DEVICE,
    INDEX_DIR,
    LLM_API_KEY,
    LLM_BACKEND,
    LLM_BASE_URL,
    LLM_DEVICE_MAP,
    LLM_ENABLE_THINKING,
    LLM_LOAD_IN_4BIT,
    LLM_MAX_TOKENS,
    LLM_MODEL,
    LLM_MODEL_PATH,
    LLM_TEMPERATURE,
    BM25_WEIGHT,
    RERANK,
    RERANK_DEVICE,
    RERANK_MODEL,
    RERANK_TOP_N,
    RETRIEVAL_CANDIDATE_K,
    RETRIEVAL_MODE,
    RRF_K,
)
from .llm import build_llm_client
from .retriever import Retriever


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RAG 答案生成")
    parser.add_argument("question")
    parser.add_argument("--index-dir", default=str(INDEX_DIR))
    parser.add_argument("--top-k", type=int, default=ANSWER_TOP_K)
    parser.add_argument("--neighbors", type=int, default=0, help="每个命中块额外带入前后 N 个相邻块")
    parser.add_argument("--paper-id", default="")
    parser.add_argument("--year", type=int, default=0)
    parser.add_argument("--section", default="")
    parser.add_argument("--keyword", default="", help="按论文关键词过滤")
    parser.add_argument(
        "--retrieval-mode",
        default=RETRIEVAL_MODE,
        choices=["vector", "bm25", "hybrid"],
    )
    parser.add_argument("--candidate-k", type=int, default=RETRIEVAL_CANDIDATE_K)
    parser.add_argument("--rrf-k", type=int, default=RRF_K)
    parser.add_argument("--bm25-weight", type=float, default=BM25_WEIGHT)
    parser.add_argument("--rerank", action="store_true", default=RERANK)
    parser.add_argument("--rerank-model", default=RERANK_MODEL)
    parser.add_argument("--rerank-top-n", type=int, default=RERANK_TOP_N)
    parser.add_argument("--rerank-device", default=RERANK_DEVICE, choices=["auto", "cuda", "cpu"])
    parser.add_argument(
        "--no-parents",
        action="store_true",
        help="不把命中子块展开为父块上下文（用于对比父子块效果）",
    )
    parser.add_argument("--provider", default=LLM_BACKEND, choices=["echo", "openai", "local"])
    parser.add_argument("--base-url", default=LLM_BASE_URL)
    parser.add_argument("--api-key", default=LLM_API_KEY)
    parser.add_argument("--model", default="")
    parser.add_argument("--model-path", default="")
    parser.add_argument("--device", default=DEVICE, choices=["auto", "cuda", "cpu"])
    parser.add_argument("--temperature", type=float, default=LLM_TEMPERATURE)
    parser.add_argument("--max-tokens", type=int, default=LLM_MAX_TOKENS)
    parser.add_argument(
        "--enable-thinking",
        action="store_true",
        default=LLM_ENABLE_THINKING,
        help="Qwen3 等模型是否保留 thinking；默认关闭",
    )
    parser.add_argument(
        "--load-in-4bit",
        action="store_true",
        default=LLM_LOAD_IN_4BIT,
        help="本地 8B 使用 bitsandbytes 4-bit 量化",
    )
    parser.add_argument("--device-map", default=LLM_DEVICE_MAP)
    parser.add_argument("--max-context-chars", type=int, default=ANSWER_MAX_CONTEXT_CHARS)
    parser.add_argument("--show-context", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    try:
        retriever = Retriever(
            args.index_dir,
            retrieval_mode=args.retrieval_mode,
            candidate_k=args.candidate_k,
            rrf_k=args.rrf_k,
            bm25_weight=args.bm25_weight,
            rerank=args.rerank,
            rerank_model=args.rerank_model,
            rerank_top_n=args.rerank_top_n,
            rerank_device=args.rerank_device,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"加载索引失败：{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    try:
        client = build_llm_client(
            args.provider,
            base_url=args.base_url,
            api_key=args.api_key,
            model=args.model or LLM_MODEL,
            model_path=args.model_path or args.model or LLM_MODEL_PATH,
            device=args.device,
            max_tokens=args.max_tokens,
            enable_thinking=args.enable_thinking,
            load_in_4bit=args.load_in_4bit,
            device_map=args.device_map,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"初始化 LLM 失败：{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    try:
        result = answer_question(
            retriever,
            client,
            args.question,
            top_k=args.top_k,
            paper_id=args.paper_id,
            year=args.year,
            section=args.section,
            keyword=args.keyword,
            neighbors=args.neighbors,
            use_parents=not args.no_parents,
            max_context_chars=args.max_context_chars,
            temperature=args.temperature,
            max_tokens=args.max_tokens,
        )
    except AnswerError as exc:
        print(f"生成失败：{exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001
        print(f"生成失败：{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    payload = {
        "question": result.question,
        "answer": result.answer,
        "provider": result.provider,
        "model": result.model,
        "citations": result.citations,
        "invalid_citations": result.invalid_citations,
        "sources": result.sources,
    }

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    print(f"question: {result.question}")
    print(f"provider: {result.provider} model={result.model}")
    print(f"retrieved: {result.retrieved} (+{len(result.sources) - result.retrieved} neighbors)")
    if args.show_context:
        print("\n--- context ---")
        print(result.context)
    print("\n--- answer ---")
    print(result.answer)
    print("\n--- sources ---")
    for rank, source in enumerate(result.sources, start=1):
        section = source.get("section_path") or source.get("section") or "-"
        print(
            f"[{rank}] [{source.get('chunkId')}] {source.get('title') or '-'} "
            f"({source.get('year') or '-'}) | {section} | "
            f"p{source.get('page_start')}-{source.get('page_end')}"
        )
    if result.invalid_citations:
        print(
            f"\n注意：回答中有未在上下文中出现的引用：{result.invalid_citations}",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
