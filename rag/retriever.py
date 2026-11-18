"""加载索引并做 top-k 检索；供 query.py / answer.py 共用。"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from .config import BATCH_SIZE, DEVICE, INDEX_DIR, MAX_LENGTH
from .embedder import build_embedder
from .index_store import load_index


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
        self.manifest, self.embeddings, self.records = load_index(self.index_dir)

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

    def _candidate_mask(
        self,
        *,
        paper_id: str = "",
        year: int = 0,
        section: str = "",
    ) -> np.ndarray:
        """按 paper/year/section 生成候选掩码；检索和候选计数共用。"""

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
        return mask

    def candidate_count(
        self,
        *,
        paper_id: str = "",
        year: int = 0,
        section: str = "",
    ) -> int:
        """返回符合过滤条件的 chunk 数，供 CLI 展示。"""

        return int(np.count_nonzero(self._candidate_mask(paper_id=paper_id, year=year, section=section)))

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
        candidate_indices = np.where(
            self._candidate_mask(paper_id=paper_id, year=year, section=section)
        )[0]
        if candidate_indices.size == 0:
            return []
        scores = self.embeddings[candidate_indices] @ query_vector
        ranked = sorted(
            zip(candidate_indices.tolist(), scores.tolist()),
            key=lambda pair: pair[1],
            reverse=True,
        )[: max(0, top_k)]
        return [{"score": float(score), **self.records[index]} for index, score in ranked]
