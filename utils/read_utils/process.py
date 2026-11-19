"""论文文档处理：两步走。

    第 1 步  parse   PDF  →  paper.md     每页一个 `<!-- page: N -->` 标记
    第 2 步  chunk   paper.md → chunk.json 清洗（页眉页脚/摘要/参考文献）+ 切块

每篇论文一个目录，产物固定：

    <cache>/<paper_id>/
    ├── original.pdf
    ├── paper.md
    ├── chunk.json
    └── result.json     两步各自的数字与产物路径

刻意不做状态机、断点续跑、并发调度：这两步是纯本地计算，跑一遍几十秒到几分钟，
"文件在不在"就足够判断要不要重跑。
"""

from __future__ import annotations

import asyncio
import json
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path

from .chunkers import ChunkBuildResult, build_chunks_file, count_headings
from .metadata import build_metadata, rewrite_markdown_header, sha256_file, write_metadata
from .models import JsonObject, PaperDocument
from .paths import paper_dir
from .read_fulltext import async_convert_fulltext_to_markdown


@dataclass(slots=True)
class ProcessResult:
    """一篇论文的处理结果：两步的产出 + 数字。"""

    paper_id: str
    doc_dir: Path
    ok: bool = False
    # 第 1 步
    markdown_path: Path | None = None
    page_count: int | None = None
    parser_used: str = ""
    parse_seconds: float = 0.0
    notes: list[str] = field(default_factory=list)
    # 第 2 步
    chunks_path: Path | None = None
    chunk_count: int = 0
    parent_count: int = 0
    chunk_avg_chars: float = 0.0
    chunk_max_chars: int = 0
    headings: int = 0
    chunk_seconds: float = 0.0
    # 失败原因
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> JsonObject:
        return {
            "paperId": self.paper_id,
            "ok": self.ok,
            "doc_dir": str(self.doc_dir),
            "parse": {
                "markdown": str(self.markdown_path) if self.markdown_path else None,
                "pages": self.page_count,
                "parser": self.parser_used,
                "seconds": round(self.parse_seconds, 1),
                "notes": list(self.notes),
            },
            "chunk": {
                "file": str(self.chunks_path) if self.chunks_path else None,
                "count": self.chunk_count,
                "parents": self.parent_count,
                "avg_chars": round(self.chunk_avg_chars, 1),
                "max_chars": self.chunk_max_chars,
                "headings": self.headings,
                "seconds": round(self.chunk_seconds, 1),
            },
            "warnings": list(self.warnings),
        }


async def process_pdf(
    pdf_path: str | Path,
    *,
    cache_root: str | Path = "data/paper_cache",
    paper_id: str | None = None,
    title: str = "",
    authors: list[str] | None = None,
    year: int | None = None,
    venue: str = "",
    doi: str = "",
    prefer: str | None = None,
) -> ProcessResult:
    """处理一篇 PDF：解析 → 切块，返回两步的结果。

    `prefer` 为 None 时由 `PDF_PARSER` 环境变量决定（auto / docling / pypdf）。
    已存在的 paper.md / chunk.json 会被两个步骤各自复用，想强制重跑就删掉它们。

    `title / authors / year / venue / doi` 是显式指定的书目信息，优先级最高；
    不传时由 metadata.py 从 paper.md 首页、PDF 内嵌元数据和
    `<pdf_stem>.meta.json` sidecar 里补齐。
    """

    source = Path(pdf_path).expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(source)

    key = paper_id or source.stem
    paper = PaperDocument(
        id=key,
        # 本地文档的稳定编号始终用文件名，不能被 DOI 顶替：
        # 否则传 --doi 会改变缓存目录和 chunkId 前缀。
        paperId=key,
        title=title or source.stem,
        authors=list(authors or []),
        year=year,
        venue=venue or None,
        doi=doi or None,
    )
    doc_dir = paper_dir(cache_root, paper)
    doc_dir.mkdir(parents=True, exist_ok=True)
    result = ProcessResult(paper_id=key, doc_dir=doc_dir)

    # 原文归位：统一叫 original.pdf，后续所有步骤只认这个路径
    original = doc_dir / "original.pdf"
    if source != original:
        shutil.copy2(source, original)

    # 缓存重跑时 source 可能已经是 original.pdf，此时沿用上一次记录的文件名。
    previous_original = _previous_value(doc_dir / "metadata.json", "originalFile")
    source_name = previous_original if source.name == "original.pdf" and previous_original else source.name
    previous_parser = _previous_value(doc_dir / "result.json", "parse", "parser")
    digest = await asyncio.to_thread(sha256_file, original)
    overrides: JsonObject = {
        "title": title,
        "authors": authors or [],
        "year": year,
        "venue": venue,
        "doi": doi,
    }
    # 先写一份基础 metadata：即使后面的解析失败，也留下来源指纹和书目信息。
    payload = await asyncio.to_thread(
        build_metadata,
        paper,
        pdf_path=source,
        source_name=source_name,
        markdown_text="",
        sha256=digest,
        overrides=overrides,
    )
    write_metadata(doc_dir, payload)

    # ---- 第 1 步：解析 ----
    started = time.perf_counter()
    conversion = await async_convert_fulltext_to_markdown(
        paper,
        source_path=original,
        source_url=None,
        output_dir=doc_dir,
        prefer=prefer,
    )
    result.parse_seconds = time.perf_counter() - started
    result.parser_used = conversion.parser_used
    result.notes = list(conversion.notes)
    result.warnings = list(conversion.warnings)
    if not conversion.markdown_path:
        _append_metadata_note(result, payload, source.stem)
        _write_result(result)
        return result
    result.markdown_path = conversion.markdown_path
    result.page_count = conversion.page_count

    # ---- 书目信息：解析完成后从 paper.md 首页补全 ----
    markdown_text = await asyncio.to_thread(conversion.markdown_path.read_text, encoding="utf-8")
    payload = await asyncio.to_thread(
        build_metadata,
        paper,
        pdf_path=source,
        source_name=source_name,
        markdown_text=markdown_text,
        sha256=digest,
        overrides=overrides,
    )
    write_metadata(doc_dir, payload)
    _apply_metadata_to_paper(paper, payload)
    parser_for_header = conversion.parser_used or previous_parser
    if parser_for_header:
        result.parser_used = parser_for_header
    await asyncio.to_thread(
        rewrite_markdown_header,
        conversion.markdown_path,
        payload,
        page_count=conversion.page_count,
        parser=parser_for_header,
    )
    _append_metadata_note(result, payload, source.stem)

    # ---- 第 2 步：清洗 + 切块 ----
    started = time.perf_counter()
    built: ChunkBuildResult = await asyncio.to_thread(
        build_chunks_file,
        paper,
        markdown_path=conversion.markdown_path,
        chunks_path=doc_dir / "chunk.json",
    )
    result.chunk_seconds = time.perf_counter() - started
    result.chunks_path = built.chunks_path
    result.chunk_count = len(built.chunks)
    result.parent_count = len(built.parents)
    if built.chunks:
        lengths = [len(chunk.content) for chunk in built.chunks]
        result.chunk_avg_chars = sum(lengths) / len(lengths)
        result.chunk_max_chars = max(lengths)
    result.headings = count_headings(conversion.markdown_path.read_text(encoding="utf-8"))
    result.ok = result.chunk_count > 0
    if not result.ok:
        result.warnings.append("清洗后没有剩余正文，检查是否为扫描件或全文都是参考文献")

    _write_result(result)
    return result


def _apply_metadata_to_paper(paper: PaperDocument, payload: JsonObject) -> None:
    """把合并后的书目信息回填到 PaperDocument，供 chunk.json 顶层使用。"""

    title = payload.get("title")
    if isinstance(title, str) and title.strip():
        paper.title = title.strip()
    authors = payload.get("authors")
    if isinstance(authors, list) and authors:
        paper.authors = [str(author) for author in authors]
    keywords = payload.get("keywords")
    if isinstance(keywords, list) and keywords:
        paper.keywords = [str(keyword) for keyword in keywords]
    year = payload.get("year")
    if isinstance(year, int):
        paper.year = year
    venue = payload.get("venue")
    if isinstance(venue, str) and venue.strip():
        paper.venue = venue.strip()
    doi = payload.get("doi")
    if isinstance(doi, str) and doi.strip():
        paper.doi = doi.strip()


def _previous_value(path: Path, *keys: str) -> str:
    """从已有的 JSON 产物里读一个字符串字段（缓存重跑时保留原信息）。"""

    try:
        payload: object = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ""
    for key in keys:
        if not isinstance(payload, dict):
            return ""
        payload = payload.get(key)
    return str(payload).strip() if payload not in (None, "") else ""


def _append_metadata_note(result: ProcessResult, payload: JsonObject, stem: str) -> None:
    """书目信息没抽全时给一条可操作的提示。"""

    missing = [label for label, key in (("作者", "authors"), ("年份", "year")) if not payload.get(key)]
    if missing:
        result.notes.append(
            f"书目信息未识别：{'、'.join(missing)}；可用 --authors/--year 或 {stem}.meta.json 补充"
        )


def _write_result(result: ProcessResult) -> None:
    """把两步的结果落成 result.json，方便直接看。"""

    try:
        (result.doc_dir / "result.json").write_text(
            json.dumps(result.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except OSError:
        pass
