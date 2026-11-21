"""RAG 评测核心的单元测试（不加载 embedding/LLM）。

运行：
    python eval/test_rag_eval.py
    python -m unittest discover -s eval -p 'test_rag_eval.py' -v
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

from rag.evaluation import (  # noqa: E402
    abstention_flags,
    generation_metrics,
    load_aliases,
    load_index,
    load_queries,
    map_gold_sets,
    reference_overlap,
    retrieval_metrics,
    section_keys,
    normalize_section,
    validate_eval_set,
)


QUERIES = ROOT / "rag" / "eval_queries.jsonl"
ALIASES = ROOT / "rag" / "eval_aliases.json"
INDEX = ROOT / "data" / "index"


def _load_run_rag_eval():
    """直接加载 CLI 模块，避免要求 eval/ 变成 Python 包。"""

    path = ROOT / "eval" / "run_rag_eval.py"
    spec = importlib.util.spec_from_file_location("run_rag_eval", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TopKParseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.module = _load_run_rag_eval()

    def test_comma_separated(self) -> None:
        self.assertEqual(self.module._parse_ks("5,10"), [5, 10])

    def test_space_separated_list(self) -> None:
        self.assertEqual(self.module._parse_ks(["5 10"]), [5, 10])

    def test_deduplicates_and_sorts(self) -> None:
        self.assertEqual(self.module._parse_ks(["10 5 5"]), [5, 10])

    def test_rejects_non_positive(self) -> None:
        with self.assertRaises(argparse.ArgumentTypeError):
            self.module._parse_ks("0")


class NormalizationTest(unittest.TestCase):
    def test_section_dash_and_space(self) -> None:
        self.assertEqual(
            normalize_section("3.1 攻击—防御—漏洞三元结构"),
            normalize_section("3.1 攻击-防御-漏洞三元结构"),
        )
        self.assertEqual(
            normalize_section("5.5 Parsing Module"),
            normalize_section("5.5 ParsingModule"),
        )

    def test_section_fullwidth(self) -> None:
        self.assertEqual(normalize_section("２．１ 异构信息网络"), normalize_section("2.1 异构信息网络"))

    def test_section_leaf_only(self) -> None:
        keys = section_keys(
            {"section": "2.1 Child", "section_path": "2 Parent > 2.1 Child"}
        )
        self.assertIn(normalize_section("2.1 Child"), keys)
        self.assertNotIn(normalize_section("2 Parent"), keys)


class RetrievalMetricTest(unittest.TestCase):
    def _record(self, chunk_id: str, paper: str = "p", section: str = "1 body", content: str = "正文内容"):
        return {
            "chunkId": chunk_id,
            "paperId": paper,
            "section": section,
            "title": "paper title",
            "section_path": section,
            "page_start": 1,
            "page_end": 1,
            "content": content,
        }

    def test_hit_recall_mrr(self) -> None:
        ranked = [
            {**self._record("p:p0001"), "score": 0.9},
            {**self._record("p:p0002"), "score": 0.8},
            {**self._record("p:p0003"), "score": 0.7},
        ]
        query = {"expected_paper_id": "p"}
        metrics = retrieval_metrics(query, ranked, ["p:p0002"], [1, 3])
        self.assertTrue(metrics["paper_hit@1"])
        self.assertFalse(metrics["section_hit@1"])
        self.assertTrue(metrics["section_hit@3"])
        self.assertEqual(metrics["chunk_recall@3"], 1.0)
        self.assertEqual(metrics["mrr@10"], 0.5)

    def test_any_of_vs_full_section(self) -> None:
        ranked = [{**self._record("p:p0001"), "score": 0.9}]
        metrics = retrieval_metrics({"expected_paper_id": "p"}, ranked, ["p:p0001", "p:p0002"], [1])
        self.assertTrue(metrics["section_hit@1"])
        self.assertEqual(metrics["chunk_recall@1"], 0.5)
        self.assertFalse(metrics["full_section_recall@1"])


class AnswerMetricTest(unittest.TestCase):
    def test_abstention(self) -> None:
        self.assertTrue(abstention_flags("根据当前检索内容无法回答。")["exact"])
        self.assertTrue(abstention_flags("这些文献未涉及 Kubernetes。")["soft"])
        self.assertTrue(abstention_flags("没有直接提到具体耗时数据。")["soft"])
        self.assertTrue(abstention_flags("因此无法提供该信息。")["soft"])
        self.assertFalse(abstention_flags("加密与认证是主要措施。")["soft"])

    def test_reference_overlap(self) -> None:
        self.assertEqual(reference_overlap("加密与认证", "加密与认证")["ref_char_f1"], 1.0)
        self.assertEqual(reference_overlap("完全无关", "加密与认证")["ref_char_f1"], 0.0)

    def test_citation_metrics(self) -> None:
        result = SimpleNamespace(
            answer="加密与认证 [p:p0001] [not-a-chunk]",
            citations=["p:p0001", "not-a-chunk"],
            invalid_citations=[],
            retrieved=2,
            context_chars=100,
        )
        metrics = generation_metrics(
            {"expected_paper_id": "p"},
            result,
            ["p:p0001"],
            {"p:p0001": {"chunkId": "p:p0001", "paperId": "p"}},
        )
        self.assertEqual(metrics["citation_precision_gold"], 1.0)
        self.assertEqual(metrics["citation_recall_gold"], 1.0)
        self.assertTrue(metrics["citation_hit_gold"])
        self.assertEqual(metrics["citation_precision_paper"], 1.0)


class RealFileTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not (INDEX / "chunks.jsonl").is_file():
            raise unittest.SkipTest(f"缺少 {INDEX}/chunks.jsonl，先运行 python -m rag.build_index")
        cls.queries = load_queries(QUERIES)
        cls.aliases = load_aliases(ALIASES)
        cls.manifest, cls.records = load_index(INDEX)
        cls.gold = map_gold_sets(cls.queries, cls.records, cls.aliases)
        cls.validation = validate_eval_set(
            cls.queries,
            cls.records,
            cls.manifest,
            cls.aliases,
            cls.gold,
            eval_path=QUERIES,
        )

    def test_eval_shape(self) -> None:
        self.assertEqual(len(self.queries), 60)
        self.assertEqual(sum(1 for q in self.queries if q["answerable"]), 52)
        self.assertEqual(sum(1 for q in self.queries if not q["answerable"]), 8)

    def test_validation_ok(self) -> None:
        self.assertTrue(self.validation["ok"], self.validation["errors"])
        stats = self.validation["stats"]
        self.assertEqual(stats["paper_mapped"], 55)
        self.assertEqual(stats["real_paper_total"], 55)
        self.assertEqual(stats["sections"]["mapped"], 52)
        self.assertEqual(stats["sections"]["unresolved"], 0)
        self.assertEqual(stats["sections"]["exact"], 38)
        self.assertEqual(stats["sections"]["normalized"], 9)
        self.assertEqual(stats["sections"]["alias"], 5)
        self.assertEqual(stats["page_mismatches"], ["q006", "q013", "q034"])
        self.assertEqual(stats["negatives"], 8)
        self.assertEqual(stats["negative_sentinels"], {"N/A": 5, "N/A（该文未涉及）": 3})

    def test_gold_sizes(self) -> None:
        self.assertEqual(
            self.validation["stats"]["gold_histogram"],
            {1: 32, 2: 11, 3: 6, 4: 2, 5: 1},
        )
        self.assertEqual(self.validation["stats"]["multi_chunk"], 20)
        self.assertEqual(self.validation["stats"]["max_gold_size"], 5)

    def test_aliases(self) -> None:
        expected = {
            "q002": ["大语言模型驱动的网络渗透测试智能体综述:p0004:s0002"],
            "q014": ["基于AI的智能化渗透测试技术研究:p0002"],
            "q026": ["融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0007:s0002"],
            "q047": [
                "基于本体的网络安全知识图谱构建方法:p0009:s0001",
                "基于本体的网络安全知识图谱构建方法:p0010:s0003",
                "基于本体的网络安全知识图谱构建方法:p0010:s0004",
            ],
        }
        for query_id, chunk_ids in expected.items():
            self.assertEqual(self.gold[query_id]["match_mode"], "alias")
            self.assertEqual(self.gold[query_id]["gold_chunk_ids"], chunk_ids)
        self.assertIn("大语言模型驱动的网络渗透测试智能体综述:p0013:s0002", self.gold["q006"]["gold_chunk_ids"])

    def test_negatives_have_no_gold(self) -> None:
        for query in self.queries:
            if not query["answerable"]:
                self.assertEqual(self.gold[query["id"]]["gold_chunk_ids"], [])

    def test_index_manifest(self) -> None:
        self.assertEqual(self.manifest["chunk_count"], 418)
        self.assertEqual(self.manifest["source_chunk_count"], 427)
        self.assertEqual(self.manifest["paper_count"], 10)
        self.assertEqual(self.manifest["dim"], 1024)
        self.assertEqual(self.manifest["chunker_versions"], [11])
        self.assertEqual(self.manifest["index_version"], 6)
        self.assertEqual(self.manifest["parent_count"], 84)
        self.assertTrue((INDEX / "parents.jsonl").is_file())
        self.assertEqual(self.manifest["excluded_types"], ["back_matter", "front_matter", "image"])
        self.assertEqual(
            self.manifest["excluded_counts"],
            {"back_matter": 1, "front_matter": 7, "image": 1},
        )
        self.assertEqual(len({r["chunkId"] for r in self.records}), 418)


if __name__ == "__main__":
    unittest.main(verbosity=2)
