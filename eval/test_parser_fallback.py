"""验证 PDF 解析的「Docling 优先 + pypdf 回退」链路。

真 docling 未安装时，用注入假模块的方式覆盖四条分支：
  1. 没有 docling            -> 直接用 pypdf
  2. Docling 抛异常          -> 回退 pypdf，并记录原因
  3. Docling 抽不到正文      -> 回退 pypdf
  4. Docling 正常返回带分页   -> 用 Docling，页码必须等于真实页码（空页不前移）
  5. Docling 老版本不分页    -> 单页输出 + 明确提示
"""

from __future__ import annotations

import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

from utils.read_utils.pdf_parsers import (
    DoclingPdfParser,
    PypdfParser,
    docling_available,
    parse_pdf,
)

PDF = ROOT / "data" / "人工智能大模型安全机理研究.pdf"

PASS: list[str] = []
FAIL: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(name)
    print(("  [OK]   " if condition else "  [FAIL] ") + name + (f"  -> {detail}" if detail else ""))


def drop_fake_docling() -> None:
    for key in [k for k in sys.modules if k == "docling" or k.startswith("docling.")]:
        del sys.modules[key]


def install_fake_docling(converter_cls: type) -> None:
    """把一个假的 docling.document_converter 塞进 sys.modules。"""

    drop_fake_docling()
    pkg = types.ModuleType("docling")
    pkg.__path__ = []  # type: ignore[attr-defined]
    mod = types.ModuleType("docling.document_converter")
    mod.DocumentConverter = converter_cls  # type: ignore[attr-defined]
    sys.modules["docling"] = pkg
    sys.modules["docling.document_converter"] = mod


class FakeDocument:
    def __init__(self, pages: list[str], support_placeholder: bool = True) -> None:
        self._pages = pages
        self._support = support_placeholder

    def export_to_markdown(self, **kwargs):
        if not self._support:
            if kwargs:
                raise TypeError("export_to_markdown() got an unexpected keyword argument")
            return "\n\n".join(self._pages)
        placeholder = kwargs.get("page_break_placeholder", "")
        return placeholder.join(self._pages)


def make_converter(pages=None, support_placeholder=True, boom=False, empty=False):
    class _Converter:
        def convert(self, path: str):
            if boom:
                raise RuntimeError("model weights missing")
            doc = FakeDocument([] if empty else (pages or []), support_placeholder)
            return types.SimpleNamespace(document=doc)

    return _Converter


def main() -> None:
    assert PDF.is_file(), f"缺少测试文件 {PDF}"

    print("场景 1：环境里没有 docling")
    # 真 docling 可能已经装在这台机器上，用 sys.modules 里塞 None 强制"导入失败"，
    # 才能测到未安装时的分支。
    drop_fake_docling()
    sys.modules["docling"] = None  # type: ignore[assignment]
    check("docling_available() 为 False", docling_available() is False)
    result = parse_pdf(PDF)
    check("回退到 pypdf", result.parser_used == "pypdf", result.parser_used)
    check("有正文", len(result.pages) > 0, f"{len(result.pages)} 页")
    sys.modules.pop("docling", None)

    print("\n场景 2：Docling 解析抛异常")
    install_fake_docling(make_converter(boom=True))
    check("docling_available() 为 True", docling_available() is True)
    result = parse_pdf(PDF)
    check("回退到 pypdf", result.parser_used == "pypdf", result.parser_used)
    check("记录了回退原因", any("已回退 pypdf" in n for n in result.notes), str(result.notes)[:120])
    check("没有把回退当失败", result.warnings == [], str(result.warnings))
    check("正文仍然拿到", len(result.pages) > 0)

    print("\n场景 3：Docling 抽不到正文（等价纯扫描件）")
    install_fake_docling(make_converter(empty=True))
    result = parse_pdf(PDF)
    check("回退到 pypdf", result.parser_used == "pypdf", result.parser_used)
    check("记录了 Docling 无正文", any("没有抽取到正文" in n for n in result.notes), str(result.notes)[:120])
    check("正文仍然拿到", len(result.pages) > 0)

    print("\n场景 4：Docling 正常返回，且中间有一页空白")
    pages = ["第一页正文", "", "第三页正文"]
    install_fake_docling(make_converter(pages=pages))
    result = parse_pdf(PDF)
    check("使用 Docling", result.parser_used == "docling", result.parser_used)
    check("页码为 1 和 3（空页不让后续页码前移）",
          [p.page_number for p in result.pages] == [1, 3],
          str([p.page_number for p in result.pages]))
    check("没有多余告警", result.warnings == [], str(result.warnings))

    print("\n场景 5：Docling 老版本不支持分页占位")
    install_fake_docling(make_converter(pages=pages, support_placeholder=False))
    result = parse_pdf(PDF)
    check("仍使用 Docling", result.parser_used == "docling", result.parser_used)
    check("退化为单页", len(result.pages) == 1, f"{len(result.pages)} 页")
    check("明确提示页码不可用", any("页码定位不可用" in n for n in result.notes), str(result.notes)[:120])

    print("\n场景 6：强制 pypdf 时不应触碰 docling")
    install_fake_docling(make_converter(boom=True))
    result = parse_pdf(PDF, prefer="pypdf")
    check("解析器为 pypdf", result.parser_used == "pypdf", result.parser_used)
    check("没有回退提示", result.notes == [], str(result.notes))

    drop_fake_docling()
    print(f"\n通过 {len(PASS)} 项，失败 {len(FAIL)} 项")
    if FAIL:
        print("失败项：" + "; ".join(FAIL))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
