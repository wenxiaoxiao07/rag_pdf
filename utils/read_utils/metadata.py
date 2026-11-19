"""论文书目信息提取与 metadata.json 生成。

本地自上传的 PDF 没有下载器提供的作者、年份、来源 URL 等字段。这里从
`paper.md` 首页、PDF 内嵌元数据和用户提供的 sidecar / 命令行参数里补齐，
并且只写“本地文档真正有意义”的字段。

取值优先级（高 → 低）：

    命令行参数 / <pdf_stem>.meta.json / <pdf_name>.meta.json
    paper.md 首页规则（标题、作者行、年份、DOI）
    PDF 内嵌元数据（/Title、/Author）
    文件名（仅 title 的最终兜底）

抽不到的字段直接省略，不再输出 url / pdf_url / source_url / content_type，
也不再写一堆 null。

sidecar 示例（放在 PDF 旁边，文件名 ``<pdf_stem>.meta.json``）::

    {
      "title": "LLMs as Hackers: Autonomous Linux Privilege Escalation Attacks",
      "authors": ["Andreas Happe", "Aaron Kaplan", "Jürgen Cito"],
      "year": 2026,
      "venue": "SN Computer Science",
      "doi": "10.1007/s10664-025-10758-3"
    }

也支持中文键：标题 / 作者 / 年份 / 期刊 / 会议。
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from .models import JsonObject, PaperDocument


PAGE_MARKER = re.compile(r"<!--\s*page:\s*(\d+)\s*-->")
_FRONT_MATTER = re.compile(r"(?s)^---\s*.*?\s*---\s*")
_DOI = re.compile(r"\b10\.\d{4,9}/[^\s\"'<>]+")
_KEYWORD_LABEL = re.compile(
    r"^\s*(?:#{1,6}\s*)?(?:关\s*键\s*词|关\s*键\s*字|key\s*words?|keywords?)"
    r"\s*[:：\-—]?\s*(.*)$",
    re.I,
)

# 一行里出现这些词，基本可以断定不是作者行（单位、日期、联系方式等）。
_NON_AUTHOR_HINTS = (
    "abstract",
    "摘要",
    "keyword",
    "关键词",
    "doi",
    "received",
    "accepted",
    "published",
    "copyright",
    "university",
    "institute",
    "学院",
    "大学",
    "研究所",
    "实验室",
    "中心",
    "email",
    "@",
    "http",
    "收稿日期",
    "基金",
    "作者简介",
)

_TITLE_SKIP = {
    "abstract",
    "摘要",
    "keywords",
    "关键词",
    "introduction",
    "引言",
    "references",
    "参考文献",
    "acknowledgements",
    "致谢",
}


@dataclass(slots=True)
class Bibliographic:
    """从单个信息源抽到的书目字段，全部可为空。"""

    title: str = ""
    authors: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    year: int | None = None
    venue: str = ""
    doi: str = ""


def _page_texts(markdown: str, *, limit: int) -> list[str]:
    """按 `<!-- page: N -->` 取前几页正文，并去掉 YAML front matter。"""

    text = _FRONT_MATTER.sub("", markdown.strip(), count=1)
    matches = list(PAGE_MARKER.finditer(text))
    if not matches:
        return [text]
    pages: list[str] = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        pages.append(text[match.end() : end])
    return pages[:limit]


def _clean_title(value: str) -> str:
    """去掉 Markdown 标记、多余空白和首尾标点。"""

    title = re.sub(r"^#{1,6}\s*", "", value.strip())
    title = re.sub(r"\s+", " ", title)
    return title.strip(" \t-—–:：.。,，;；")


def _is_usable_title(value: str) -> bool:
    """过滤章节标题、图表标题、日期行等伪标题。"""

    if not value or len(value) < 5 or len(value) > 300:
        return False
    normalized = re.sub(r"\s+", "", value).lower()
    if normalized in _TITLE_SKIP:
        return False
    if re.match(r"^(?:fig|figure|table|图|表)\s*[\d一二三四五六七八九十]", value, re.I):
        return False
    if re.match(r"^\d+(?:\.\d+)*\s+\S", value):
        return False
    if re.search(r"(?:收稿日期|doi\s*:|https?://|@)", value, re.I):
        return False
    return bool(re.search(r"[A-Za-z一-鿿]", value))


def _find_title(lines: list[str]) -> tuple[str, int]:
    """只认 Markdown 标题行，避免 pypdf 乱序文本里抓到栏目名。"""

    for index, line in enumerate(lines):
        match = re.match(r"^#{1,6}\s+(.+)$", line)
        if not match:
            continue
        title = _clean_title(match.group(1))
        if _is_usable_title(title):
            return title, index
    return "", -1


def _clean_author(value: str) -> str:
    """清理单个作者名：去单位括号、去尾随上标、压缩空白。"""

    author = re.sub(r"[（(][^（）()]*[）)]", "", value)
    # 末尾的 1 / 2 / ¹² / * / † 等上标标记
    author = re.sub(r"(?:\s*(?:\d{1,2}|[*†‡§#]|[⁰¹²³⁴⁵⁶⁷⁸⁹]+))+$", "", author)
    author = re.sub(r"\s+", " ", author).strip(" ,;，；、.·•-")
    if not author or len(author) > 80:
        return ""
    if not re.search(r"[A-Za-z一-鿿]", author):
        return ""
    if re.search(r"@|https?://|www\.", author, re.I):
        return ""
    return author


def _looks_like_author_line(line: str) -> bool:
    """判断一行是否可能是作者行（而不是单位、摘要、日期）。"""

    value = line.strip()
    if not value or value.startswith(("#", "<!--", "|", "!", ">", "-", "[")):
        return False
    if len(value) > 200:
        return False
    lowered = value.lower()
    if any(hint in lowered for hint in _NON_AUTHOR_HINTS):
        return False
    if re.match(r"^(?:图|表|fig|table)\s*[\d一二三四五六七八九十]", value, re.I):
        return False
    return True


def _split_authors(line: str) -> list[str]:
    """把一行作者拆成列表。支持 ``A · B``、``A, B``、``A and B`` 等写法。"""

    value = re.sub(r"^(?:authors?|作者)\s*[：:]\s*", "", line.strip(), flags=re.I)
    value = re.sub(r"[（(][^（）()]*[）)]", "", value)
    parts = re.split(r"\s*[·•]\s*|\s*[,，、;；]\s*|\s+(?:and|&)\s+", value)
    authors = [author for author in (_clean_author(part) for part in parts) if author]
    # 单行超过 20 个“作者”基本是误拆，宁可不写。
    return authors[:20] if len(authors) <= 20 else []


def _find_authors(lines: list[str], title_index: int) -> list[str]:
    """在标题之后的几行里找作者行。"""

    if title_index < 0:
        return []
    for line in lines[title_index + 1 : title_index + 10]:
        if not _looks_like_author_line(line):
            continue
        authors = _split_authors(line)
        if authors:
            return authors
    return []


_YEAR_PATTERNS = (
    re.compile(r"published\s+online\s*:?\s*[^\n]{0,80}?(\d{4})", re.I),
    re.compile(r"(?:©|\(c\)|copyright)\s*(?:the\s+author\(s\)\s*)?(\d{4})", re.I),
    re.compile(r"(?:出版日期|收稿日期|收稿|修回日期)\s*[：:]\s*(\d{4})"),
    re.compile(r"(\d{4})\s*年\s*(?:第\s*)?\d+\s*期"),
    re.compile(r"(\d{4})\s*年\s*\d+\s*月"),
    re.compile(r"(?:received|accepted)\s*:?\s*[^\n]{0,80}?(\d{4})", re.I),
)


def _find_year(text: str) -> int | None:
    """从首页/次页找出版年份，优先 published online，其次版权页。"""

    current = datetime.now().year
    for pattern in _YEAR_PATTERNS:
        for match in pattern.finditer(text):
            year = int(match.group(1))
            if 1900 <= year <= current + 1:
                return year
    return None


def _find_doi(text: str) -> str:
    """从首页/次页取第一个 DOI，去掉尾随标点。"""

    for match in _DOI.finditer(text):
        return match.group(0).rstrip(".,;)]}>")
    return ""


def _split_keywords(value: str) -> list[str]:
    """把一行关键词拆成列表，兼容中英文分隔符和空格写法。"""

    text = unicodedata.normalize("NFKC", value or "").strip()
    if not text:
        return []
    # 有些期刊写成 `Key words: a, b, c`，有些中文写成 `关键词：a b c`。
    if re.search(r"[一-鿿]", text) and not re.search(r"[;；,，、|·]", text):
        parts = re.split(r"\s+", text)
    else:
        parts = re.split(r"[;；,，、|·]+", text)

    keywords: list[str] = []
    seen: set[str] = set()
    for part in parts:
        keyword = re.sub(r"\s+", " ", part).strip(" \t\r\n.。;；,，、:：-—()（）[]【】")
        # PDF 有时在中文词中间插入空格（“自进 化学习”），这里只去掉汉字之间的空白。
        keyword = re.sub(r"(?<=[一-鿿])\s+(?=[一-鿿])", "", keyword)
        if not keyword or len(keyword) > 80:
            continue
        if keyword.casefold() in {"keyword", "keywords", "关键词", "关键字"}:
            continue
        if keyword.casefold() in seen:
            continue
        seen.add(keyword.casefold())
        keywords.append(keyword)
    return keywords[:20]


def _find_keywords(lines: list[str]) -> list[str]:
    """从首页/次页的 `关键词` / `Keywords` 行提取关键词。

    中英文论文经常同时给出两行（`Keywords` + `关键词`），这里合并去重，
    让检索侧既能匹配英文术语，也能匹配中文术语。
    """

    keywords: list[str] = []
    seen: set[str] = set()
    for index, line in enumerate(lines):
        match = _KEYWORD_LABEL.match(line)
        if not match:
            continue
        raw = match.group(1).strip()
        if not raw and index + 1 < len(lines):
            raw = lines[index + 1].strip()
        for keyword in _split_keywords(raw):
            if keyword.casefold() in seen:
                continue
            seen.add(keyword.casefold())
            keywords.append(keyword)
    return keywords[:20]


def extract_from_markdown(markdown: str) -> Bibliographic:
    """从 paper.md 的前两页提取标题、作者、年份和 DOI。"""

    if not markdown:
        return Bibliographic()
    pages = _page_texts(markdown, limit=2)
    first_page = pages[0] if pages else ""
    first_lines = [line.strip() for line in first_page.splitlines() if line.strip()]
    title, title_index = _find_title(first_lines)
    authors = _find_authors(first_lines, title_index) if title_index >= 0 else []
    text = "\n".join(pages)
    all_lines = [line.strip() for line in text.splitlines() if line.strip()]
    return Bibliographic(
        title=title,
        authors=authors,
        keywords=_find_keywords(all_lines),
        year=_find_year(text),
        doi=_find_doi(text),
    )


def _pdf_title_is_plausible(title: str, pdf_path: Path) -> bool:
    """PDF 内嵌 /Title 经常是 "Microsoft Word - xxx.doc" 之类的垃圾。"""

    if not _is_usable_title(title):
        return False
    lowered = title.lower()
    if any(token in lowered for token in (".pdf", ".doc", ".docx", "untitled", "microsoft word")):
        return False
    return title.strip() != pdf_path.stem.strip()


def extract_from_pdf(pdf_path: Path) -> Bibliographic:
    """读取 PDF 内嵌元数据，只作为启发式失败后的兜底。"""

    try:
        from pypdf import PdfReader

        metadata = PdfReader(str(pdf_path)).metadata or {}
    except Exception:  # noqa: BLE001 - 读不到就当作没有
        return Bibliographic()

    raw_title = str(metadata.get("/Title") or "")
    title = _clean_title(raw_title)
    if not _pdf_title_is_plausible(title, pdf_path):
        title = ""
    raw_author = str(metadata.get("/Author") or "")
    authors = _split_authors(raw_author) if raw_author else []
    return Bibliographic(title=title, authors=authors)


def _pdf_first_pages_text(pdf_path: Path, *, limit: int = 2) -> str:
    """用 pypdf 读前两页纯文本。

    只用于补 DOI/年份：Docling 有时会把首页页脚里的 DOI 丢掉，而 pypdf 能看到。
    正文顺序不参与标题/作者判断，避免双栏 PDF 的乱序文本产生误判。
    """

    try:
        from pypdf import PdfReader

        reader = PdfReader(str(pdf_path))
        return "\n\n".join((page.extract_text() or "") for page in reader.pages[:limit])
    except Exception:  # noqa: BLE001 - 读不到就不补
        return ""


def read_sidecar(pdf_path: str | Path) -> JsonObject:
    """读取 PDF 旁边的 sidecar：``x.meta.json`` 或 ``x.pdf.meta.json``。"""

    path = Path(pdf_path)
    candidates = [path.with_suffix(".meta.json"), Path(f"{path}.meta.json")]
    for candidate in candidates:
        try:
            payload = json.loads(candidate.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(payload, dict):
            return payload
    return {}


def _normalise_sidecar(payload: JsonObject) -> JsonObject:
    """把 sidecar 的中英文键统一成内部字段。"""

    result: JsonObject = {}
    title = payload.get("title", payload.get("标题"))
    if isinstance(title, str) and title.strip():
        result["title"] = title.strip()

    raw_authors = payload.get("authors", payload.get("author", payload.get("作者")))
    if isinstance(raw_authors, str):
        raw_authors = re.split(r"[,，;；、]", raw_authors)
    if isinstance(raw_authors, list):
        authors = [author for author in (_clean_author(str(item)) for item in raw_authors) if author]
        if authors:
            result["authors"] = authors

    raw_keywords = payload.get("keywords", payload.get("keyword", payload.get("关键词")))
    if isinstance(raw_keywords, str):
        raw_keywords = _split_keywords(raw_keywords)
    if isinstance(raw_keywords, list):
        keywords = _split_keywords(";".join(str(item) for item in raw_keywords))
        if keywords:
            result["keywords"] = keywords

    year = payload.get("year", payload.get("年份"))
    if year not in (None, ""):
        try:
            result["year"] = int(year)
        except (TypeError, ValueError):
            pass

    venue = payload.get("venue", payload.get("期刊", payload.get("会议")))
    if isinstance(venue, str) and venue.strip():
        result["venue"] = venue.strip()

    doi = payload.get("doi", payload.get("DOI"))
    if isinstance(doi, str) and doi.strip():
        result["doi"] = doi.strip()
    return result


def _first_text(*values: Any) -> str:
    for value in values:
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _first_list(*values: Any) -> list[str]:
    for value in values:
        if isinstance(value, list) and value:
            return list(dict.fromkeys(str(item) for item in value if str(item).strip()))
    return []


def _first_int(*values: Any) -> int | None:
    for value in values:
        if value in (None, ""):
            continue
        try:
            return int(value)
        except (TypeError, ValueError):
            continue
    return None


def build_metadata(
    paper: PaperDocument,
    *,
    pdf_path: str | Path,
    source_name: str,
    markdown_text: str,
    sha256: str,
    overrides: JsonObject | None = None,
) -> JsonObject:
    """按优先级合并各信息源，生成精简的 metadata payload。

    空字段不写入；网络下载相关的 url / source_url / content_type 不再出现。
    """

    path = Path(pdf_path)
    overrides = overrides or {}
    sidecar = _normalise_sidecar(read_sidecar(path))
    heuristic = extract_from_markdown(markdown_text)
    embedded = extract_from_pdf(path)
    # 初次写入（markdown_text 为空）不额外读 PDF；解析完成后再补 DOI/年份。
    pdf_text = _pdf_first_pages_text(path) if markdown_text else ""

    title = _first_text(
        overrides.get("title"),
        sidecar.get("title"),
        heuristic.title,
        embedded.title,
        Path(source_name).stem,
    )
    authors = _first_list(
        overrides.get("authors"),
        sidecar.get("authors"),
        heuristic.authors,
        embedded.authors,
    )
    keywords = _first_list(
        overrides.get("keywords"),
        sidecar.get("keywords"),
        heuristic.keywords,
    )
    year = _first_int(
        overrides.get("year"),
        sidecar.get("year"),
        heuristic.year,
        _find_year(pdf_text),
    )
    venue = _first_text(overrides.get("venue"), sidecar.get("venue"), heuristic.venue)
    doi = _first_text(
        overrides.get("doi"),
        sidecar.get("doi"),
        heuristic.doi,
        _find_doi(pdf_text),
    )

    payload: JsonObject = {
        "paperId": str(paper.paperId or paper.id),
        "title": title,
    }
    if authors:
        payload["authors"] = authors
    if keywords:
        payload["keywords"] = keywords
    if year is not None:
        payload["year"] = year
    if venue:
        payload["venue"] = venue
    if doi:
        payload["doi"] = doi
    payload["source"] = "local_upload"
    payload["originalFile"] = source_name
    payload["sha256"] = sha256
    payload["processedAt"] = datetime.now().astimezone().isoformat(timespec="seconds")
    return payload


def write_metadata(doc_dir: str | Path, payload: JsonObject) -> Path:
    """写入 <doc_dir>/metadata.json。"""

    directory = Path(doc_dir)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "metadata.json"
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return path


def rewrite_markdown_header(
    markdown_path: str | Path,
    payload: JsonObject,
    *,
    page_count: int | None = None,
    parser: str = "",
) -> None:
    """用合并后的书目信息重写 paper.md 的 YAML 头，正文保持不变。

    `_read_page_count` 依赖 front matter 里的 ``page_count``，所以这里保留它；
    网络下载字段（source_url）不再写入。
    """

    path = Path(markdown_path)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return

    header = {
        "paper_id": payload.get("paperId"),
        "title": payload.get("title"),
        "authors": payload.get("authors") or [],
        "keywords": payload.get("keywords") or [],
        "year": payload.get("year"),
        "venue": payload.get("venue"),
        "doi": payload.get("doi"),
        "parser": parser,
        "page_count": page_count,
    }
    header = {key: value for key, value in header.items() if value not in (None, "", [])}
    block = "---\n" + json.dumps(header, ensure_ascii=False, indent=2) + "\n---\n\n"
    new_text, replaced = _FRONT_MATTER.subn(lambda _match: block, text, count=1)
    if not replaced:
        new_text = block + text.lstrip()
    if new_text != text:
        path.write_text(new_text, encoding="utf-8")


def sha256_file(path: str | Path) -> str:
    """流式计算文件摘要，避免把大 PDF 整个读进内存。"""

    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()
