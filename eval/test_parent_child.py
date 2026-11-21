"""父子分块与关键词元数据的单测（不加载 PDF/模型）。

运行：
    python eval/test_parent_child.py
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

from rag.answer_service import (  # noqa: E402
    _format_context,
    _normalise_citation,
    answer_question,
)
from utils.read_utils.chunkers import (  # noqa: E402
    TextChunk,
    _build_parents,
    _paper_summary,
)
from utils.read_utils.metadata import _find_keywords, _split_keywords  # noqa: E402
from utils.read_utils.models import PaperDocument  # noqa: E402


def _chunk(
    chunk_id: str,
    content: str,
    *,
    section: str = "1 方法",
    section_path: str = "1 方法 > 1.1 加密",
    chunk_type: str = "body",
    page: int = 1,
) -> TextChunk:
    return TextChunk(
        chunk_id=chunk_id,
        paperId="p",
        chunk_index=0,
        content=content,
        page_start=page,
        page_end=page,
        section=section,
        metadata={
            "chunk_type": chunk_type,
            "section_path": section_path,
            "section_level": 2,
        },
    )


class ParentChunkTest(unittest.TestCase):
    def test_same_section_becomes_one_parent(self) -> None:
        chunks = [
            _chunk("p:p0001", "第一段正文。"),
            _chunk("p:p0002", "第二段正文。"),
            _chunk("p:p0003", "第三段正文。"),
        ]
        parents = _build_parents(chunks, "p")
        self.assertEqual(len(parents), 1)
        parent = parents[0]
        self.assertEqual(parent.child_ids, ["p:p0001", "p:p0002", "p:p0003"])
        self.assertIn("第一段正文。", parent.content)
        self.assertIn("第三段正文。", parent.content)
        self.assertEqual({chunk.parent_chunk_id for chunk in chunks}, {parent.parent_id})

    def test_single_child_has_no_parent(self) -> None:
        chunks = [_chunk("p:p0001", "只有一个子块。")]
        parents = _build_parents(chunks, "p")
        self.assertEqual(parents, [])
        self.assertIsNone(chunks[0].parent_chunk_id)

    def test_different_sections_are_not_merged(self) -> None:
        chunks = [
            _chunk("p:p0001", "第一节 A。", section="1 方法", section_path="1 方法"),
            _chunk("p:p0002", "第一节 B。", section="1 方法", section_path="1 方法"),
            _chunk("p:p0003", "第二节 A。", section="2 实验", section_path="2 实验"),
            _chunk("p:p0004", "第二节 B。", section="2 实验", section_path="2 实验"),
        ]
        parents = _build_parents(chunks, "p")
        self.assertEqual(len(parents), 2)
        self.assertEqual(parents[0].child_ids, ["p:p0001", "p:p0002"])
        self.assertEqual(parents[1].child_ids, ["p:p0003", "p:p0004"])

    def test_front_matter_breaks_parent_group(self) -> None:
        chunks = [
            _chunk("p:p0001", "正文 A。"),
            _chunk("p:p0002", "收稿日期：2026-01-01", chunk_type="front_matter"),
            _chunk("p:p0003", "正文 B。"),
        ]
        parents = _build_parents(chunks, "p")
        self.assertEqual(parents, [])
        self.assertTrue(all(chunk.parent_chunk_id is None for chunk in chunks))

    def test_max_characters_splits_parent(self) -> None:
        chunks = [
            _chunk("p:p0001", "A" * 60),
            _chunk("p:p0002", "B" * 60),
            _chunk("p:p0003", "C" * 60),
        ]
        parents = _build_parents(chunks, "p", max_characters=130)
        self.assertEqual(len(parents), 1)
        self.assertEqual(parents[0].child_ids, ["p:p0001", "p:p0002"])
        self.assertEqual(chunks[0].parent_chunk_id, parents[0].parent_id)
        self.assertEqual(chunks[1].parent_chunk_id, parents[0].parent_id)
        self.assertIsNone(chunks[2].parent_chunk_id)


class KeywordMetadataTest(unittest.TestCase):
    def test_chinese_and_english_keywords_merged(self) -> None:
        keywords = _find_keywords(
            [
                "Keywords: large language model; penetration testing",
                "关键词：大语言模型；渗透测试",
            ]
        )
        self.assertIn("large language model", keywords)
        self.assertIn("大语言模型", keywords)
        self.assertEqual(len(keywords), len(set(item.casefold() for item in keywords)))

    def test_keyword_separator_variants(self) -> None:
        self.assertEqual(_split_keywords("LLM · Autonomous security-testing"), ["LLM", "Autonomous security-testing"])
        self.assertEqual(_split_keywords("渗透测试 多智能体 安全防护"), ["渗透测试", "多智能体", "安全防护"])

    def test_paper_summary_keeps_keywords(self) -> None:
        paper = PaperDocument(
            id="p",
            paperId="p",
            title="标题",
            authors=["作者"],
            keywords=["大语言模型", "渗透测试"],
        )
        summary = _paper_summary(paper)
        self.assertEqual(summary["keywords"], ["大语言模型", "渗透测试"])


class _FakeRetriever:
    def __init__(self) -> None:
        self.child = {
            "chunkId": "p:c1",
            "paperId": "p",
            "title": "论文",
            "section": "1 方法",
            "section_path": "1 方法",
            "page_start": 1,
            "page_end": 1,
            "content": "子块一",
            "score": 0.9,
        }
        self.parent_record = {
            "parentId": "p:par:c1",
            "paperId": "p",
            "title": "论文",
            "section": "1 方法",
            "section_path": "1 方法",
            "page_start": 1,
            "page_end": 2,
            "child_ids": ["p:c1", "p:c2"],
            "content": "父块内容：子块一 + 子块二",
        }

    def search(self, *args, **kwargs):
        return [self.child]

    def parent(self, chunk_id: str):
        return self.parent_record if chunk_id == "p:c1" else None

    def neighbors(self, chunk_id: str, radius: int = 1):
        return []


class _FakeLLM:
    provider = "fake"
    model = "fake"

    def chat(self, messages, **kwargs):
        return "答案 [p:c2]"


class AnswerParentTest(unittest.TestCase):
    def test_parent_context_allows_sibling_citation(self) -> None:
        result = answer_question(_FakeRetriever(), _FakeLLM(), "问题", top_k=1)
        self.assertIn("可引用子块", result.context)
        self.assertIn("p:c2", result.context)
        self.assertEqual(result.invalid_citations, [])
        self.assertEqual(result.citations, ["p:c2"])

    def test_parent_context_marks_parent_as_not_citable(self) -> None:
        context = _format_context(
            [
                {
                    "is_parent": True,
                    "parentId": "p:par:c1",
                    "child_ids": ["p:c1", "p:c2"],
                    "title": "论文",
                    "section": "1 方法",
                    "page_start": 1,
                    "page_end": 2,
                    "content": "父块正文",
                }
            ],
            1000,
        )
        self.assertIn("父块定位（不可引用）", context)
        self.assertNotIn("parentId:", context)
        self.assertIn("可引用子块", context)

    def test_normalise_parent_citation(self) -> None:
        self.assertEqual(
            _normalise_citation("parentId: p:par:c1"),
            "p:par:c1",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
