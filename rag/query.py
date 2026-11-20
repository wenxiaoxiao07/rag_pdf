"""查询 RAG 索引。

先 build_index，再：
    python -m rag.query "大模型如何用于自动化渗透测试？" --top-k 5
    python -m rag.query "恶意域名检测" --year 2026 --section 检测

本模块只负责 CLI 参数与输出；索引加载、过滤和排序统一由 `rag/retriever.py`
的 `Retriever` 完成，避免和 answer/eval 走两套检索逻辑。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from .config import (
    BATCH_SIZE,
    BM25_WEIGHT,
    DEVICE,
    INDEX_DIR,
    MAX_LENGTH,
    RERANK,
    RERANK_DEVICE,
    RERANK_MODEL,
    RERANK_TOP_N,
    RETRIEVAL_CANDIDATE_K,
    RETRIEVAL_MODE,
    RRF_K,
)
from .retriever import Retriever


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="查询 RAG 索引")
    parser.add_argument("query", help="查询文本")
    parser.add_argument("--index-dir", default=str(INDEX_DIR))
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--paper-id", default="", help="按 paperId 过滤（精确匹配）")
    parser.add_argument("--year", type=int, default=0, help="按年份过滤")
    parser.add_argument("--section", default="", help="按 section/section_path 子串过滤")
    parser.add_argument("--keyword", default="", help="按论文关键词过滤（子串匹配）")
    parser.add_argument(
        "--retrieval-mode",
        default=RETRIEVAL_MODE,
        choices=["vector", "bm25", "hybrid"],
        help="检索模式：vector / bm25 / hybrid",
    )
    parser.add_argument(
        "--candidate-k",
        type=int,
        default=RETRIEVAL_CANDIDATE_K,
        help="hybrid 每路候选数",
    )
    parser.add_argument(
        "--rrf-k",
        type=int,
        default=RRF_K,
        help="RRF 融合常数",
    )
    parser.add_argument(
        "--bm25-weight",
        type=float,
        default=BM25_WEIGHT,
        help="hybrid 中 BM25 的 RRF 权重",
    )
    parser.add_argument("--rerank", action="store_true", default=RERANK, help="启用 cross-encoder 重排")
    parser.add_argument("--rerank-model", default=RERANK_MODEL)
    parser.add_argument("--rerank-top-n", type=int, default=RERANK_TOP_N)
    parser.add_argument("--rerank-device", default=RERANK_DEVICE, choices=["auto", "cuda", "cpu"])
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    parser.add_argument("--snippet-chars", type=int, default=300)
    parser.add_argument("--backend", default=None, choices=["qwen3", "hash"])
    parser.add_argument("--model", default=None, help="覆盖索引里的模型路径")
    parser.add_argument("--device", default=DEVICE, choices=["auto", "cuda", "cpu"])
    parser.add_argument("--batch-size", type=int, default=BATCH_SIZE)
    parser.add_argument("--max-length", type=int, default=MAX_LENGTH)
    parser.add_argument("--query-instruction", default=None)
    args = parser.parse_args(argv)

    index_dir = Path(args.index_dir).expanduser().resolve()
    try:
        retriever = Retriever(
            index_dir,
            backend=args.backend,
            model=args.model,
            device=args.device,
            batch_size=args.batch_size,
            max_length=args.max_length,
            query_instruction=args.query_instruction,
            retrieval_mode=args.retrieval_mode,
            candidate_k=args.candidate_k,
            rrf_k=args.rrf_k,
            bm25_weight=args.bm25_weight,
            rerank=args.rerank,
            rerank_model=args.rerank_model,
            rerank_top_n=args.rerank_top_n,
            rerank_device=args.rerank_device,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001
        print(f"初始化 embedding 失败：{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    filters = {
        "paper_id": args.paper_id,
        "year": args.year,
        "section": args.section,
        "keyword": args.keyword,
    }
    candidate_count = retriever.candidate_count(**filters)
    if candidate_count == 0:
        print("没有符合过滤条件的 chunk", file=sys.stderr)
        return 1

    results = retriever.search(args.query, top_k=max(0, args.top_k), **filters)

    if args.json:
        payload = []
        for rank, record in enumerate(results, start=1):
            item = dict(record)
            item["rank"] = rank
            payload.append(item)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    dim = int(retriever.embeddings.shape[1])
    print(f"query: {args.query}")
    print(
        f"index: backend={retriever.backend} model={retriever.model_path} "
        f"chunks={len(retriever.records)} parents={len(retriever.parents)} "
        f"dim={dim} candidates={candidate_count} mode={retriever.retrieval_mode} "
        f"rerank={'on' if retriever.rerank else 'off'}"
    )
    for rank, record in enumerate(results, start=1):
        authors = "、".join(record.get("authors") or [])
        section = record.get("section_path") or record.get("section") or "-"
        snippet = re.sub(r"\s+", " ", record.get("content") or "").strip()
        if args.snippet_chars and len(snippet) > args.snippet_chars:
            snippet = snippet[: args.snippet_chars] + "…"
        print(
            f"\n[{rank}] score={record['score']:.4f} | "
            f"{record.get('year') or '-'} | {record.get('title') or record.get('paperId')}"
        )
        print(
            f"    section: {section} | pages: {record.get('page_start')}-{record.get('page_end')} "
            f"| chunkId: {record.get('chunkId')}"
        )
        if authors:
            print(f"    authors: {authors}")
        print(f"    {snippet}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
