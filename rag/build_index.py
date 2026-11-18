"""从 data/paper_cache/*/chunk.json 构建 RAG 索引。

产物（默认 data/index/）：
    embeddings.npy   float32, L2 normalized
    chunks.jsonl     每个 chunk 的元数据 + 正文
    manifest.json    模型、维度、chunk 数、chunk_type 分布、query instruction 等

用法：
    # 真实模型（先在 rag/config.py 或环境变量里填模型路径）
    python -m rag.build_index

    # 不加载模型，只验证索引/查询流程
    python -m rag.build_index --backend hash --output-dir .tmp/rag_smoke
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

from .config import (
    BATCH_SIZE,
    DEVICE,
    EMBEDDING_BACKEND,
    EMBEDDING_MODEL,
    HASH_DIM,
    INDEX_DIR,
    MAX_LENGTH,
    PAPER_CACHE_DIR,
    QUERY_INSTRUCTION,
)
from .embedder import build_embedder


def load_records(cache_dir: Path) -> tuple[list[dict], int, list[int]]:
    """读取所有 chunk.json，拍平成索引记录。"""

    records: list[dict] = []
    paper_ids: set[str] = set()
    chunker_versions: set[int] = set()

    for path in sorted(cache_dir.glob("*/chunk.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        paper = payload.get("paper") or {}
        chunks = payload.get("chunks") or []
        paper_id = str(payload.get("paperId") or path.parent.name)
        paper_ids.add(paper_id)
        version = payload.get("chunker_version")
        if isinstance(version, int):
            chunker_versions.add(version)

        kept = 0
        for chunk in chunks:
            content = str(chunk.get("content") or "").strip()
            chunk_id = str(chunk.get("chunkId") or "").strip()
            if not content or not chunk_id:
                continue
            metadata = chunk.get("metadata") or {}
            records.append(
                {
                    "chunkId": chunk_id,
                    "paperId": str(chunk.get("paperId") or paper_id),
                    "title": paper.get("title") or "",
                    "authors": list(paper.get("authors") or []),
                    "year": paper.get("year"),
                    "venue": paper.get("venue"),
                    "doi": paper.get("doi"),
                    "section": chunk.get("section") or "",
                    "section_path": metadata.get("section_path") or "",
                    "section_level": metadata.get("section_level") or 0,
                    "chunk_type": metadata.get("chunk_type") or "",
                    "is_front_matter": bool(metadata.get("is_front_matter")),
                    "chunk_flags": list(metadata.get("chunk_flags") or []),
                    "page_start": chunk.get("page_start"),
                    "page_end": chunk.get("page_end"),
                    "content": content,
                }
            )
            kept += 1
        print(f"  {path.parent.name}: {kept} chunks", flush=True)

    # chunkId 去重；正常情况下应全部唯一。
    seen: set[str] = set()
    unique: list[dict] = []
    for record in records:
        if record["chunkId"] in seen:
            continue
        seen.add(record["chunkId"])
        unique.append(record)

    return unique, len(paper_ids), sorted(chunker_versions)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="从 paper_cache 构建 RAG 索引")
    parser.add_argument("--cache-dir", default=str(PAPER_CACHE_DIR), help="paper_cache 根目录")
    parser.add_argument("--output-dir", default=str(INDEX_DIR), help="索引输出目录")
    parser.add_argument("--backend", default=EMBEDDING_BACKEND, choices=["qwen3", "hash"])
    parser.add_argument("--model", default=EMBEDDING_MODEL, help="Qwen3-Embedding 本地路径或 HF 仓库名")
    parser.add_argument("--device", default=DEVICE, choices=["auto", "cuda", "cpu"])
    parser.add_argument("--batch-size", type=int, default=BATCH_SIZE)
    parser.add_argument("--max-length", type=int, default=MAX_LENGTH)
    parser.add_argument("--query-instruction", default=QUERY_INSTRUCTION)
    parser.add_argument("--hash-dim", type=int, default=HASH_DIM)
    args = parser.parse_args(argv)

    cache_dir = Path(args.cache_dir).expanduser().resolve()
    if not cache_dir.is_dir():
        print(f"paper_cache 不存在：{cache_dir}", file=sys.stderr)
        return 2

    print(f"读取 {cache_dir} …", flush=True)
    records, paper_count, versions = load_records(cache_dir)
    if not records:
        print("没有可索引的 chunk", file=sys.stderr)
        return 2
    print(f"共 {paper_count} 篇，{len(records)} 个 chunk，chunker_version={versions}", flush=True)

    try:
        embedder = build_embedder(
            args.backend,
            args.model,
            device=args.device,
            max_length=args.max_length,
            batch_size=args.batch_size,
            query_instruction=args.query_instruction,
            hash_dim=args.hash_dim,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"初始化 embedding 失败：{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    print(
        f"embedding backend={args.backend} model={getattr(embedder, 'model_path', args.model)} dim={embedder.dim} "
        f"device={getattr(embedder, 'device', 'cpu')}",
        flush=True,
    )
    texts = [record["content"] for record in records]
    vectors = embedder.encode_documents(texts)
    if vectors.shape != (len(records), embedder.dim):
        print(f"embedding 形状异常：{vectors.shape}", file=sys.stderr)
        return 2

    output_dir = Path(args.output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    embeddings_path = output_dir / "embeddings.npy"
    chunks_path = output_dir / "chunks.jsonl"
    manifest_path = output_dir / "manifest.json"

    np.save(embeddings_path, vectors.astype(np.float32))
    with chunks_path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    chunk_type_counts: dict[str, int] = {}
    for record in records:
        chunk_type = str(record.get("chunk_type") or "untagged")
        chunk_type_counts[chunk_type] = chunk_type_counts.get(chunk_type, 0) + 1

    manifest = {
        "index_version": 2,
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "backend": args.backend,
        "model": getattr(embedder, "model_path", args.model),
        "model_path": getattr(embedder, "model_path", args.model),
        "dim": int(vectors.shape[1]),
        "normalized": True,
        "max_length": args.max_length,
        "batch_size": args.batch_size,
        "query_instruction": args.query_instruction,
        "chunk_count": len(records),
        "paper_count": paper_count,
        "chunker_versions": versions,
        "chunk_type_counts": dict(sorted(chunk_type_counts.items())),
        "source_dir": str(cache_dir),
        "embeddings_file": embeddings_path.name,
        "chunks_file": chunks_path.name,
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    size_mb = (embeddings_path.stat().st_size + chunks_path.stat().st_size) / 1024 / 1024
    print(
        f"索引已写入 {output_dir}（{len(records)} chunks，dim={vectors.shape[1]}，约 {size_mb:.1f} MB）",
        flush=True,
    )
    print(f"  {embeddings_path.name}\n  {chunks_path.name}\n  {manifest_path.name}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
