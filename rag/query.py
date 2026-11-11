"""查询 RAG 索引。

先 build_index，再：
    python -m rag.query "大模型如何用于自动化渗透测试？" --top-k 5
    python -m rag.query "恶意域名检测" --year 2026 --section 检测
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np

from .config import BATCH_SIZE, DEVICE, INDEX_DIR, MAX_LENGTH
from .embedder import build_embedder


def load_index(index_dir: Path):
    manifest_path = index_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"找不到 {manifest_path}，请先运行 python -m rag.build_index")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    embeddings_path = index_dir / manifest.get("embeddings_file", "embeddings.npy")
    chunks_path = index_dir / manifest.get("chunks_file", "chunks.jsonl")
    embeddings = np.load(embeddings_path, allow_pickle=False)
    records = [
        json.loads(line)
        for line in chunks_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if len(records) != embeddings.shape[0]:
        raise ValueError(f"索引不一致：chunks={len(records)} embeddings={embeddings.shape}")
    return manifest, embeddings, records


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="查询 RAG 索引")
    parser.add_argument("query", help="查询文本")
    parser.add_argument("--index-dir", default=str(INDEX_DIR))
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--paper-id", default="", help="按 paperId 过滤（精确匹配）")
    parser.add_argument("--year", type=int, default=0, help="按年份过滤")
    parser.add_argument("--section", default="", help="按 section/section_path 子串过滤")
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
        manifest, embeddings, records = load_index(index_dir)
    except Exception as exc:  # noqa: BLE001
        print(str(exc), file=sys.stderr)
        return 2

    backend = args.backend or manifest.get("backend", "qwen3")
    model_path = args.model or manifest.get("model_path") or ""
    query_instruction = args.query_instruction or manifest.get("query_instruction") or ""
    dim = int(embeddings.shape[1])

    try:
        embedder = build_embedder(
            backend,
            model_path,
            device=args.device,
            max_length=args.max_length,
            batch_size=args.batch_size,
            query_instruction=query_instruction,
            hash_dim=dim,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"初始化 embedding 失败：{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    if int(embedder.dim) != dim:
        print(
            f"维度不一致：索引 dim={dim}，当前 embedding dim={embedder.dim}。"
            "请使用与建索引相同的模型/后端。",
            file=sys.stderr,
        )
        return 2

    query_vector = embedder.encode_query(args.query)

    mask = np.ones(len(records), dtype=bool)
    if args.paper_id:
        mask &= np.array([record.get("paperId") == args.paper_id for record in records])
    if args.year:
        mask &= np.array([record.get("year") == args.year for record in records])
    if args.section:
        needle = args.section.lower()
        mask &= np.array(
            [
                needle
                in (
                    str(record.get("section") or "")
                    + " "
                    + str(record.get("section_path") or "")
                ).lower()
                for record in records
            ]
        )

    candidate_indices = np.where(mask)[0]
    if candidate_indices.size == 0:
        print("没有符合过滤条件的 chunk", file=sys.stderr)
        return 1

    scores = embeddings[candidate_indices] @ query_vector
    order = candidate_indices[np.argsort(-scores)]
    top = order[: max(0, args.top_k)]

    if args.json:
        payload = []
        for rank, index in enumerate(top, start=1):
            record = dict(records[index])
            record["rank"] = rank
            record["score"] = float(scores[np.where(candidate_indices == index)[0][0]])
            payload.append(record)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    print(f"query: {args.query}")
    print(
        f"index: backend={backend} model={manifest.get('model_path') or model_path} "
        f"chunks={len(records)} dim={dim} candidates={candidate_indices.size}"
    )
    for rank, index in enumerate(top, start=1):
        record = records[index]
        score = float(scores[np.where(candidate_indices == index)[0][0]])
        authors = "、".join(record.get("authors") or [])
        section = record.get("section_path") or record.get("section") or "-"
        snippet = re.sub(r"\s+", " ", record.get("content") or "").strip()
        if args.snippet_chars and len(snippet) > args.snippet_chars:
            snippet = snippet[: args.snippet_chars] + "…"
        print(f"\n[{rank}] score={score:.4f} | {record.get('year') or '-'} | {record.get('title') or record.get('paperId')}")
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
