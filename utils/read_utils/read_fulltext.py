"""PDF 全文转 Markdown：带缓存，每页写入一个 `<!-- page: N -->` 标记供后续定位。"""

from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from .metadata import extract_from_markdown
from .models import PaperDocument
from .pdf_parsers import parse_pdf


_UNSUPPORTED_FULLTEXT_WARNING = "暂不支持该全文文件格式"


@dataclass(slots=True)
class MarkdownConversion:
    """保存全文转成 Markdown 后的文件位置、页数和提示信息。"""

    markdown_path: Path | None = None
    page_count: int | None = None
    warnings: list[str] = field(default_factory=list)
    # 解析器回退、降级等提示，不影响结果可用性，单独放，避免被当成失败。
    notes: list[str] = field(default_factory=list)
    parser_used: str = ""


async def async_convert_fulltext_to_markdown(
    paper: PaperDocument,
    *,
    source_path: Path,
    source_url: str | None,
    output_dir: Path | None = None,
    prefer: str | None = None,
) -> MarkdownConversion:
    """第 1 步：PDF → Markdown（每页一个 `<!-- page: N -->` 标记）。

    `output_dir` 指定产物目录；不传时退回 PDF 同目录（旧行为，仅用于单篇临时
    验证）。批量处理必须传每篇独立的目录，否则同目录的多篇论文会互相覆盖。
    """

    markdown_path = _markdown_output_path(source_path, output_dir)
    # 缓存文件是否存在，本质也是本地磁盘操作，同样放进 to_thread。
    cached = await asyncio.to_thread(_load_cached_markdown, markdown_path)
    if cached is not None:
        return cached

    if source_path.suffix.lower() != ".pdf":
        return MarkdownConversion(warnings=[_UNSUPPORTED_FULLTEXT_WARNING])
    # PDF 解析和 Markdown 写入是最容易卡住主流程的本地重操作，只把这一段丢进线程。
    return await asyncio.to_thread(
        _convert_pdf_with_parser,
        paper,
        source_path,
        source_url,
        markdown_path,
        prefer,
    )


def _markdown_output_path(source_path: Path, output_dir: Path | None = None) -> Path:
    """统一计算 Markdown 结果文件路径，避免不同入口各自拼路径。"""

    return (output_dir or source_path.parent) / "paper.md"


def _load_cached_markdown(markdown_path: Path) -> MarkdownConversion | None:
    """读取已经生成好的 Markdown 缓存，没有缓存时返回空值。"""

    if not _has_non_empty_file(markdown_path):
        return None
    return MarkdownConversion(
        markdown_path=markdown_path,
        page_count=_read_page_count(markdown_path),
        parser_used=_read_parser(markdown_path),
    )


def _has_non_empty_file(path: Path) -> bool:
    """判断已有 Markdown 缓存是否存在，并且里面确实有内容。"""

    try:
        return path.is_file() and path.stat().st_size > 0
    except OSError:
        return False


def _markdown_header(paper: PaperDocument, page_count: int | None, parser: str = "") -> str:
    """生成 Markdown 开头的论文基本信息。

    本地文档不再写 source_url；作者/年份/DOI 有值才写，避免一片 null。
    """

    header = {
        "paper_id": paper.id,
        "title": paper.title,
        "authors": list(paper.authors),
        "year": paper.year,
        "doi": paper.doi,
        "parser": parser,
        "page_count": page_count,
    }
    header = {key: value for key, value in header.items() if value not in (None, "", [])}
    return "---\n" + json.dumps(header, ensure_ascii=False, indent=2) + "\n---"


_HEADER_PATTERN = re.compile(r"(?s)^---\s*(.*?)\s*---")


def _read_header_text(markdown_path: Path) -> str:
    """只取 front matter，避免作者/标题很长时把 page_count 挤出截断范围。"""

    try:
        text = markdown_path.read_text(encoding="utf-8")
    except OSError:
        return ""
    match = _HEADER_PATTERN.match(text)
    return match.group(1) if match else text[:2000]


def _read_page_count(markdown_path: Path) -> int | None:
    """从已有 Markdown 中读出 PDF 页数，缓存文件不完整时返回空值。"""

    match = re.search(r'"page_count":\s*(\d+)', _read_header_text(markdown_path))
    return int(match.group(1)) if match else None


def _read_parser(markdown_path: Path) -> str:
    """从已有 Markdown 的 front matter 读出生成它的解析器。"""

    match = re.search(r'"parser":\s*"([^"]+)"', _read_header_text(markdown_path))
    return match.group(1) if match else ""


def _convert_pdf_with_parser(
    paper: PaperDocument,
    source_path: Path,
    source_url: str | None,
    markdown_path: Path,
    prefer: str | None = None,
) -> MarkdownConversion:
    """解析 PDF 并生成 Markdown。

    Docling 优先、pypdf 兜底的选择与回退都封装在 `parse_pdf` 里，这里只负责把
    逐页结果拼成带页码标记的 Markdown。页码直接取解析器给出的真实页码，不做
    重新编号——重新编号会让空页之后的引用全部错位。
    """

    parsed = parse_pdf(source_path, prefer=prefer)
    if parsed.warnings:
        return MarkdownConversion(warnings=parsed.warnings, notes=parsed.notes, parser_used=parsed.parser_used)
    if not parsed.pages:
        return MarkdownConversion(warnings=["PDF 中没有可读取的正文"], notes=parsed.notes, parser_used=parsed.parser_used)

    # 首页信息顺手补进 PaperDocument，让 front matter 和 metadata.json 用同一份书目信息。
    extracted = extract_from_markdown("\n\n".join(page.text for page in parsed.pages))
    if (not paper.title or paper.title == source_path.stem) and extracted.title:
        paper.title = extracted.title
    if not paper.authors:
        paper.authors = list(extracted.authors)
    if paper.year is None:
        paper.year = extracted.year
    if not paper.doi:
        paper.doi = extracted.doi

    body: list[str] = [_markdown_header(paper, len(parsed.pages), parsed.parser_used)]
    for page in parsed.pages:
        body.extend([f"<!-- page: {page.page_number} -->", page.text])
    markdown_path.write_text("\n\n".join(body).strip() + "\n", encoding="utf-8")
    return MarkdownConversion(
        markdown_path=markdown_path,
        page_count=len(parsed.pages),
        notes=parsed.notes,
        parser_used=parsed.parser_used,
    )
