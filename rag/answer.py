"""RAG 答案生成：检索 top-k chunks → 组装带引用的上下文 → 调用 LLM。

用法：
    # 不接模型，验证检索/上下文/引用流程
    python -m rag.answer "多智能体系统有哪些安全防护技术？" --provider echo --show-context

    # OpenAI 兼容接口（vLLM / Ollama / LM Studio / 兼容 API）
    RAG_LLM_BACKEND=openai RAG_LLM_BASE_URL=http://127.0.0.1:8000/v1 \
    RAG_LLM_MODEL=Qwen3-8B python -m rag.answer "..."

    # 本地 transformers 模型
    RAG_LLM_BACKEND=local RAG_LLM_MODEL_PATH=/path/to/Qwen3-8B \
    python -m rag.answer "..."
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from .config import (
    ANSWER_MAX_CONTEXT_CHARS,
    ANSWER_TOP_K,
    DEVICE,
    INDEX_DIR,
    LLM_API_KEY,
    LLM_BACKEND,
    LLM_BASE_URL,
    LLM_ENABLE_THINKING,
    LLM_MAX_TOKENS,
    LLM_MODEL,
    LLM_MODEL_PATH,
    LLM_TEMPERATURE,
)
from .llm import build_llm_client
from .retriever import Retriever

SYSTEM_PROMPT = """你是论文知识库问答助手。只能依据用户提供的“检索片段”回答，不得使用片段之外的知识。
每个结论后必须标注来源，格式为 [chunkId]，例如 [多智能体系统安全防护技术研究综述:p0003:s0004]；
不要写成 [chunkId: ...]。
如果片段不足以回答，直接回答“根据当前检索内容无法回答”，并说明缺少什么信息。
不要编造 chunkId，不要输出片段之外的事实。回答使用中文，简洁、分点。"""

CITATION = re.compile(r"\[([^\[\]]+)\]")


def _expand_neighbors(results: list[dict], retriever: Retriever, radius: int) -> list[dict]:
    if radius <= 0:
        return list(results)
    items: list[dict] = []
    seen: set[str] = set()
    for result in results:
        chunk_id = result.get("chunkId")
        if chunk_id not in seen:
            items.append(result)
            seen.add(chunk_id)
        for neighbor in retriever.neighbors(chunk_id, radius=radius):
            if neighbor["chunkId"] in seen:
                continue
            items.append({**neighbor, "score": None, "is_neighbor": True})
            seen.add(neighbor["chunkId"])
    return items


def _format_context(items: list[dict], max_chars: int) -> str:
    blocks: list[str] = []
    remaining = max_chars
    for item in items:
        title = item.get("title") or item.get("paperId") or "-"
        section = item.get("section_path") or item.get("section") or "-"
        block = (
            f"chunkId: {item.get('chunkId')}\n"
            f"论文: {title}（{item.get('year') or '-'}）\n"
            f"章节: {section}\n"
            f"页码: {item.get('page_start')}-{item.get('page_end')}\n"
            f"内容:\n{(item.get('content') or '').strip()}"
        )
        if len(block) > remaining:
            if remaining < 500:
                break
            block = block[:remaining] + "\n...(内容截断)"
        blocks.append(block)
        remaining -= len(block)
        if remaining <= 0:
            break
    return "\n\n".join(blocks)


def _build_messages(question: str, context: str) -> list[dict]:
    user = (
        f"问题：{question}\n\n"
        f"检索片段：\n\n{context}\n\n"
        "请只依据以上片段回答，并在每个结论后标注 [chunkId]。"
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]


def _normalise_citation(value: str) -> str:
    value = value.strip()
    value = re.sub(r"^(?:chunkId|chunk_id)\s*[:：]\s*", "", value, flags=re.I)
    return value.strip()


def _normalise_answer(answer: str) -> str:
    """把模型常见的 [chunkId: xxx] 统一成 [xxx]，便于展示和校验。"""

    answer = re.sub(
        r"\[\s*chunkId\s*[:：]\s*([^\[\]]+)\]",
        r"[\1]",
        answer,
        flags=re.I,
    )
    return answer.strip()


def _extract_citations(answer: str, valid_ids: set[str]) -> tuple[list[str], list[str]]:
    cited: list[str] = []
    for raw in CITATION.findall(answer):
        value = _normalise_citation(raw)
        if value and value not in cited:
            cited.append(value)
    invalid = [value for value in cited if value not in valid_ids]
    return cited, invalid


def _model_label(client) -> str:
    path = getattr(client, "model_path", None)
    if isinstance(path, str) and path:
        return path
    model = getattr(client, "model", "")
    return model if isinstance(model, str) else type(model).__name__


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RAG 答案生成")
    parser.add_argument("question")
    parser.add_argument("--index-dir", default=str(INDEX_DIR))
    parser.add_argument("--top-k", type=int, default=ANSWER_TOP_K)
    parser.add_argument("--neighbors", type=int, default=0, help="每个命中块额外带入前后 N 个相邻块")
    parser.add_argument("--paper-id", default="")
    parser.add_argument("--year", type=int, default=0)
    parser.add_argument("--section", default="")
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
        help="Qwen3 等模型是否保留 thinking；默认关闭，避免推理过程占用答案 token",
    )
    parser.add_argument("--max-context-chars", type=int, default=ANSWER_MAX_CONTEXT_CHARS)
    parser.add_argument("--show-context", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    try:
        retriever = Retriever(args.index_dir)
    except Exception as exc:  # noqa: BLE001
        print(f"加载索引失败：{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    results = retriever.search(
        args.question,
        top_k=args.top_k,
        paper_id=args.paper_id,
        year=args.year,
        section=args.section,
    )
    if not results:
        print("没有检索到符合条件的内容", file=sys.stderr)
        return 1

    items = _expand_neighbors(results, retriever, args.neighbors)
    context = _format_context(items, args.max_context_chars)
    messages = _build_messages(args.question, context)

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
        )
    except Exception as exc:  # noqa: BLE001
        print(f"初始化 LLM 失败：{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    try:
        answer = client.chat(messages, temperature=args.temperature, max_tokens=args.max_tokens)
    except Exception as exc:  # noqa: BLE001
        print(f"生成失败：{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    answer = _normalise_answer(answer)
    if not answer:
        print(
            "模型没有输出最终答案（可能被 max_tokens 截断，或 thinking 占满了 token）。"
            "可尝试增大 --max-tokens，或关闭 thinking。",
            file=sys.stderr,
        )
        return 2

    valid_ids = {item["chunkId"] for item in items}
    cited, invalid = _extract_citations(answer, valid_ids)

    sources = [
        {
            "chunkId": item.get("chunkId"),
            "title": item.get("title"),
            "year": item.get("year"),
            "section": item.get("section"),
            "section_path": item.get("section_path"),
            "page_start": item.get("page_start"),
            "page_end": item.get("page_end"),
            "score": item.get("score"),
            "is_neighbor": bool(item.get("is_neighbor")),
        }
        for item in items
    ]

    payload = {
        "question": args.question,
        "answer": answer,
        "provider": args.provider,
        "model": _model_label(client),
        "citations": cited,
        "invalid_citations": invalid,
        "sources": sources,
    }

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    print(f"question: {args.question}")
    print(f"provider: {args.provider} model={_model_label(client)}")
    print(f"retrieved: {len(results)} (+{len(items) - len(results)} neighbors)")
    if args.show_context:
        print("\n--- context ---")
        print(context)
    print("\n--- answer ---")
    print(answer)
    print("\n--- sources ---")
    for rank, item in enumerate(items, start=1):
        section = item.get("section_path") or item.get("section") or "-"
        print(
            f"[{rank}] [{item.get('chunkId')}] {item.get('title') or item.get('paperId')} "
            f"({item.get('year') or '-'}) | {section} | p{item.get('page_start')}-{item.get('page_end')}"
        )
    if invalid:
        print(f"\n注意：回答中有未在上下文中出现的引用：{invalid}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
