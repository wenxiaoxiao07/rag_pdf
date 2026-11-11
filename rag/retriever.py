"""加载索引并做 top-k 检索；供 query.py / answer.py 共用。"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .config import BATCH_SIZE, DEVICE, INDEX_DIR, MAX_LENGTH
from .embedder import build_embedder


class Retriever:
    def __init__(
        self,
        index_dir: str | Path = INDEX_DIR,
        *,
        backend: str | None = None,
        model: str | None = None,
        device: str = DEVICE,
        batch_size: int = BATCH_SIZE,
        max_length: int = MAX_LENGTH,
        query_instruction: str | None = None,
    ) -> None:
        self.index_dir = Path(index_dir).expanduser().resolve()
        manifest_path = self.index_dir / "manifest.json"
        if not manifest_path.is_file():
            raise FileNotFoundError(f"找不到 {manifest_path}，请先运行 python -m rag.build_index")

        self.manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        embeddings_path = self.index_dir / self.manifest.get("embeddings_file", "embeddings.npy")
        chunks_path = self.index_dir / self.manifest.get("chunks_file", "chunks.jsonl")
        self.embeddings = np.load(embeddings_path, allow_pickle=False)
        self.records = [
            json.loads(line)
            for line in chunks_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        if len(self.records) != self.embeddings.shape[0]:
            raise ValueError(f"索引不一致：chunks={len(self.records)} embeddings={self.embeddings.shape}")

        self.backend = backend or self.manifest.get("backend", "qwen3")
        self.model_path = model or self.manifest.get("model_path") or ""
        self.query_instruction = query_instruction or self.manifest.get("query_instruction") or ""
        self.embedder = build_embedder(
            self.backend,
            self.model_path,
            device=device,
            max_length=max_length,
            batch_size=batch_size,
            query_instruction=self.query_instruction,
            hash_dim=int(self.embeddings.shape[1]),
        )
        if int(self.embedder.dim) != int(self.embeddings.shape[1]):
            raise ValueError(
                f"维度不一致：索引 dim={self.embeddings.shape[1]}，当前 embedding dim={self.embedder.dim}"
            )

        self._by_id = {record["chunkId"]: record for record in self.records}
        self._pos = {record["chunkId"]: index for index, record in enumerate(self.records)}

    def get(self, chunk_id: str) -> dict | None:
        return self._by_id.get(chunk_id)

    def neighbors(self, chunk_id: str, radius: int = 1) -> list[dict]:
        """按索引顺序取同一篇论文的前后相邻块。"""

        position = self._pos.get(chunk_id)
        if position is None or radius <= 0:
            return []
        paper = self.records[position].get("paperId")
        start = max(0, position - radius)
        end = min(len(self.records), position + radius + 1)
        return [
            self.records[index]
            for index in range(start, end)
            if index != position and self.records[index].get("paperId") == paper
        ]

    def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        paper_id: str = "",
        year: int = 0,
        section: str = "",
    ) -> list[dict]:
        query_vector = self.embedder.encode_query(query)
        mask = np.ones(len(self.records), dtype=bool)
        if paper_id:
            mask &= np.array([record.get("paperId") == paper_id for record in self.records])
        if year:
            mask &= np.array([record.get("year") == year for record in self.records])
        if section:
            needle = section.lower()
            mask &= np.array(
                [
                    needle
                    in (
                        str(record.get("section") or "")
                        + " "
                        + str(record.get("section_path") or "")
                    ).lower()
                    for record in self.records
                ]
            )

        candidate_indices = np.where(mask)[0]
        if candidate_indices.size == 0:
            return []
        scores = self.embeddings[candidate_indices] @ query_vector
        ranked = sorted(
            zip(candidate_indices.tolist(), scores.tolist()),
            key=lambda pair: pair[1],
            reverse=True,
        )[: max(0, top_k)]
        return [{"score": float(score), **self.records[index]} for index, score in ranked]
