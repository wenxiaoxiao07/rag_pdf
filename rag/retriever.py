"""加载索引并做 top-k 检索；供 query.py / answer.py 共用。"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from .bm25 import BM25Index
from .config import (
    BATCH_SIZE,
    BM25_B,
    BM25_K1,
    BM25_WEIGHT,
    DEVICE,
    INDEX_DIR,
    MAX_LENGTH,
    RERANK,
    RERANK_BATCH_SIZE,
    RERANK_DEVICE,
    RERANK_MAX_LENGTH,
    RERANK_MODEL,
    RERANK_TOP_N,
    RETRIEVAL_CANDIDATE_K,
    RETRIEVAL_MODE,
    RRF_K,
)
from .embedder import build_embedder
from .index_store import load_index, load_parents
from .reranker import CrossEncoderReranker


def _keyword_text(record: dict) -> str:
    """把 keywords 统一成可做子串匹配的小写文本。"""

    keywords = record.get("keywords") or []
    if isinstance(keywords, str):
        keywords = [keywords]
    return " ".join(str(item) for item in keywords).casefold()


def rrf_fuse(
    rankings: list[list[int]],
    *,
    k: int = RRF_K,
    weights: list[float] | None = None,
) -> list[tuple[int, float]]:
    """Reciprocal Rank Fusion：把多路召回的下标列表融合成 `(index, score)`。

    `weights` 用于给不同召回源加权；默认等权。
    """

    if weights is None:
        weights = [1.0] * len(rankings)
    scores: dict[int, float] = {}
    for ranking, weight in zip(rankings, weights):
        for rank, index in enumerate(ranking, start=1):
            scores[index] = scores.get(index, 0.0) + weight / (k + rank)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))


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
        retrieval_mode: str = RETRIEVAL_MODE,
        candidate_k: int = RETRIEVAL_CANDIDATE_K,
        rrf_k: int = RRF_K,
        bm25_weight: float = BM25_WEIGHT,
        bm25_k1: float = BM25_K1,
        bm25_b: float = BM25_B,
        rerank: bool = RERANK,
        rerank_model: str = RERANK_MODEL,
        rerank_top_n: int = RERANK_TOP_N,
        rerank_device: str = RERANK_DEVICE,
        rerank_batch_size: int = RERANK_BATCH_SIZE,
        rerank_max_length: int = RERANK_MAX_LENGTH,
        embedder=None,
    ) -> None:
        if retrieval_mode not in {"vector", "bm25", "hybrid"}:
            raise ValueError(f"未知 retrieval_mode：{retrieval_mode}")
        self.index_dir = Path(index_dir).expanduser().resolve()
        self.manifest, self.embeddings, self.records = load_index(self.index_dir)

        self.retrieval_mode = retrieval_mode
        self.candidate_k = max(1, int(candidate_k))
        self.rrf_k = max(1, int(rrf_k))
        self.bm25_weight = max(0.0, float(bm25_weight))
        self.bm25_k1 = bm25_k1
        self.bm25_b = bm25_b
        self._bm25: BM25Index | None = None
        self.rerank = bool(rerank)
        self.rerank_model = str(rerank_model or "")
        self.rerank_top_n = max(1, int(rerank_top_n))
        self.rerank_device = rerank_device
        self.rerank_batch_size = max(1, int(rerank_batch_size))
        self.rerank_max_length = max(64, int(rerank_max_length))
        self._reranker: CrossEncoderReranker | None = None

        self.backend = backend or self.manifest.get("backend", "qwen3")
        self.model_path = model or self.manifest.get("model_path") or ""
        self.query_instruction = query_instruction or self.manifest.get("query_instruction") or ""
        if embedder is not None:
            self.embedder = embedder
            self.backend = getattr(embedder, "backend", self.backend)
            self.model_path = getattr(embedder, "model_path", self.model_path)
            self.query_instruction = getattr(
                embedder, "query_instruction", self.query_instruction
            )
        else:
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

    def _get_bm25(self) -> BM25Index:
        if self._bm25 is None:
            self._bm25 = BM25Index.from_records(
                self.records,
                k1=self.bm25_k1,
                b=self.bm25_b,
            )
        return self._bm25

    @staticmethod
    def _rank_pairs(
        indices: list[int],
        scores: list[float],
        limit: int,
    ) -> list[tuple[int, float]]:
        pairs = list(zip(indices, scores))
        pairs.sort(key=lambda pair: (-pair[1], pair[0]))
        return pairs[: max(0, limit)]

    def _get_reranker(self) -> CrossEncoderReranker:
        if self._reranker is None:
            if not self.rerank_model:
                raise ValueError("启用了 rerank，但没有配置 rerank_model")
            self._reranker = CrossEncoderReranker(
                self.rerank_model,
                device=self.rerank_device,
                batch_size=self.rerank_batch_size,
                max_length=self.rerank_max_length,
            )
        return self._reranker

    def _finalize(self, query: str, results: list[dict], top_k: int) -> list[dict]:
        """可选 rerank：对已召回的 top-N 结果重排，再截断到 top_k。"""

        if not self.rerank:
            return results[: max(0, top_k)]
        candidate_count = max(self.rerank_top_n, top_k)
        candidates = results[:candidate_count]
        if not candidates:
            return []
        scores = self._get_reranker().score(
            query,
            [str(item.get("content") or "") for item in candidates],
        )
        reranked = []
        for item, score in zip(candidates, scores):
            reranked.append(
                {
                    **item,
                    "retrieval_score": item.get("score"),
                    "score": float(score),
                    "rerank_score": float(score),
                }
            )
        reranked.sort(key=lambda item: (-float(item["score"]), str(item.get("chunkId") or "")))
        return reranked[: max(0, top_k)]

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
        index_list = candidate_indices.tolist()
        fetch_k = max(top_k, self.rerank_top_n) if self.rerank else max(0, top_k)

        if self.retrieval_mode == "vector":
            query_vector = self.embedder.encode_query(query)
            scores = self.embeddings[candidate_indices] @ query_vector
            ranked = sorted(
                zip(index_list, scores.tolist()),
                key=lambda pair: pair[1],
                reverse=True,
            )[:fetch_k]
            results = [
                {"score": float(score), **self.records[index]}
                for index, score in ranked
            ]
            return self._finalize(query, results, top_k)

        if self.retrieval_mode == "bm25":
            scores = self._get_bm25().scores(query)
            ranked = self._rank_pairs(
                index_list,
                [scores[index] for index in index_list],
                fetch_k,
            )
            results = [
                {
                    "score": float(score),
                    "bm25_score": float(score),
                    **self.records[index],
                }
                for index, score in ranked
            ]
            return self._finalize(query, results, top_k)

        # hybrid：两路候选各取 candidate_k，再 RRF 融合。
        query_candidate_k = max(self.candidate_k, fetch_k, top_k)
        query_vector = self.embedder.encode_query(query)
        vector_scores = self.embeddings[candidate_indices] @ query_vector
        vector_scores_by_index = {
            index: float(score)
            for index, score in zip(index_list, vector_scores.tolist())
        }
        vector_ranked = sorted(
            zip(index_list, vector_scores.tolist()),
            key=lambda pair: pair[1],
            reverse=True,
        )[:query_candidate_k]
        vector_indices = [index for index, _ in vector_ranked]

        bm25_scores = self._get_bm25().scores(query)
        bm25_scores_by_index = {index: bm25_scores[index] for index in index_list}
        bm25_ranked = self._rank_pairs(
            index_list,
            [bm25_scores[index] for index in index_list],
            query_candidate_k,
        )
        bm25_indices = [index for index, _ in bm25_ranked]

        fused = rrf_fuse(
            [vector_indices, bm25_indices],
            k=self.rrf_k,
            weights=[1.0, self.bm25_weight],
        )[:fetch_k]
        results = [
            {
                "score": float(score),
                "vector_score": vector_scores_by_index.get(index, 0.0),
                "bm25_score": bm25_scores_by_index.get(index, 0.0),
                **self.records[index],
            }
            for index, score in fused
        ]
        return self._finalize(query, results, top_k)
