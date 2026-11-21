"""从 data/paper_cache/*/chunk.json 构建 RAG 索引。

产物（默认 data/index/）：
    embeddings.npy   float32, L2 normalized（只对应子块）
    chunks.jsonl     每个子块的元数据 + 正文 + parent_chunk_id + keywords
    parents.jsonl    父块上下文 + child_ids（不参与 embedding）
    manifest.json    模型、维度、chunk/parent 数、chunk_type 分布、query instruction 等

默认排除 `front_matter` / `back_matter` / `image` 三类块；`title` / `abstract` /
`table` 仍保留。可以用 `--exclude-types ""` 临时索引全部非空块。

用法：
    # 真实模型（先在 rag/config.py 或环境变量里填模型路径）
    python -m rag.build_index

    # 不加载模型，只验证索引/查询流程
    python -m rag.build_index --backend hash --output-dir .tmp/rag_smoke

    # 内容只改了一部分时，复用旧索引中未变化块的 embeddings
    python -m rag.build_index --reuse-embeddings-from data/index_v1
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
from .index_store import load_index as load_existing_index


DEFAULT_EXCLUDED_TYPES = ("front_matter", "back_matter", "image")


def _parse_types(raw: str) -> set[str]:
    return {part.strip() for part in str(raw or "").split(",") if part.strip()}


def load_records(
    cache_dir: Path,
    excluded_types: set[str] | None = None,
) -> tuple[list[dict], int, list[int], dict]:
    """读取所有 chunk.json，拍平成索引记录。

    返回 `(records, paper_count, chunker_versions, stats)`；`stats` 记录源 chunk
    总数、源类型分布和被排除的类型数量，便于写 manifest 和诊断。
    """

    excluded = set(excluded_types or ())
    records: list[dict] = []
    paper_ids: set[str] = set()
    chunker_versions: set[int] = set()
    source_type_counts: dict[str, int] = {}
    excluded_counts: dict[str, int] = {}
    source_total = 0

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
            source_total += 1
            metadata = chunk.get("metadata") or {}
            chunk_type = str(metadata.get("chunk_type") or "")
            source_type_counts[chunk_type or "untagged"] = (
                source_type_counts.get(chunk_type or "untagged", 0) + 1
            )
            if chunk_type in excluded:
                excluded_counts[chunk_type] = excluded_counts.get(chunk_type, 0) + 1
                continue

            content = str(chunk.get("content") or "").strip()
            chunk_id = str(chunk.get("chunkId") or "").strip()
            if not content or not chunk_id:
                continue
            records.append(
                {
                    "chunkId": chunk_id,
                    "paperId": str(chunk.get("paperId") or paper_id),
                    "title": paper.get("title") or "",
                    "authors": list(paper.get("authors") or []),
                    "keywords": list(paper.get("keywords") or []),
                    "year": paper.get("year"),
                    "venue": paper.get("venue"),
                    "doi": paper.get("doi"),
                    "section": chunk.get("section") or "",
                    "section_path": metadata.get("section_path") or "",
                    "section_level": metadata.get("section_level") or 0,
                    "chunk_type": chunk_type,
                    "is_front_matter": bool(metadata.get("is_front_matter")),
                    "chunk_flags": list(metadata.get("chunk_flags") or []),
                    "parent_chunk_id": chunk.get("parent_chunk_id")
                    or metadata.get("parent_chunk_id"),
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

    stats = {
        "source_chunk_count": source_total,
        "source_chunk_type_counts": dict(sorted(source_type_counts.items())),
        "excluded_counts": dict(sorted(excluded_counts.items())),
    }
    return unique, len(paper_ids), sorted(chunker_versions), stats


def load_parents(cache_dir: Path) -> list[dict]:
    """读取 chunk.json 的 parents，拍平成索引目录用的父块记录。

    父块不参与 embedding，只保存完整上下文和 child_ids；检索命中子块后由
    Retriever 回填父块。
    """

    parents: list[dict] = []
    for path in sorted(cache_dir.glob("*/chunk.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        paper = payload.get("paper") or {}
        paper_id = str(payload.get("paperId") or path.parent.name)
        for parent in payload.get("parents") or []:
            if not isinstance(parent, dict):
                continue
            content = str(parent.get("content") or "").strip()
            parent_id = str(parent.get("parentId") or parent.get("parent_chunk_id") or "").strip()
            if not content or not parent_id:
                continue
            metadata = parent.get("metadata") or {}
            parents.append(
                {
                    "parentId": parent_id,
                    "paperId": str(parent.get("paperId") or paper_id),
                    "title": paper.get("title") or "",
                    "authors": list(paper.get("authors") or []),
                    "keywords": list(paper.get("keywords") or []),
                    "year": paper.get("year"),
                    "venue": paper.get("venue"),
                    "doi": paper.get("doi"),
                    "section": parent.get("section") or "",
                    "section_path": metadata.get("section_path") or "",
                    "section_level": metadata.get("section_level") or 0,
                    "child_ids": list(parent.get("child_ids") or []),
                    "page_start": parent.get("page_start"),
                    "page_end": parent.get("page_end"),
                    "content": content,
                }
            )
    return parents


def _reuse_embeddings(
    records: list[dict],
    embedder,
    backend: str,
    source_dir: Path,
) -> tuple[np.ndarray, int, int]:
    """复用旧索引中 chunkId + content 都未变化的向量。

    返回 `(vectors, reused_count, embedded_count)`。旧索引模型/维度不一致、
    或读取失败时抛出异常，由调用方回退到全量 embedding。
    """

    old_manifest, old_embeddings, old_records = load_existing_index(source_dir)
    if old_manifest.get("backend") != backend:
        raise ValueError(
            f"旧索引 backend={old_manifest.get('backend')} 与当前 {backend} 不一致"
        )
    if int(old_manifest.get("dim") or -1) != int(embedder.dim):
        raise ValueError(
            f"旧索引 dim={old_manifest.get('dim')} 与当前 {embedder.dim} 不一致"
        )

    old_by_id = {
        str(record.get("chunkId")): (record, old_embeddings[index])
        for index, record in enumerate(old_records)
    }
    vectors = np.zeros((len(records), int(embedder.dim)), dtype=np.float32)
    pending: list[int] = []
    reused = 0
    for index, record in enumerate(records):
        old = old_by_id.get(str(record.get("chunkId")))
        if old is not None and old[0].get("content") == record.get("content"):
            vectors[index] = old[1]
            reused += 1
        else:
            pending.append(index)

    if pending:
        encoded = embedder.encode_documents([records[index]["content"] for index in pending])
        for offset, index in enumerate(pending):
            vectors[index] = encoded[offset]
    return vectors, reused, len(pending)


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
    parser.add_argument(
        "--exclude-types",
        default=",".join(DEFAULT_EXCLUDED_TYPES),
        help="逗号分隔的 chunk_type，默认排除 front_matter,back_matter,image；传空字符串表示不过滤",
    )
    parser.add_argument(
        "--reuse-embeddings-from",
        default="",
        help="复用该索引目录中 chunkId/content 未变化的 embeddings（例如旧 data/index）",
    )
    args = parser.parse_args(argv)

    cache_dir = Path(args.cache_dir).expanduser().resolve()
    if not cache_dir.is_dir():
        print(f"paper_cache 不存在：{cache_dir}", file=sys.stderr)
        return 2

    excluded_types = _parse_types(args.exclude_types)
    print(f"读取 {cache_dir} …", flush=True)
    records, paper_count, versions, stats = load_records(cache_dir, excluded_types)
    if not records:
        print("没有可索引的 chunk", file=sys.stderr)
        return 2
    parents = load_parents(cache_dir)

    excluded_total = sum(stats["excluded_counts"].values())
    print(
        f"共 {paper_count} 篇，{len(records)} 个 chunk（源 {stats['source_chunk_count']}，"
        f"排除 {excluded_total}），父块 {len(parents)}，chunker_version={versions}",
        flush=True,
    )
    if excluded_types:
        print(f"  排除类型：{sorted(excluded_types)} -> {stats['excluded_counts']}", flush=True)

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

    reused_count = 0
    embedded_count = len(records)
    vectors: np.ndarray | None = None
    if args.reuse_embeddings_from:
        try:
            vectors, reused_count, embedded_count = _reuse_embeddings(
                records,
                embedder,
                args.backend,
                Path(args.reuse_embeddings_from).expanduser().resolve(),
            )
            print(
                f"复用 embeddings {reused_count} 个，重新编码 {embedded_count} 个",
                flush=True,
            )
        except Exception as exc:  # noqa: BLE001
            print(f"复用旧索引失败，改为全量 embedding：{type(exc).__name__}: {exc}", file=sys.stderr)
            vectors = None

    if vectors is None:
        vectors = embedder.encode_documents([record["content"] for record in records])
        reused_count = 0
        embedded_count = len(records)

    if vectors.shape != (len(records), embedder.dim):
        print(f"embedding 形状异常：{vectors.shape}", file=sys.stderr)
        return 2

    output_dir = Path(args.output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    embeddings_path = output_dir / "embeddings.npy"
    chunks_path = output_dir / "chunks.jsonl"
    parents_path = output_dir / "parents.jsonl"
    manifest_path = output_dir / "manifest.json"

    np.save(embeddings_path, vectors.astype(np.float32))
    with chunks_path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    with parents_path.open("w", encoding="utf-8") as handle:
        for parent in parents:
            handle.write(json.dumps(parent, ensure_ascii=False) + "\n")

    chunk_type_counts: dict[str, int] = {}
    for record in records:
        chunk_type = str(record.get("chunk_type") or "untagged")
        chunk_type_counts[chunk_type] = chunk_type_counts.get(chunk_type, 0) + 1

    manifest = {
        "index_version": 6,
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
        "parent_count": len(parents),
        "source_chunk_count": stats["source_chunk_count"],
        "paper_count": paper_count,
        "chunker_versions": versions,
        "chunk_type_counts": dict(sorted(chunk_type_counts.items())),
        "source_chunk_type_counts": stats["source_chunk_type_counts"],
        "excluded_types": sorted(excluded_types),
        "excluded_counts": stats["excluded_counts"],
        "reused_embeddings_count": reused_count,
        "embedded_count": embedded_count,
        "source_dir": str(cache_dir),
        "embeddings_file": embeddings_path.name,
        "chunks_file": chunks_path.name,
        "parents_file": parents_path.name,
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    size_mb = (
        embeddings_path.stat().st_size
        + chunks_path.stat().st_size
        + parents_path.stat().st_size
    ) / 1024 / 1024
    print(
        f"索引已写入 {output_dir}（{len(records)} chunks，{len(parents)} parents，"
        f"dim={vectors.shape[1]}，约 {size_mb:.1f} MB）",
        flush=True,
    )
    print(
        f"  {embeddings_path.name}\n  {chunks_path.name}\n  {parents_path.name}\n  {manifest_path.name}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
