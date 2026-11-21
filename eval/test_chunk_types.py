"""chunk 类型标注的单测（不加载 PDF/模型）。

运行：
    python eval/test_chunk_types.py
    python -m unittest discover -s eval -p 'test_chunk_types.py' -v
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

from utils.read_utils.chunkers import (  # noqa: E402
    TextChunk,
    _clean_chunk_content,
    _dedupe_leading_headings,
    _find_table_region,
    _merge_small_chunks,
    _split_content_by_tokens,
    _split_table_text,
    _strip_front_matter_lines,
    classify_chunk,
)


def classify(content: str, *, page: int | None = 1, section: str = "", title: str = ""):
    return classify_chunk(
        content=content,
        page_start=page,
        section=section,
        paper_title=title,
    )


class ChunkTypeTest(unittest.TestCase):
    def test_pure_image(self) -> None:
        chunk_type, is_front, flags = classify("<!-- image -->")
        self.assertEqual(chunk_type, "image")
        self.assertFalse(is_front)
        self.assertEqual(flags, ["image"])

    def test_front_matter_citation_block(self) -> None:
        content = (
            "## 中图分类号：TP309 文献标志码：A 文章编号：1671-1122（2026）04-0654-11\n\n"
            "中文引用格式：董英娟，吕萍，刘兵.一种基于多智能体架构的自动化渗透测试系统[J]."
        )
        chunk_type, is_front, flags = classify(content)
        self.assertEqual(chunk_type, "front_matter")
        self.assertTrue(is_front)
        self.assertIn("front_matter", flags)

    def test_front_matter_journal_header(self) -> None:
        content = "## 西 安 邮 电 大 学 学 报\n\nＪＯＵＲＮＡＬ ＯＦ ..."
        chunk_type, is_front, _ = classify(content)
        self.assertEqual(chunk_type, "front_matter")
        self.assertTrue(is_front)

    def test_title_by_paper_title(self) -> None:
        title = "LLMs as Hackers: Autonomous Linux Privilege Escalation Attacks"
        content = f"## {title}\n\nAndreas Happe 1 · Aaron Kaplan 2"
        chunk_type, is_front, flags = classify(content, title=title)
        self.assertEqual(chunk_type, "title")
        self.assertFalse(is_front)
        self.assertIn("title", flags)

    def test_title_by_affiliation_fallback(self) -> None:
        # 中文标题缺字时，无法与 metadata.title 精确匹配；用“未编号标题 + 单位”兜底。
        content = (
            "## 智能体系统安全防护技术研究综述\n\n"
            "汪正阳1，刘晓露1，沈卓炜2，韦梦立1 (1. 东南大学数学学院，南京211189)"
        )
        chunk_type, _, _ = classify(content, title="多智能体系统安全防护技术研究综述")
        self.assertEqual(chunk_type, "title")

    def test_abstract(self) -> None:
        content = "## 摘 要：\n\n传统的渗透测试方式依赖测试人员的经验……"
        chunk_type, _, flags = classify(content, section="摘 要：")
        self.assertEqual(chunk_type, "abstract")
        self.assertIn("abstract", flags)

    def test_table(self) -> None:
        content = "Table 1 Results\n\n| a | b |\n|---|---|\n| 1 | 2 |\n| 3 | 4 |"
        chunk_type, _, flags = classify(content, section="3 Experiments", page=5)
        self.assertEqual(chunk_type, "table")
        self.assertIn("table", flags)

    def test_back_matter(self) -> None:
        content = "## 9 Acknowledgement\n\nThis research is supported by ..."
        chunk_type, _, flags = classify(content, section="9 Acknowledgement", page=15)
        self.assertEqual(chunk_type, "back_matter")
        self.assertIn("back_matter", flags)

    def test_body(self) -> None:
        content = "## 1 Introduction\n\nPenetration testing plays a key role ..."
        chunk_type, _, _ = classify(content, section="1 Introduction")
        self.assertEqual(chunk_type, "body")

    def test_front_matter_tail_does_not_drop_mixed_block(self) -> None:
        # 摘要正文后才出现收稿日期/基金：整块主类型不应变成 front_matter。
        content = "## 3.3 Experiments\n\n" + ("实验内容。" * 80) + "\n\n收稿日期：２０２６è０１è１４"
        chunk_type, is_front, flags = classify(content, section="3.3 Experiments")
        self.assertNotEqual(chunk_type, "front_matter")
        self.assertFalse(is_front)
        self.assertIn("front_matter", flags)


class CleanupTest(unittest.TestCase):
    def test_dedupe_leading_headings(self) -> None:
        text = "## 2.1 技术层面的防御措施\n\n## 2.1.1 加密和认证\n\n正文内容"
        self.assertEqual(
            _dedupe_leading_headings(text),
            "## 2.1.1 加密和认证\n\n正文内容",
        )

    def test_strip_front_matter_lines(self) -> None:
        text = "正文第一行\n\n收稿日期：2024-07-12\n\n正文第二行"
        self.assertEqual(_strip_front_matter_lines(text), "正文第一行\n\n正文第二行")

    def test_clean_body_removes_image_token(self) -> None:
        chunk = TextChunk(
            chunk_id="p:p1",
            paperId="p",
            chunk_index=0,
            content="## 1 方法\n\n<!-- image -->\n\n正文内容",
            page_start=1,
            section="1 方法",
            metadata={"chunk_type": "body"},
        )
        _clean_chunk_content([chunk])
        self.assertNotIn("<!-- image -->", chunk.content)
        self.assertIn("正文内容", chunk.content)

    def test_clean_image_becomes_empty(self) -> None:
        chunk = TextChunk(
            chunk_id="p:p1",
            paperId="p",
            chunk_index=0,
            content="<!-- image -->",
            page_start=1,
            section="page_1",
            metadata={"chunk_type": "image"},
        )
        _clean_chunk_content([chunk])
        self.assertEqual(chunk.content, "")


class V10ChunkingTest(unittest.TestCase):
    def _table(self) -> str:
        rows = "\n".join(f"| r{i} | value-{i} |" for i in range(12))
        return "| name | value |\n|---|---|\n" + rows

    def test_table_region(self) -> None:
        text = "表 1 示例\n\n" + self._table() + "\n\n表后说明"
        region = _find_table_region(text)
        self.assertIsNotNone(region)
        start, end = region
        self.assertGreaterEqual(end - start, 3)

    def test_table_split_repeats_header(self) -> None:
        chunks = _split_table_text(self._table(), max_tokens=45, token_counter=len)
        self.assertGreater(len(chunks), 1)
        for chunk in chunks:
            self.assertTrue(chunk.startswith("| name | value |\n|---|---|"))

    def test_table_prefix_is_not_repeated(self) -> None:
        text = "前缀说明\n\n" + self._table() + "\n\n后缀说明"
        chunks = _split_content_by_tokens(text, max_tokens=45, token_counter=len)
        self.assertEqual(sum("前缀说明" in chunk for chunk in chunks), 1)
        self.assertEqual(sum("后缀说明" in chunk for chunk in chunks), 1)

    def test_merge_small_chunks_uses_tokens(self) -> None:
        chunks = [
            TextChunk("p:p1", "p", 0, "a" * 100, section="1", metadata={"section_path": "1"}),
            TextChunk("p:p2", "p", 1, "b" * 100, section="1", metadata={"section_path": "1"}),
        ]
        merged = _merge_small_chunks(
            chunks,
            min_characters=200,
            max_characters=1200,
            min_tokens=150,
            max_tokens=300,
            token_counter=len,
        )
        self.assertEqual(len(merged), 1)

    def test_merge_fragment_with_false_heading(self) -> None:
        chunks = [
            TextChunk(
                "p:p1",
                "p",
                0,
                "## 2）PentestAgent 框架\n\n另一个典型代表是 PentestAgent [15] 框架，其",
                page_start=4,
                page_end=4,
                section="2）PentestAgent 框架",
                metadata={"section_path": "2）PentestAgent 框架"},
            ),
            TextChunk(
                "p:p2",
                "p",
                1,
                "## 采用多轮反馈式方法应对 LLMs 的动态拦截。\n\n首先，在初始角色引导阶段。",
                page_start=4,
                page_end=4,
                section="采用多轮反馈式方法应对 LLMs 的动态拦截。",
                metadata={"section_path": "采用多轮反馈式方法应对 LLMs 的动态拦截。"},
            ),
        ]
        merged = _merge_small_chunks(
            chunks,
            min_characters=200,
            max_characters=1200,
            min_tokens=200,
            max_tokens=600,
            token_counter=len,
        )
        self.assertEqual(len(merged), 1)
        self.assertIn("其\n\n首先，在初始角色引导阶段。", merged[0].content)
        self.assertNotIn("## 采用多轮", merged[0].content)
        self.assertEqual(merged[0].section, "2）PentestAgent 框架")

    def test_do_not_merge_real_heading(self) -> None:
        chunks = [
            TextChunk(
                "p:p1",
                "p",
                0,
                "## 2）PentestAgent 框架\n\n另一个典型代表是 PentestAgent [15] 框架，其",
                page_start=4,
                page_end=4,
                section="2）PentestAgent 框架",
                metadata={"section_path": "2）PentestAgent 框架"},
            ),
            TextChunk(
                "p:p2",
                "p",
                1,
                "## 2.2 场景化角色适配\n\n场景化决策适配技术是……",
                page_start=4,
                page_end=4,
                section="2.2 场景化角色适配",
                metadata={"section_path": "2.2 场景化角色适配"},
            ),
        ]
        merged = _merge_small_chunks(
            chunks,
            min_characters=200,
            max_characters=1200,
            min_tokens=200,
            max_tokens=600,
            token_counter=len,
        )
        self.assertEqual(len(merged), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
