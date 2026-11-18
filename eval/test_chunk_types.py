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

from utils.read_utils.chunkers import classify_chunk  # noqa: E402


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


if __name__ == "__main__":
    unittest.main(verbosity=2)
