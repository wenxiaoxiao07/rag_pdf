"""BM25 / RRF 检索单测（不加载 embedding/LLM）。

运行：
    python eval/test_retrieval.py
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

from rag.bm25 import BM25Index, tokenize  # noqa: E402
from rag.retriever import Retriever, rrf_fuse  # noqa: E402


class TokenizeTest(unittest.TestCase):
    def test_chinese_bigrams(self) -> None:
        tokens = tokenize("多智能体系统")
        self.assertIn("多智", tokens)
        self.assertIn("智能", tokens)
        self.assertIn("系统", tokens)

    def test_mixed_latin_and_chinese(self) -> None:
        tokens = tokenize("LLM 自动化 渗透测试")
        self.assertIn("llm", tokens)
        self.assertIn("自动", tokens)
        self.assertIn("渗透", tokens)
        self.assertIn("测试", tokens)

    def test_single_cjk_character(self) -> None:
        self.assertEqual(tokenize("图"), ["图"])


class BM25Test(unittest.TestCase):
    def test_query_hits_matching_document(self) -> None:
        index = BM25Index.from_records(
            [
                {"content": "大语言模型用于渗透测试", "keywords": []},
                {"content": "网络协议与加密认证", "keywords": []},
                {"content": "多智能体系统安全防护", "keywords": []},
            ]
        )
        ranked = index.search("渗透测试", top_k=3)
        self.assertEqual(ranked[0][0], 0)
        self.assertGreater(ranked[0][1], ranked[1][1])

    def test_keywords_are_indexed(self) -> None:
        index = BM25Index.from_records(
            [
                {"content": "正文没有出现目标词", "keywords": ["恶意域名检测"]},
                {"content": "完全无关的正文", "keywords": []},
            ]
        )
        ranked = index.search("恶意域名检测", top_k=2)
        self.assertEqual(ranked[0][0], 0)
        self.assertGreater(ranked[0][1], 0.0)


class RRFFuseTest(unittest.TestCase):
    def test_rrf_prefers_documents_in_both_lists(self) -> None:
        fused = rrf_fuse([[1, 2, 3], [2, 1, 4]], k=60)
        self.assertEqual([index for index, _ in fused[:2]], [1, 2])
        self.assertEqual(fused[0][1], fused[1][1])
        self.assertGreater(fused[0][1], fused[2][1])

    def test_rrf_is_deterministic_on_ties(self) -> None:
        self.assertEqual(
            rrf_fuse([[1, 2], [2, 1]], k=60),
            rrf_fuse([[1, 2], [2, 1]], k=60),
        )

    def test_rrf_weights_bm25_source(self) -> None:
        fused = rrf_fuse([[1], [2]], k=60, weights=[1.0, 0.0])
        self.assertEqual(fused[0][0], 1)


class _FakeReranker:
    def score(self, query: str, passages: list[str]) -> list[float]:
        # 故意让第二个候选得分最高，验证 _finalize 会重排。
        return [float(index) for index, _ in enumerate(passages)]


class RerankFinalizeTest(unittest.TestCase):
    def test_rerank_reorders_and_keeps_retrieval_score(self) -> None:
        retriever = Retriever.__new__(Retriever)
        retriever.rerank = True
        retriever.rerank_top_n = 3
        retriever._reranker = _FakeReranker()
        results = [
            {"chunkId": "a", "content": "a", "score": 0.9},
            {"chunkId": "b", "content": "b", "score": 0.8},
            {"chunkId": "c", "content": "c", "score": 0.7},
        ]
        final = retriever._finalize("q", results, 2)
        self.assertEqual([item["chunkId"] for item in final], ["c", "b"])
        self.assertEqual(final[0]["retrieval_score"], 0.7)
        self.assertEqual(final[0]["rerank_score"], 2.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
