"""PDF 正文解析。

策略：**Docling 优先，pypdf 兜底**。

- Docling 负责版面理解（双栏阅读顺序、标题层级、表格转 Markdown），是解析质量
  的主要来源；
- 当 Docling 未安装、解析抛错、或没有抽到任何正文（例如纯扫描件且未启用 OCR）
  时，自动回退到 pypdf。pypdf 不依赖额外模型，保证任何环境下都有一条能跑通的路径。

上层只需要调用 `parse_pdf()`，不需要关心到底用了哪个解析器；实际使用的解析器
和回退原因分别记录在 `PdfParseResult.parser_used` 与 `PdfParseResult.notes` 里。
"""

from __future__ import annotations

import os
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path


# Docling 的 export_to_markdown 支持传入一个“分页占位串”，导出后再按它切开，
# 就能还原出每一页的 Markdown，同时保留页码。
_PAGE_BREAK_TOKEN = "\n\n<<<DOCLING_PAGE_BREAK>>>\n\n"


@dataclass(slots=True)
class ParsedPdfPage:
    """保存 PDF 单页解析后的文字。"""

    page_number: int
    text: str
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass(slots=True)
class PdfParseResult:
    """保存一次 PDF 解析的统一结果。

    不管底层是 Docling 还是 pypdf，最终都整理成 pages + warnings。`notes` 记录
    回退、降级之类不影响主流程的提示，不会让调用方误判为失败。
    """

    pages: list[ParsedPdfPage] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    parser_used: str = ""
    notes: list[str] = field(default_factory=list)


class BasePdfParser(ABC):
    """PDF 解析器基类：输入一个 PDF 文件，输出一组页文字。"""

    name = "base"

    @abstractmethod
    def parse(self, source_path: Path) -> PdfParseResult:
        """读取 PDF 并返回统一格式的结果。"""


class DoclingPdfParser(BasePdfParser):
    """用 Docling 解析 PDF，保留版面结构（标题、表格、阅读顺序）。

    中文注释：Docling 会做版面分析，输出的 Markdown 带标题层级和表格，正好是
    后续分块与检索需要的东西。它依赖 torch 与版面模型，速度比 pypdf 慢得多，
    所以只作为首选而不是唯一选择——任何一步失败都要能退回 pypdf。
    """

    name = "docling"

    def parse(self, source_path: Path) -> PdfParseResult:
        try:
            from docling.document_converter import DocumentConverter
        except ImportError:
            return PdfParseResult(warnings=["未安装 docling，无法使用 Docling 解析"])
        except Exception as exc:  # noqa: BLE001 - 依赖损坏也要能回退
            return PdfParseResult(warnings=[f"导入 docling 失败：{type(exc).__name__}: {exc}"])

        try:
            converter = _build_docling_converter()
            converted = converter.convert(str(source_path))
            document = converted.document
        except Exception as exc:  # noqa: BLE001 - 模型缺失、显存不足、格式不支持等统一回退
            return PdfParseResult(warnings=[f"Docling 解析失败：{type(exc).__name__}: {exc}"])

        notes: list[str] = []
        try:
            markdown, has_page_breaks = _docling_markdown(document)
        except Exception as exc:  # noqa: BLE001
            return PdfParseResult(warnings=[f"Docling 结果转 Markdown 失败：{type(exc).__name__}: {exc}"])

        if not has_page_breaks:
            notes.append("Docling 未提供分页信息，整篇作为单页写出，页码定位不可用")

        pages = [
            ParsedPdfPage(page_number=index, text=_normalise_text(text), metadata={"parser": self.name})
            for index, text in enumerate(markdown, start=1)
            if text.strip()
        ]
        if not pages:
            return PdfParseResult(warnings=["Docling 没有抽取到正文，可能是纯图像扫描件且未启用 OCR"])
        return PdfParseResult(pages=pages, parser_used=self.name, notes=notes)


def _env_flag(name: str, default: bool) -> bool:
    """读取 1/0、true/false 形式的环境开关。"""

    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() not in {"0", "false", "no", "off"}


def _build_docling_converter():
    """构造 DocumentConverter，并允许用环境变量调节设备与重开销模块。

    三个开关（都可不设，不设等于走 Docling 默认配置）：

    - `DOCLING_DEVICE`: auto / cpu / cuda。GPU 机器上设 cuda 会明显加速；
    - `DOCLING_OCR`: 1/0，是否对图像页跑 OCR。扫描件需要 1，纯文本 PDF 设 0 可省内存；
    - `DOCLING_TABLE`: 1/0，是否启用表格结构识别。关掉能省一条模型和显存。

    任何一项构造失败都退回默认 `DocumentConverter()`，保证不会因为版本差异直接崩掉。
    """

    from docling.document_converter import DocumentConverter

    device = (os.environ.get("DOCLING_DEVICE") or "auto").strip().lower()
    ocr = _env_flag("DOCLING_OCR", True)
    table = _env_flag("DOCLING_TABLE", True)
    if device in {"", "auto"} and ocr and table:
        return DocumentConverter()

    try:
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import PdfPipelineOptions
        from docling.document_converter import PdfFormatOption

        pipeline = PdfPipelineOptions()
        pipeline.do_ocr = ocr
        pipeline.do_table_structure = table
        if device in {"cpu", "cuda"}:
            try:
                from docling.datamodel.accelerator_options import AcceleratorDevice, AcceleratorOptions

                wanted = AcceleratorDevice.CUDA if device == "cuda" else AcceleratorDevice.CPU
                pipeline.accelerator_options = AcceleratorOptions(device=wanted)
            except Exception:  # noqa: BLE001 - 老版本没有 accelerator_options
                pass
        return DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline)})
    except Exception:  # noqa: BLE001 - 版本差异时退回默认配置
        return DocumentConverter()


class PypdfParser(BasePdfParser):
    """用 pypdf 读取 PDF 正文的基础解析器，作为 Docling 的回退方案。"""

    name = "pypdf"

    def parse(self, source_path: Path) -> PdfParseResult:
        """用 pypdf 逐页提取文字。

        pypdf 对扫描版 PDF、复杂公式和双栏排版不一定理想，但它不依赖模型、速度
        快，适合作为兜底。解析后的文字会先做一层简单清理，减少页眉、页脚和参考
        文献对后续提取的干扰。
        """

        try:
            from pypdf import PdfReader
        except ImportError:
            return PdfParseResult(warnings=["未安装 pypdf，暂时无法读取 PDF 正文"])
        try:
            reader = PdfReader(str(source_path))
            raw_pages = [page.extract_text() or "" for page in reader.pages]
        except Exception as exc:  # noqa: BLE001
            return PdfParseResult(warnings=[f"PDF 正文读取失败：{exc}"])
        if not any(page.strip() for page in raw_pages):
            return PdfParseResult(warnings=["PDF 中没有可读取的文字，可能是扫描文件"])
        # 这一步只负责「拿到每一页的原始文字」，页眉页脚、摘要、参考文献的清理
        # 统一交给第 2 步的分块器，避免两处各写一套规则、互相打架。
        pages = [
            ParsedPdfPage(page_number=index, text=_normalise_text(text), metadata={"parser": self.name})
            for index, text in enumerate(raw_pages, start=1)
            if text.strip()
        ]
        return PdfParseResult(pages=pages, parser_used=self.name)


def docling_available() -> bool:
    """判断当前环境是否装了可用的 docling。"""

    try:
        import docling.document_converter  # noqa: F401
    except Exception:  # noqa: BLE001 - 任何导入错误都视为不可用
        return False
    return True


def get_pdf_parser(name: str = "auto") -> BasePdfParser:
    """按名字返回 PDF 解析器。

    - "docling"：强制 Docling；
    - "pypdf"：强制 pypdf；
    - "auto"（默认）：装了 docling 就用 Docling，否则 pypdf。
    """

    if name == "docling":
        return DoclingPdfParser()
    if name == "pypdf":
        return PypdfParser()
    if name == "auto":
        return DoclingPdfParser() if docling_available() else PypdfParser()
    raise ValueError(f"未知 PDF 解析器：{name}")


def parse_pdf(source_path: Path, *, prefer: str | None = None) -> PdfParseResult:
    """解析 PDF，Docling 优先，失败或无正文时回退 pypdf。

    `prefer` 不传时读环境变量 `PDF_PARSER`（auto / docling / pypdf），
    这样批量脚本改一个环境变量就能切换解析器，不用改调用链。
    """

    prefer = (prefer or os.environ.get("PDF_PARSER") or "auto").strip().lower()
    primary = get_pdf_parser(prefer)
    if primary.name == "pypdf":
        result = primary.parse(source_path)
        # auto 模式下 docling 不可用会直接拿到 pypdf；把原因写进 notes，
        # 否则用户只看到 parser=pypdf，不知道是环境缺 docling。
        if prefer == "auto":
            result.notes = ["未检测到 docling，auto 已回退 pypdf", *result.notes]
        return result

    first = primary.parse(source_path)
    if first.pages:
        return first

    fallback = PypdfParser().parse(source_path)
    fallback.notes = [
        f"Docling 未产出正文，已回退 pypdf：{'；'.join(first.warnings) or '原因未知'}",
        *(first.notes),
        *fallback.notes,
    ]
    # pypdf 也失败时，把两边的告警都带上，方便定位到底是扫描件还是文件损坏。
    if fallback.warnings or not fallback.pages:
        fallback.warnings = [*first.warnings, *fallback.warnings]
    return fallback


def _docling_markdown(document: object) -> tuple[list[str], bool]:
    """把 Docling 的文档对象转成按页切好的 Markdown。

    返回 (每页 Markdown, 是否拿到了真实分页)。旧版本 docling 不支持
    `page_break_placeholder`，此时退化成整篇一个 Markdown，并返回 False。
    """

    export = getattr(document, "export_to_markdown", None)
    if not callable(export):
        raise TypeError("Docling 文档对象没有 export_to_markdown 方法")

    try:
        markdown = export(page_break_placeholder=_PAGE_BREAK_TOKEN)
    except TypeError:
        return [str(export())], False

    markdown = str(markdown)
    if _PAGE_BREAK_TOKEN not in markdown:
        return [markdown], False
    return [part for part in markdown.split(_PAGE_BREAK_TOKEN)], True


def _normalise_text(value: str) -> str:
    """整理 PDF 抽取出来的文字。

    删除空字符，压缩过多空行。这里不做激进改写，避免误伤公式、标题和表格说明。
    """

    text = value.replace("\x00", "")
    text = re.sub(r"[ \t]+\n", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()
