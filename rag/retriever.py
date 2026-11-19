"""加载索引并做 top-k 检索；供 query.py / answer.py 共用。"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from .config import BATCH_SIZE, DEVICE, INDEX_DIR, MAX_LENGTH
from .embedder import build_embedder
from .index_store import load_index, load_parents


def _keyword_text(record: dict) -> str:
    """把 keywords 统一成可做子串匹配的小写文本。"""

    keywords = record.get("keywords") or []
    if isinstance(keywords, str):
        keywords = [keywords]
    return " ".join(str(item) for item in keywords).casefold()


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

        self.parents = load_parents(self.index_dir, self.manifest)
        self._parent_by_child: dict[str, dict] = {}
        for parent in self.parents:
            for child_id in parent.get("child_ids") or []:
                self._parent_by_child[str(child_id)] = parent

    def get(self, chunk_id: str) -> dict | None:
        return self._by_id.get(chunk_id)

    def parent(self, chunk_id: str) -> dict | None:
        """返回子块所属父块；没有父块时返回 None。"""

        return self._parent_by_child.get(str(chunk_id))

    def neighbors(self, chunk_id: str, radius: int = 1) -> list[dict]:
        """优先返回同一父块内的兄弟块，否则退回索引相邻块。"""

        if radius <= 0:
            return []
        parent = self.parent(chunk_id)
        if parent:
            child_ids = [str(item) for item in parent.get("child_ids") or []]
            try:
                position = child_ids.index(str(chunk_id))
            except ValueError:
                position = -1
            if position >= 0:
                start = max(0, position - radius)
                end = min(len(child_ids), position + radius + 1)
                return [
                    self._by_id[child_id]
                    for child_id in child_ids[start:end]
                    if child_id != chunk_id and child_id in self._by_id
                ]

        position = self._pos.get(chunk_id)
        if position is None:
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
        keyword: str = "",
    ) -> np.ndarray:
        """按 paper/year/section/keyword 生成候选掩码；检索和候选计数共用。"""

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
        if keyword:
            needle = keyword.casefold()
            mask &= np.array([needle in _keyword_text(record) for record in self.records])
        return mask

    def candidate_count(
        self,
        *,
        paper_id: str = "",
        year: int = 0,
        section: str = "",
        keyword: str = "",
    ) -> int:
        """返回符合过滤条件的 chunk 数，供 CLI 展示。"""

        return int(
            np.count_nonzero(
                self._candidate_mask(
                    paper_id=paper_id,
                    year=year,
                    section=section,
                    keyword=keyword,
                )
            )
        )

    def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        paper_id: str = "",
        year: int = 0,
        section: str = "",
        keyword: str = "",
    ) -> list[dict]:
        query_vector = self.embedder.encode_query(query)
        candidate_indices = np.where(
            self._candidate_mask(
                paper_id=paper_id,
                year=year,
                section=section,
                keyword=keyword,
            )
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
