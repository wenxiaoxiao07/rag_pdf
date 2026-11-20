"""轻量 BM25：中文 char bigram + 英文/数字 token。

538 个 chunk 规模下不需要额外依赖或独立服务；索引在 Retriever 初始化时
按需构建。keywords 会拼进文档，让论文关键词在稀疏检索里有一份额外权重。
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter


_TOKEN = re.compile(r"[a-z0-9]+(?:[._-][a-z0-9]+)*|[㐀-鿿]+")
_CJK = re.compile(r"[㐀-鿿]")


def tokenize(text: str) -> list[str]:
    """把中英文混合文本切成 BM25 token。

    - 英文/数字保留单词；
    - 中文没有分词依赖，使用 char bigram（单字 run 保留 unigram）；
    - NFKC + casefold，兼容全角字符。
    """

    normalized = unicodedata.normalize("NFKC", str(text or "")).casefold()
    tokens: list[str] = []
    for match in _TOKEN.finditer(normalized):
        piece = match.group(0)
        if _CJK.match(piece):
            if len(piece) == 1:
                tokens.append(piece)
            else:
                tokens.extend(piece[index : index + 2] for index in range(len(piece) - 1))
        else:
            tokens.append(piece)
    return tokens


def _record_text(record: dict, keyword_repeat: int) -> str:
    content = str(record.get("content") or "")
    keywords = record.get("keywords") or []
    if isinstance(keywords, str):
        keywords = [keywords]
    keyword_text = " ".join(str(item) for item in keywords if str(item).strip())
    if not keyword_text:
        return content
    return content + "\n" + "\n".join([keyword_text] * max(0, keyword_repeat))


class BM25Index:
    """内存 BM25Okapi；只依赖标准库。"""

    def __init__(self, documents: list[str], *, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self.documents = [tokenize(document) for document in documents]
        self.doc_lengths = [len(tokens) for tokens in self.documents]
        self.avgdl = (
            sum(self.doc_lengths) / len(self.doc_lengths) if self.doc_lengths else 0.0
        )
        self.term_frequencies = [Counter(tokens) for tokens in self.documents]
        self.document_frequency: Counter[str] = Counter()
        for frequencies in self.term_frequencies:
            self.document_frequency.update(frequencies.keys())
        self.size = len(self.documents)

    @classmethod
    def from_records(
        cls,
        records: list[dict],
        *,
        keyword_repeat: int = 2,
        k1: float = 1.5,
        b: float = 0.75,
    ) -> "BM25Index":
        return cls(
            [_record_text(record, keyword_repeat) for record in records],
            k1=k1,
            b=b,
        )

    def scores(self, query: str) -> list[float]:
        """返回每个文档的 BM25 分数，长度与 documents 一致。"""

        query_tokens = tokenize(query)
        if not query_tokens or not self.documents:
            return [0.0] * self.size
        query_frequencies = Counter(query_tokens)
        scores = [0.0] * self.size
        for token, query_tf in query_frequencies.items():
            df = self.document_frequency.get(token, 0)
            if df == 0:
                continue
            idf = math.log(1.0 + (self.size - df + 0.5) / (df + 0.5))
            for index, frequencies in enumerate(self.term_frequencies):
                tf = frequencies.get(token, 0)
                if not tf:
                    continue
                doc_length = self.doc_lengths[index] or 1
                denominator = tf + self.k1 * (
                    1.0 - self.b + self.b * doc_length / (self.avgdl or 1.0)
                )
                scores[index] += idf * (tf * (self.k1 + 1.0) / denominator) * query_tf
        return scores

    def search(
        self,
        query: str,
        *,
        top_k: int = 10,
        candidate_indices: list[int] | None = None,
    ) -> list[tuple[int, float]]:
        """返回 `(文档下标, 分数)`，按分数降序、下标升序稳定排序。"""

        scores = self.scores(query)
        indices = range(self.size) if candidate_indices is None else candidate_indices
        ranked = sorted(indices, key=lambda index: (-scores[index], index))
        return [(index, scores[index]) for index in ranked[: max(0, top_k)]]
