"""索引文件读取：manifest.json + chunks.jsonl + parents.jsonl (+ embeddings.npy)。

`Retriever`、`rag/query.py` 和评测代码共用这一份加载逻辑，避免每个入口各写
一套 `manifest/chunks/parents/embeddings` 解析与一致性检查。
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np


def load_manifest(index_dir: str | Path) -> dict:
    """读取 manifest.json；索引不存在时给出可操作的提示。"""

    path = Path(index_dir) / "manifest.json"
    if not path.is_file():
        raise FileNotFoundError(f"找不到 {path}，请先运行 python -m rag.build_index")
    return json.loads(path.read_text(encoding="utf-8"))


def load_records(
    index_dir: str | Path,
    manifest: dict | None = None,
) -> tuple[dict, list[dict]]:
    """读取 manifest 与 chunks.jsonl，不加载向量矩阵。

    评测/校验只需要 chunk 元数据时用这个，避免无谓地读 embeddings.npy。
    """

    directory = Path(index_dir)
    manifest = manifest if manifest is not None else load_manifest(directory)
    chunks_path = directory / manifest.get("chunks_file", "chunks.jsonl")
    if not chunks_path.is_file():
        raise FileNotFoundError(f"找不到 {chunks_path}，请先运行 python -m rag.build_index")
    records = [
        json.loads(line)
        for line in chunks_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    return manifest, records


def load_parents(index_dir: str | Path, manifest: dict | None = None) -> list[dict]:
    """读取父块文件；旧索引没有 parents.jsonl 时返回空列表。"""

    directory = Path(index_dir)
    manifest = manifest if manifest is not None else load_manifest(directory)
    path = directory / manifest.get("parents_file", "parents.jsonl")
    if not path.is_file():
        return []
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def load_index(index_dir: str | Path) -> tuple[dict, np.ndarray, list[dict]]:
    """读取完整索引，并校验 chunks 与 embeddings 的行数一致。"""

    directory = Path(index_dir)
    manifest, records = load_records(directory)
    embeddings_path = directory / manifest.get("embeddings_file", "embeddings.npy")
    if not embeddings_path.is_file():
        raise FileNotFoundError(f"找不到 {embeddings_path}，请先运行 python -m rag.build_index")
    embeddings = np.load(embeddings_path, allow_pickle=False)
    if len(records) != embeddings.shape[0]:
        raise ValueError(f"索引不一致：chunks={len(records)} embeddings={embeddings.shape}")
    return manifest, embeddings, records
