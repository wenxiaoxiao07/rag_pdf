from __future__ import annotations

import hashlib
import json
import os
import re
import unicodedata
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .models import PaperDocument


JsonObject = dict[str, Any]

# chunk.json 的结构版本。改了切分/清洗规则就加一，旧缓存会自动重建。
# v9：在 v8 子块之上增加 parent 分组和 parent_chunk_id，子块边界保持不变。
# v10：子块改为 token 感知切分（300–600 token，硬上限 800），表格按行分组。
# v11：保守合并“短碎块 + 被误判成标题的句子续行”，保留信息而不是丢弃。
CHUNKER_VERSION = 11

# 块类型：默认检索只应使用 body；其余类型由索引/检索层按策略过滤或降权。
CHUNK_TYPES = (
    "front_matter",
    "title",
    "abstract",
    "body",
    "table",
    "figure_caption",
    "image",
    "back_matter",
)

_TOKENIZER = None
_TOKENIZER_LOADED = False
_DEFAULT_TOKENIZER = (
    "/home/user/data/2025/wen/Pre_Models/Qwen3-Embedding-0.6B"
)


def _get_tokenizer():
    """惰性加载 Qwen tokenizer；不可用时退回字符近似计数。"""

    global _TOKENIZER, _TOKENIZER_LOADED
    if _TOKENIZER_LOADED:
        return _TOKENIZER
    _TOKENIZER_LOADED = True
    path = os.environ.get("RAG_TOKENIZER_MODEL") or os.environ.get("RAG_EMBEDDING_MODEL")
    try:
        from transformers import AutoTokenizer

        _TOKENIZER = AutoTokenizer.from_pretrained(
            path or _DEFAULT_TOKENIZER,
            local_files_only=True,
        )
    except Exception:  # noqa: BLE001 - 没有 tokenizer 时用近似值继续
        _TOKENIZER = None
    return _TOKENIZER


def count_tokens(text: str) -> int:
    """用 Qwen tokenizer 计数；不可用时按“英文词 + CJK 字符”近似。"""

    tokenizer = _get_tokenizer()
    if tokenizer is not None:
        return len(tokenizer(str(text or ""), add_special_tokens=False)["input_ids"])
    return len(re.findall(r"[A-Za-z0-9_]+|[^\sA-Za-z0-9_]", str(text or "")))


def count_headings(markdown: str) -> int:
    """统计真正的 Markdown 标题行，跳过代码围栏里的 # 注释。"""

    count = 0
    in_fence = False
    for line in markdown.splitlines():
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if not in_fence and re.match(r"^#{1,6}\s+\S", stripped):
            count += 1
    return count


@dataclass(slots=True)
class TextChunk:
    """保存一个供阅读和向量化使用的正文片段。

    中文注释：chunk_id 会写进 LLM 提示词，模型提取结论时必须带上它，例如
    “方法使用对比学习[paper_001:p0003]”。previous_chunk_id 和 next_chunk_id
    让后续节点能知道相邻片段是谁。
    """

    chunk_id: str
    paperId: str
    chunk_index: int
    content: str
    page_start: int | None = None
    page_end: int | None = None
    section: str = ""
    previous_chunk_id: str | None = None
    next_chunk_id: str | None = None
    parent_chunk_id: str | None = None
    metadata: JsonObject = field(default_factory=dict)

    def to_dict(self) -> JsonObject:
        """把切片转成可以写入 chunk.json 的普通字典。"""

        return {
            "chunkId": self.chunk_id,
            "paperId": self.paperId,
            "chunk_index": self.chunk_index,
            "content": self.content,
            "page_start": self.page_start,
            "page_end": self.page_end,
            "section": self.section,
            "previous_chunk_id": self.previous_chunk_id,
            "next_chunk_id": self.next_chunk_id,
            "parent_chunk_id": self.parent_chunk_id,
            "metadata": dict(self.metadata),
        }


@dataclass(slots=True)
class ParentChunk:
    """一个父块：同一章节内多个子块的完整上下文。

    父块不进入向量索引，只在检索命中子块后作为上下文返回。这样既保留子块
    的检索精度，又避免答案只看到半段内容。
    """

    parent_id: str
    paperId: str
    parent_index: int
    content: str
    child_ids: list[str]
    page_start: int | None = None
    page_end: int | None = None
    section: str = ""
    metadata: JsonObject = field(default_factory=dict)

    def to_dict(self) -> JsonObject:
        return {
            "parentId": self.parent_id,
            "paperId": self.paperId,
            "parent_index": self.parent_index,
            "content": self.content,
            "child_ids": list(self.child_ids),
            "page_start": self.page_start,
            "page_end": self.page_end,
            "section": self.section,
            "metadata": dict(self.metadata),
        }


@dataclass(slots=True)
class ChunkBuildResult:
    """保存分块结果和 chunk.json 的位置。"""

    chunks_path: Path
    chunks: list[TextChunk]
    parents: list[ParentChunk] = field(default_factory=list)


class BaseChunker(ABC):
    """正文分块基类。

    中文注释：不同切分方式只需要实现 chunk()。阅读节点不用关心它按页、按章节
    还是按其它规则切。
    """

    name = "base"

    @abstractmethod
    def chunk(self, paper: PaperDocument, markdown: str) -> list[TextChunk]:
        """把 Markdown 正文切成较小片段。"""


class PageChunker(BaseChunker):
    """按 PDF 页码 + Markdown 标题层级切分正文。

    页码保证引用可定位；标题层级保证每个块知道自己属于哪一节；页内按长度切
    时优先在段落/句子边界断开，最后再把过短的碎片合并。
    """

    name = "page"
    # 保留字符常量作为 tokenizer 不可用时的兜底。
    max_chunk_characters = 1200
    min_chunk_characters = 200
    # v10 token 目标：子块 300–600，合并上限 800；父块 800–1200。
    min_chunk_tokens = 300
    max_chunk_tokens = 600
    # 合并只允许到 600，避免把 500+400 的相邻块并成 900 token 的大块。
    merge_max_tokens = 600
    hard_max_tokens = 800
    parent_max_tokens = 1200
    # 父块只用于回填上下文，不参与 embedding；上限刻意比子块大。
    parent_max_characters = 3200
    # 默认不加 overlap；父块回填已经覆盖大量边界场景。
    overlap_tokens = int(os.environ.get("RAG_CHUNK_OVERLAP_TOKENS", "0"))

    def chunk(self, paper: PaperDocument, markdown: str) -> list[TextChunk]:
        """按 `<!-- page: N -->` 标记切分正文，并维护跨页的标题栈。"""

        paper_id = str(paper.paperId or paper.id)
        parts = _split_by_page_marker(markdown)
        if not parts:
            parts = [{"page": None, "content": _remove_front_matter(markdown)}]

        chunks: list[TextChunk] = []
        heading_stack: list[tuple[int, str]] = []
        for part in parts:
            content = str(part.get("content") or "").strip()
            if not content:
                continue
            page = part.get("page")
            page_number = int(page) if isinstance(page, int) else None

            for section_stack, block in _section_blocks(content, heading_stack):
                block = block.strip()
                if not block:
                    continue
                nearest = section_stack[-1][1] if section_stack else ""
                section_path = " > ".join(title for _, title in section_stack)
                section = nearest or (f"page_{page_number}" if page_number is not None else "正文")
                section_level = section_stack[-1][0] if section_stack else 0
                for segment in _split_content_by_tokens(
                    block,
                    max_tokens=self.max_chunk_tokens,
                    token_counter=count_tokens,
                    overlap_tokens=self.overlap_tokens,
                ):
                    chunks.append(
                        TextChunk(
                            chunk_id="",
                            paperId=paper_id,
                            chunk_index=len(chunks),
                            content=segment,
                            page_start=page_number,
                            page_end=page_number,
                            section=section,
                            metadata={
                                "chunker": self.name,
                                "chunker_version": CHUNKER_VERSION,
                                "section_path": section_path,
                                "section_level": section_level,
                            },
                        )
                    )

        chunks = _merge_small_chunks(
            chunks,
            min_characters=self.min_chunk_characters,
            max_characters=self.max_chunk_characters,
            min_tokens=self.min_chunk_tokens,
            max_tokens=self.merge_max_tokens,
            token_counter=count_tokens,
        )
        # 先按原始内容打标签，再清理混入的图片占位/重复标题/前置行；
        # 这样“标题+摘要+收稿日期”这类混合块仍能保留正确的主类型。
        _apply_chunk_types(chunks, paper)
        _clean_chunk_content(chunks)
        _renumber_chunks(chunks, paper_id)
        _attach_neighbors(chunks)
        return chunks


_CODE_COMMENT_PREFIXES = (
    "cd ",
    "ls ",
    "cat ",
    "echo ",
    "find ",
    "docker ",
    "sudo ",
    "grep ",
    "curl ",
    "wget ",
    "while ",
    "if ",
    "for ",
    "export ",
    "python ",
    "sh ",
    "bash ",
    "apt ",
    "chmod ",
    "chown ",
    "mount ",
    "ssh ",
    "tar ",
    "uname ",
    "env ",
)


def _looks_like_code_comment(title: str) -> bool:
    """Docling 偶尔把代码块里的 `# 注释` 导出成标题，这里做保守过滤。"""

    lowered = title.lower()
    if any(lowered.startswith(prefix) for prefix in _CODE_COMMENT_PREFIXES):
        return True
    if any(token in title for token in ("$ ", " && ", " | ", "${", "#!/", ">>", "<<")):
        return True
    if len(title) > 100:
        return True
    symbols = sum(
        1
        for char in title
        if not char.isalnum() and not char.isspace() and char not in "_-.,:;'\"()[]/"
    )
    return symbols > 12


def _heading_level(title: str, markdown_level: int) -> int:
    """优先用章节编号推断层级，没有编号时退回 Markdown 层级。

    Docling 经常把论文标题和所有章节都输出成 `##`，只看 Markdown 层级会把
    “3 Methodology”和“3.1 小节”压成同一层；用编号就能还原真实的层级关系。
    """

    numbered = re.match(r"^(\d+(?:\.\d+)*)\s+\S", title)
    if numbered:
        return numbered.group(1).count(".") + 1
    return max(1, markdown_level - 1)


def _parse_heading(line: str) -> tuple[int, str] | None:
    """解析 Markdown 标题行，返回 (层级, 标题)；不是标题返回 None。"""

    match = re.match(r"^(#{1,6})\s+(.+?)\s*$", line)
    if not match:
        return None
    title = match.group(2).strip().strip("#").strip()
    if not title or len(title) > 160 or _looks_like_code_comment(title):
        return None
    return _heading_level(title, len(match.group(1))), title


def _section_blocks(
    content: str,
    heading_stack: list[tuple[int, str]],
) -> list[tuple[list[tuple[int, str]], str]]:
    """把一页正文按标题切成块，并维护跨页的标题栈。

    `heading_stack` 会被就地更新；返回值保存每块开始时的栈快照，供 section /
    section_path 使用。代码围栏内的 `#` 行按正文处理，不当标题。
    """

    blocks: list[tuple[list[tuple[int, str]], str]] = []
    buffer: list[str] = []
    has_body_text = False
    current_stack = list(heading_stack)
    in_fence = False

    for line in content.splitlines():
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            buffer.append(line)
            has_body_text = True
            continue
        heading = None if in_fence else _parse_heading(stripped)
        if heading is None:
            buffer.append(line)
            if stripped:
                has_body_text = True
            continue

        # 标题前面只有标题行（例如 “## 3 方法” 后直接跟 “## 3.1 小节”）时，
        # 把父标题一起带到下一块，避免生成只有一行标题的碎片。
        if has_body_text and any(part.strip() for part in buffer):
            blocks.append((current_stack, "\n".join(buffer).strip()))
            buffer = []

        level, title = heading
        while heading_stack and heading_stack[-1][0] >= level:
            heading_stack.pop()
        heading_stack.append((level, title))
        current_stack = list(heading_stack)
        buffer.append(line)
        has_body_text = False

    # 页尾只有标题时也先保留，下一块同章节时会被 _merge_small_chunks 合并。
    if any(part.strip() for part in buffer):
        blocks.append((current_stack, "\n".join(buffer).strip()))
    return blocks


def _is_heading_only(content: str) -> bool:
    """判断一块内容是否只有标题行（没有正文）。"""

    lines = [line.strip() for line in content.splitlines() if line.strip()]
    return bool(lines) and all(line.startswith("#") for line in lines)


_SENTENCE_END = tuple("。！？.!?；;：:，,、）)]】")


def _ends_incomplete_sentence(content: str) -> bool:
    """判断块尾是否没有句末标点/右括号，像被截断的半句话。"""

    text = str(content or "").rstrip()
    return bool(text) and text[-1] not in _SENTENCE_END


def _false_heading_line(content: str) -> str:
    """返回“看起来像句子而不是标题”的首行标题。

    典型例子：Docling 把 `其采用多轮反馈式方法应对 LLMs 的动态拦截。`
    误判成 Markdown 标题。真实章节标题通常不以句号/逗号结尾。
    """

    lines = [line.strip() for line in str(content or "").splitlines() if line.strip()]
    if not lines:
        return ""
    match = re.match(r"^#{1,6}\s+(.+?)\s*$", lines[0])
    if not match:
        return ""
    title = match.group(1).strip().strip("#").strip()
    if len(title) < 6:
        return ""
    if re.match(r"^\d+(?:\.\d+)*\s+\S", title):
        return ""
    if title.endswith(("。", "！", "？", "，", ",", "；", ";", "：", ":")):
        return title
    return ""


def _strip_false_heading(content: str) -> str:
    """去掉块首被误判成标题的句子行。"""

    lines = str(content or "").splitlines()
    for index, line in enumerate(lines):
        if not line.strip():
            continue
        if re.match(r"^#{1,6}\s+\S", line.strip()):
            return _collapse_blank_lines("\n".join(lines[index + 1 :])).strip()
        return str(content or "").strip()
    return str(content or "").strip()


def _merge_small_chunks(
    chunks: list[TextChunk],
    *,
    min_characters: int,
    max_characters: int,
    min_tokens: int = 0,
    max_tokens: int = 0,
    token_counter=None,
) -> list[TextChunk]:
    """合并同一章节内过短的相邻块。

    v10 传 token_counter 时按 token 判断；否则保持旧的字符逻辑，方便单测。
    """

    use_tokens = token_counter is not None and max_tokens > 0
    min_size = min_tokens if use_tokens else min_characters
    max_size = max_tokens if use_tokens else max_characters

    def size(text: str) -> int:
        return token_counter(text) if use_tokens else len(text)

    merged: list[TextChunk] = []
    for chunk in chunks:
        if merged:
            previous = merged[-1]
            combined = previous.content.rstrip() + "\n\n" + chunk.content.lstrip()
            combined_size = size(combined)
            # 页尾只有标题、正文在下一页：即使章节不同，也把标题并进下一块。
            if (
                _is_heading_only(previous.content)
                and size(previous.content) < min_size
                and combined_size <= max_size
            ):
                previous.content = combined
                previous.section = chunk.section
                previous.metadata["section_path"] = chunk.metadata.get(
                    "section_path", previous.metadata.get("section_path", "")
                )
                previous.metadata["section_level"] = chunk.metadata.get(
                    "section_level", previous.metadata.get("section_level", 0)
                )
                if chunk.page_end is not None:
                    previous.page_end = chunk.page_end
                continue

            # Docling 偶尔把句子续行误判成标题，导致上一块只剩半句话。
            # 只合并“短 + 句尾未结束 + 下一页标题像句子”的相邻块，避免过度合并。
            if (
                size(previous.content) < min_size
                and _ends_incomplete_sentence(previous.content)
                and previous.page_start == chunk.page_start
                and not _TABLE_LINE.search(previous.content)
                and not _TABLE_LINE.search(chunk.content)
                and _false_heading_line(chunk.content)
                and combined_size <= max_size
            ):
                previous.content = (
                    previous.content.rstrip()
                    + "\n\n"
                    + _strip_false_heading(chunk.content)
                )
                if chunk.page_end is not None:
                    previous.page_end = chunk.page_end
                continue

            same_section = (
                previous.section == chunk.section
                and previous.metadata.get("section_path") == chunk.metadata.get("section_path")
            )
            if (
                same_section
                and (size(previous.content) < min_size or size(chunk.content) < min_size)
                and combined_size <= max_size
            ):
                previous.content = combined
                if chunk.page_end is not None:
                    previous.page_end = chunk.page_end
                continue
        merged.append(chunk)
    return merged


def _renumber_chunks(chunks: list[TextChunk], paper_id: str) -> None:
    """合并后重新生成唯一 chunkId，并保持页码前缀可读。"""

    page_counts: dict[int, int] = {}
    for chunk in chunks:
        if chunk.page_start is not None:
            page_counts[chunk.page_start] = page_counts.get(chunk.page_start, 0) + 1

    seen: dict[int, int] = {}
    for index, chunk in enumerate(chunks):
        chunk.chunk_index = index
        page = chunk.page_start
        if page is None:
            chunk.chunk_id = f"{paper_id}:c{index:04d}"
        elif page_counts.get(page, 0) <= 1:
            chunk.chunk_id = f"{paper_id}:p{page:04d}"
        else:
            seen[page] = seen.get(page, 0) + 1
            chunk.chunk_id = f"{paper_id}:p{page:04d}:s{seen[page]:04d}"


def build_chunks_file(
    paper: PaperDocument,
    *,
    markdown_path: Path,
    chunks_path: Path | None = None,
    chunker: BaseChunker | None = None,
) -> ChunkBuildResult:
    """读取 Markdown，清理非正文内容后切分，并写入 chunk.json。

    中文注释：这个文件是 RAG 索引的唯一输入；chunkId 会随索引写入
    chunks.jsonl，并在答案引用中保持稳定。
    """

    output_path = chunks_path or markdown_path.parent / "chunk.json"
    markdown = markdown_path.read_text(encoding="utf-8")
    markdown_sha256 = hashlib.sha256(markdown.encode("utf-8")).hexdigest()

    cached_payload = _load_chunks_payload(output_path)
    if _cache_is_valid(cached_payload, markdown_sha256):
        return ChunkBuildResult(
            chunks_path=output_path,
            chunks=_chunks_from_payload(cached_payload),
            parents=_parents_from_payload(cached_payload),
        )

    resolved_chunker = chunker or PageChunker()
    # 中文注释：PDF 转换出的 Markdown 往往混有每页重复的页眉、页脚、摘要和参考文献。
    # 这些内容会干扰模型判断，所以切分前先只留下论文正文。
    body_markdown = preprocess_markdown_body(markdown)
    chunks = resolved_chunker.chunk(paper, body_markdown)
    paper_id = str(paper.paperId or paper.id)
    parents = _build_parents(
        chunks,
        paper_id,
        max_tokens=PageChunker.parent_max_tokens,
        token_counter=count_tokens,
    )
    payload: JsonObject = {
        "paperId": paper_id,
        "chunker": resolved_chunker.name,
        "chunker_version": CHUNKER_VERSION,
        "markdown_sha256": markdown_sha256,
        "chunks": [chunk.to_dict() for chunk in chunks],
        "parents": [parent.to_dict() for parent in parents],
    }
    paper_summary = _paper_summary(paper)
    if paper_summary:
        payload["paper"] = paper_summary
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return ChunkBuildResult(chunks_path=output_path, chunks=chunks, parents=parents)


def _load_chunks_payload(chunks_path: Path) -> JsonObject | None:
    """读取 chunk.json 的完整 payload，缓存校验需要版本和源文件摘要。"""

    try:
        payload = json.loads(chunks_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _cache_is_valid(payload: JsonObject | None, markdown_sha256: str) -> bool:
    """只有版本、源 Markdown 摘要和块长度都对得上才复用缓存。"""

    if not payload:
        return False
    if payload.get("chunker_version") != CHUNKER_VERSION:
        return False
    if payload.get("markdown_sha256") != markdown_sha256:
        return False
    raw_chunks = payload.get("chunks")
    if not isinstance(raw_chunks, list) or not raw_chunks:
        return False
    if not isinstance(payload.get("parents"), list):
        return False

    def _valid(item: object) -> bool:
        if not isinstance(item, dict):
            return False
        content = str(item.get("content") or "")
        metadata = item.get("metadata") or {}
        # 纯图片块清理后内容为空；它是索引层要排除的审计块，不算非法缓存。
        if metadata.get("chunk_type") == "image" and not content:
            return True
        if not content:
            return False
        limit = (
            PageChunker.hard_max_tokens * 2
            if metadata.get("chunk_type") == "table"
            else PageChunker.hard_max_tokens
        )
        return count_tokens(content) <= limit

    return all(_valid(item) for item in raw_chunks)


def _paper_summary(paper: PaperDocument) -> JsonObject:
    """把论文级书目信息放进 chunk.json 顶层，检索结果展示时不用再查 metadata。"""

    summary: JsonObject = {
        "title": paper.title,
        "authors": list(paper.authors),
        "keywords": list(paper.keywords),
        "year": paper.year,
        "venue": paper.venue,
        "doi": paper.doi,
    }
    return {key: value for key, value in summary.items() if value not in (None, "", [])}


def _split_long_content(content: str, max_characters: int) -> list[str]:
    """把过长的一页切成较小片段。

    优先在段落边界（空行）断开，找不到才硬切。硬切容易把一句话劈成两半，
    检索命中的片段会从半句开始，模型读到的上下文也就断了。
    """

    segments: list[str] = []
    start = 0
    total = len(content)
    while start < total:
        end = min(start + max_characters, total)
        if end < total:
            boundary = content.rfind("\n\n", start + max_characters // 2, end)
            if boundary == -1:
                # 中文 PDF 经常没有空行，退一步在句末标点断开，避免把一句话劈开。
                for separator in ("。", "！", "？", ". ", "；", "; "):
                    boundary = content.rfind(separator, start + max_characters // 2, end)
                    if boundary != -1:
                        boundary += len(separator)
                        break
            if boundary != -1:
                end = boundary
        segment = content[start:end].strip()
        if segment:
            segments.append(segment)
        start = end
    return segments


def _find_table_region(content: str) -> tuple[int, int] | None:
    """返回 Markdown 表格起止行号；没有至少 3 行管道时返回 None。"""

    lines = content.splitlines()
    start = next(
        (index for index, line in enumerate(lines) if line.lstrip().startswith("|")),
        None,
    )
    if start is None:
        return None
    end = start
    while end < len(lines) and lines[end].lstrip().startswith("|"):
        end += 1
    return (start, end) if end - start >= 3 else None


_TABLE_CAPTION_LINE = re.compile(
    r"^\s*(?:表|table)\s*[0-9０-９一二三四五六七八九十]",
    re.I,
)


def _split_table_text(
    text: str,
    *,
    max_tokens: int,
    token_counter,
) -> list[str]:
    """把表格按行分组，并在每组重复表标题和表头。"""

    text = text.strip()
    if not text:
        return []
    if token_counter(text) <= max_tokens:
        return [text]
    lines = text.splitlines()
    table_start = next(
        (index for index, line in enumerate(lines) if line.lstrip().startswith("|")),
        None,
    )
    if table_start is None:
        return [text]
    caption = "\n".join(lines[:table_start]).strip()
    table_lines = lines[table_start:]
    if len(table_lines) < 3:
        return [text]
    prefix = "\n".join(part for part in (caption, "\n".join(table_lines[:2])) if part)
    rows = table_lines[2:]
    if not rows:
        return [text]

    chunks: list[str] = []
    current_rows: list[str] = []
    for row in rows:
        candidate_rows = current_rows + [row]
        candidate = prefix + "\n" + "\n".join(candidate_rows)
        if current_rows and token_counter(candidate) > max_tokens:
            chunks.append((prefix + "\n" + "\n".join(current_rows)).strip())
            current_rows = [row]
        else:
            current_rows = candidate_rows
    if current_rows:
        chunks.append((prefix + "\n" + "\n".join(current_rows)).strip())
    return [chunk for chunk in chunks if chunk]


def _split_text_by_tokens(
    text: str,
    *,
    max_tokens: int,
    token_counter,
    overlap_tokens: int = 0,
) -> list[str]:
    """不含表格的普通文本：semchunk 优先，失败退回字符切分。"""

    text = text.strip()
    if not text:
        return []
    if token_counter(text) <= max_tokens:
        return [text]
    try:
        import semchunk

        chunks = semchunk.chunk(
            text,
            chunk_size=max_tokens,
            token_counter=token_counter,
            overlap=overlap_tokens or None,
            memoize=False,
        )
        cleaned = [str(chunk).strip() for chunk in chunks if str(chunk).strip()]
        if cleaned:
            return cleaned
    except Exception:  # noqa: BLE001 - semchunk 不可用时退回字符切分
        pass
    return _split_long_content(text, max_characters=max_tokens * 4)


def _split_content_by_tokens(
    content: str,
    *,
    max_tokens: int,
    token_counter,
    overlap_tokens: int = 0,
) -> list[str]:
    """按 token 上限切分；表格单独按行分组，避免 semchunk 产生重叠块。"""

    text = str(content or "").strip()
    if not text:
        return []
    region = _find_table_region(text)
    if region is None:
        return _split_text_by_tokens(
            text,
            max_tokens=max_tokens,
            token_counter=token_counter,
            overlap_tokens=overlap_tokens,
        )

    lines = text.splitlines()
    start, end = region
    # 把紧贴表格的“表 1 …”标题一起带进表格块，避免表头失去语义。
    look = start - 1
    while look >= 0 and not lines[look].strip():
        look -= 1
    if look >= 0 and _TABLE_CAPTION_LINE.match(lines[look]):
        start = look
    before = "\n".join(lines[:start]).strip()
    table = "\n".join(lines[start:end]).strip()
    after = "\n".join(lines[end:]).strip()
    chunks: list[str] = []
    chunks.extend(
        _split_text_by_tokens(
            before,
            max_tokens=max_tokens,
            token_counter=token_counter,
            overlap_tokens=overlap_tokens,
        )
    )
    chunks.extend(_split_table_text(table, max_tokens=max_tokens, token_counter=token_counter))
    chunks.extend(
        _split_text_by_tokens(
            after,
            max_tokens=max_tokens,
            token_counter=token_counter,
            overlap_tokens=overlap_tokens,
        )
    )
    return [chunk for chunk in chunks if chunk]


def load_chunks_file(chunks_path: Path) -> list[TextChunk]:
    """读取已有 chunk.json。

    中文注释：缓存命中时直接复用，避免同一篇论文反复切分，也避免 chunk_id 在
    不同运行里发生变化。
    """

    payload = _load_chunks_payload(chunks_path)
    return _chunks_from_payload(payload) if payload is not None else []


def load_parents_file(chunks_path: Path) -> list[dict[str, Any]]:
    """读取已有 chunk.json 里的 parents 数组；旧缓存没有时返回空列表。"""

    payload = _load_chunks_payload(chunks_path)
    if not payload or not isinstance(payload.get("parents"), list):
        return []
    return [dict(item) for item in payload["parents"] if isinstance(item, dict)]


def _parents_from_payload(payload: JsonObject) -> list[ParentChunk]:
    """把 chunk.json 的 parents 数组还原成 ParentChunk 列表。"""

    raw_parents = payload.get("parents")
    if not isinstance(raw_parents, list):
        return []
    parents: list[ParentChunk] = []
    for item in raw_parents:
        if not isinstance(item, dict):
            continue
        parent_id = str(item.get("parentId") or item.get("parent_chunk_id") or "").strip()
        content = str(item.get("content") or "").strip()
        if not parent_id or not content:
            continue
        parents.append(
            ParentChunk(
                parent_id=parent_id,
                paperId=str(item.get("paperId") or ""),
                parent_index=int(item.get("parent_index") or len(parents)),
                content=content,
                child_ids=[str(child) for child in item.get("child_ids") or []],
                page_start=_optional_int(item.get("page_start")),
                page_end=_optional_int(item.get("page_end")),
                section=str(item.get("section") or ""),
                metadata=dict(item.get("metadata") or {}),
            )
        )
    return parents


def _chunks_from_payload(payload: JsonObject) -> list[TextChunk]:
    """把 chunk.json 的 payload 还原成 TextChunk 列表。"""

    raw_chunks = payload.get("chunks")
    if not isinstance(raw_chunks, list):
        return []
    chunks: list[TextChunk] = []
    for item in raw_chunks:
        if not isinstance(item, dict):
            continue
        content = str(item.get("content") or "").strip()
        chunk_id = str(item.get("chunkId") or "").strip()
        if not content or not chunk_id:
            continue
        chunks.append(
            TextChunk(
                chunk_id=chunk_id,
                paperId=str(item.get("paperId") or item.get("paper_id") or ""),
                chunk_index=int(item.get("chunk_index") or len(chunks)),
                content=content,
                page_start=_optional_int(item.get("page_start")),
                page_end=_optional_int(item.get("page_end")),
                section=str(item.get("section") or ""),
                previous_chunk_id=_optional_text(item.get("previous_chunk_id")),
                next_chunk_id=_optional_text(item.get("next_chunk_id")),
                parent_chunk_id=_optional_text(item.get("parent_chunk_id")),
                metadata=dict(item.get("metadata") or {}),
            )
        )
    return chunks


def preprocess_markdown_body(markdown: str) -> str:
    """删除页眉页脚、摘要、参考文献和文末声明，只保留用于精读的正文。"""

    pages = _split_by_page_marker(markdown)
    if pages:
        # 中文注释：同一段文字反复出现在多页首尾时，通常就是页眉或页脚。
        # 先按页去掉这些重复文字，再拼回页码标记，后面的切分仍能保留页码信息。
        page_contents = _remove_repeated_page_margins([str(page.get("content") or "") for page in pages])
        body = "\n\n".join(
            f"<!-- page: {page['page']} -->\n{content.strip()}"
            for page, content in zip(pages, page_contents, strict=True)
            if content.strip()
        )
    else:
        body = _remove_front_matter(markdown)
    body = _remove_abstract_and_references(body)
    body = _remove_back_matter(body)
    body = _drop_noise_paragraphs(body)
    return body.strip()


def _remove_repeated_page_margins(page_contents: list[str]) -> list[str]:
    """识别多页中重复出现的首尾文字，并将它们从对应页面删除。"""

    if len(page_contents) < 2:
        return page_contents

    header_pages: dict[str, set[int]] = {}
    footer_pages: dict[str, set[int]] = {}
    for page_index, content in enumerate(page_contents):
        lines = _meaningful_lines(content)
        if not lines:
            continue
        header_key = _page_margin_key(lines[0])
        footer_key = _page_margin_key(lines[-1])
        if header_key:
            header_pages.setdefault(header_key, set()).add(page_index)
        if footer_key:
            footer_pages.setdefault(footer_key, set()).add(page_index)

    # 中文注释：至少出现在两页、且覆盖半数页面的首尾文字才删除，避免误删正文标题。
    minimum_pages = max(2, (len(page_contents) + 1) // 2)
    repeated_headers = {key for key, pages in header_pages.items() if len(pages) >= minimum_pages}
    repeated_footers = {key for key, pages in footer_pages.items() if len(pages) >= minimum_pages}
    cleaned_pages: list[str] = []
    for content in page_contents:
        lines = content.splitlines()
        meaningful_indexes = [index for index, line in enumerate(lines) if line.strip()]
        if meaningful_indexes and _page_margin_key(lines[meaningful_indexes[0]]) in repeated_headers:
            lines[meaningful_indexes[0]] = ""
        if meaningful_indexes and _page_margin_key(lines[meaningful_indexes[-1]]) in repeated_footers:
            lines[meaningful_indexes[-1]] = ""
        cleaned_pages.append("\n".join(lines).strip())
    return cleaned_pages


def _meaningful_lines(content: str) -> list[str]:
    """返回页面中非空的文字行，供页眉页脚判断使用。"""

    return [line.strip() for line in content.splitlines() if line.strip()]


def _page_margin_key(line: str) -> str:
    """把页码中的数字统一替换，识别“第 1 页”和“第 2 页”这类重复页脚。

    纯数字/罗马数字页码也要识别，否则 pypdf 版本的中文论文会把 01、07 留在
    正文里。
    """

    stripped = line.strip()
    if re.fullmatch(r"\d{1,4}", stripped) or re.fullmatch(r"[ivxlcdm]{1,6}", stripped, re.I):
        return "<page-number>"
    normalized = re.sub(r"\d+", "#", stripped.lower())
    normalized = re.sub(r"\s+", "", normalized)
    return normalized if 3 <= len(normalized) <= 160 else ""


def _remove_abstract_and_references(markdown: str) -> str:
    """删除摘要到引言之间的内容，并删除参考文献及其后的内容。"""

    lines = markdown.splitlines()
    reference_index = next((index for index, line in enumerate(lines) if _is_references_heading(line)), len(lines))
    body_lines = lines[:reference_index]
    abstract_index = next((index for index, line in enumerate(body_lines) if _is_abstract_heading(line)), None)
    if abstract_index is None:
        return "\n".join(body_lines)

    # 中文注释：只有找到引言这类正文起点才删除摘要，避免解析异常时误删后续正文。
    body_start = next(
        (index for index in range(abstract_index + 1, len(body_lines)) if _is_body_start_heading(body_lines[index])),
        None,
    )
    if body_start is None:
        return "\n".join(body_lines)
    return "\n".join(body_lines[:abstract_index] + body_lines[body_start:])


def _remove_back_matter(markdown: str) -> str:
    """从文末声明标题处截断。

    只从后半篇开始找，避免把首页的“基金项目”之类误当成文末声明。
    """

    lines = markdown.splitlines()
    total = len(lines)
    if total < 10:
        return markdown
    for index, line in enumerate(lines):
        if index < total * 0.5:
            continue
        if _is_back_matter_heading(line):
            return "\n".join(lines[:index])
    return markdown


_NOISE_PREFIXES = (
    "open access",
    "this article is licensed under",
    "creative commons",
    "publisher's note",
    "publishers note",
    "springer nature remains neutral",
    "© the author",
    "copyright",
    "communicated by:",
    "this article belongs to the topical collection",
    "received:",
    "accepted:",
    "published online:",
    "conflict of interest",
    "ethical approval",
    "informed consent",
    "clinical trial number",
)


def _drop_noise_paragraphs(markdown: str) -> str:
    """去掉版权、许可证、伦理声明等独立段落；页码标记保留。"""

    blocks = re.split(r"\n{2,}", markdown)
    kept: list[str] = []
    for block in blocks:
        stripped = block.strip()
        if not stripped:
            continue
        lowered = stripped.lower().replace("’", "'")
        if any(lowered.startswith(prefix) for prefix in _NOISE_PREFIXES):
            continue
        kept.append(stripped)
    return "\n\n".join(kept)


def _normalise_label(line: str) -> str:
    """把标题归一化成可比较的标签。

    去掉 Markdown #、章节编号、空白（含全角空格）和标点，这样
    “参 考 文 献”“参考文献：”“References:”都会变成同一个标签。
    """

    text = re.sub(r"^\s*#{1,6}\s*", "", line.strip())
    # 编号必须是一个独立 token：数字后可直接跟标题，罗马数字必须跟标点或空格。
    # 否则 "Declarations" 的 D、"Introduction" 的 I 会被当成罗马数字剥掉。
    text = re.sub(
        r"^\s*(?:\d+(?:\.\d+)*\s*[.)、]?\s*|[ivxlcdm]+\s*[.)、]\s*|[ivxlcdm]+\s+)(?=\S)",
        "",
        text,
        flags=re.I,
    )
    text = re.sub(r"[\s　:：.。;；,，、!！?？\-—_()（）'’\"“”]+", "", text)
    return text.lower()


_ABSTRACT_LABELS = {"abstract", "摘要", "提要", "内容提要"}
# 保持原有策略：只有明确出现 Introduction/引言 时才删除摘要，
# 不把“概述/前言/绪论”也算进来，避免改变现有文档的产出内容。
_BODY_START_LABELS = {"introduction", "引言"}
_REFERENCE_LABELS = {
    "references",
    "reference",
    "referencecited",
    "referencescited",
    "referencelist",
    "bibliography",
    "参考文献",
    "参考资料",
}
_BACK_MATTER_LABELS = {
    "declarations",
    "declaration",
    "acknowledgements",
    "acknowledgments",
    "authorcontributions",
    "funding",
    "dataavailability",
    "competinginterests",
    "conflictofinterest",
    "ethicalapproval",
    "ethicsapproval",
    "informedconsent",
    "clinicaltrialnumber",
    "publishersnote",
    "openaccess",
    "致谢",
    "作者贡献",
    "基金项目",
    "利益冲突",
    "数据可用性",
    "伦理声明",
}


def _is_abstract_heading(line: str) -> bool:
    """判断一行是否是摘要标题，兼容空格、冒号等写法。"""

    return _normalise_label(line) in _ABSTRACT_LABELS


def _is_body_start_heading(line: str) -> bool:
    """判断一行是否标志着摘要结束后的正文开始。"""

    return _normalise_label(line) in _BODY_START_LABELS


def _is_references_heading(line: str) -> bool:
    """判断一行是否是参考文献标题，命中后该行及后续内容都不参与精读。"""

    label = _normalise_label(line)
    if label in _REFERENCE_LABELS:
        return True
    return label.startswith("references") and len(label) <= 24


def _is_back_matter_heading(line: str) -> bool:
    """判断一行是否是文末声明类标题（伦理、利益冲突、致谢等）。"""

    return _normalise_label(line) in _BACK_MATTER_LABELS


# ---- chunk 类型标注 ----
# 目标：先给每个块打标签，不改切分边界，也不在第一步改变检索行为。
# 索引/检索层后续可以按 chunk_type 过滤 front_matter/back_matter/image。

_FRONT_MATTER_PATTERN = re.compile(
    r"(?m)^\s*(?:#{1,6}\s*)?(?:"
    r"中图分类号|文献标志码|文章编号|中文引用格式|英文引用格式|引用格式|"
    r"收稿日期|收稿时间|修改时间|采用时间|基金项目|作者简介|通信作者|"
    r"DOI\s*[:：]|doi\s*[:：]"
    r")",
    re.I,
)
_JOURNAL_PATTERN = re.compile(
    r"学\s*报|JOURNAL\s+OF|USENIX|ADVANCED\s+COMPUTING\s+SYSTEMS\s+ASSOCIATION|"
    r"Proceedings|Symposium|Conference\s+on",
    re.I,
)
_ABSTRACT_START_PATTERN = re.compile(
    r"^\s*#{0,6}\s*(?:摘\s*要|abstract)\s*[:：]",
    re.I,
)
_BACK_MATTER_START_PATTERN = re.compile(
    r"^\s*#{0,6}\s*(?:"
    r"references?|bibliography|acknowledg(?:e)?ments?|author\s+contributions?|"
    r"funding|declarations?|data\s+availability|conflict\s+of\s+interest"
    r")",
    re.I,
)
_TABLE_LINE = re.compile(r"(?m)^\s*\|")
_IMAGE_PLACEHOLDER = re.compile(r"<!--\s*image\s*-->", re.I)
_TEXT_PATTERN = re.compile(r"[A-Za-z一-鿿]")
_FIGURE_CAPTION_PATTERN = re.compile(
    r"^(?:#{1,6}\s*)?(?:fig(?:ure)?\.?|图)\s*[0-9０-９一二三四五六七八九十]+",
    re.I,
)
_AFFILIATION_PATTERN = re.compile(
    r"大学|学院|研究所|研究院|中心|有限公司|university|institute|college|school|center|"
    r"@|e-?mail",
    re.I,
)
_NUMBERED_HEADING = re.compile(r"^#{1,6}\s*\d+(?:\.\d+)*\s+\S")
_PAPER_LEVEL_LABELS = _ABSTRACT_LABELS | _BODY_START_LABELS | _BACK_MATTER_LABELS | {
    "keywords",
    "关键词",
}


def _normalise_for_match(value: Any) -> str:
    """NFKC + 去空白 + casefold，用于标题/章节标签比较。"""

    text = unicodedata.normalize("NFKC", str(value or "")).casefold()
    return re.sub(r"\s+", "", text)


def _nfkc_casefold(value: Any) -> str:
    """NFKC + casefold，但保留空白，用于正则匹配全角字符。"""

    return unicodedata.normalize("NFKC", str(value or "")).casefold()


def _looks_like_title_block(
    text: str,
    section: str,
    paper_title: str,
    page: int | None,
) -> bool:
    """判断首页块是否主要是论文标题/作者块。"""

    if page != 1:
        return False
    first_line = next((line.strip() for line in text.splitlines() if line.strip()), "")
    # 中图分类号/引用格式/期刊页眉经常也包含论文标题，必须先排除，
    # 否则“标题命中”会把它们误当成 title 块。
    if first_line:
        first_norm = _nfkc_casefold(first_line)
        if _FRONT_MATTER_PATTERN.search(first_norm) or _JOURNAL_PATTERN.search(first_norm):
            return False

    title_key = _normalise_for_match(paper_title).strip("*")
    head = _normalise_for_match(text[:400])
    if title_key and len(title_key) >= 5 and title_key in head:
        return True

    # 注意：不能只凭 section == title 判断——同一章节下的摘要/正文块
    # 也会共享这个 section，必须要求正文里真的出现标题或作者/单位。
    if not first_line.startswith("#") or _NUMBERED_HEADING.match(first_line):
        return False
    first_label = _normalise_label(first_line)
    if first_label in _PAPER_LEVEL_LABELS:
        return False
    return bool(_AFFILIATION_PATTERN.search(text[:500]))


def _looks_like_abstract(text: str, section: str) -> bool:
    """摘要 / Abstract / Keywords 块。"""

    label = _normalise_label(section)
    if label in _ABSTRACT_LABELS or label in {"keywords", "关键词"}:
        return True
    return bool(_ABSTRACT_START_PATTERN.match(unicodedata.normalize("NFKC", text[:200])))


def _looks_like_back_matter(text: str, section: str, page: int | None) -> bool:
    """参考文献/致谢/Funding/Author Contributions 等文末内容。"""

    label = _normalise_label(section)
    if page != 1 and (
        label in _BACK_MATTER_LABELS
        or label.startswith("acknowledg")
        or label.startswith("appendix")
        or label.startswith("附录")
    ):
        return True
    return bool(
        _BACK_MATTER_START_PATTERN.match(unicodedata.normalize("NFKC", text[:200]))
    )


def _front_matter_signal(text: str, section: str, page: int | None) -> tuple[bool, bool]:
    """返回 (是否含前置元数据信号, 是否是强前置块)。

    strong=True 表示信号出现在块的前 200 字符，块本身基本就是引用格式/期刊页眉；
    strong=False 可能是摘要/正文末尾附带的收稿日期/基金项目，后续应按行清理而不是整块丢弃。
    """

    if page != 1:
        return False, False
    normalised = _nfkc_casefold(text)
    match = _FRONT_MATTER_PATTERN.search(normalised)
    journal = bool(_JOURNAL_PATTERN.search(_nfkc_casefold(section + " " + text[:200])))
    any_signal = bool(match) or journal
    # 只把块开头附近（前 120 字符）的引用格式/收稿日期当作“整块前置元数据”；
    # 正文中间或末尾附带的一行收稿日期不应把整块判成 front_matter。
    strong = journal or bool(match and match.start() <= 120)
    return any_signal, strong


def classify_chunk(
    *,
    content: str,
    page_start: int | None,
    section: str,
    paper_title: str,
) -> tuple[str, bool, list[str]]:
    """给一个 chunk 标注 (chunk_type, is_front_matter, chunk_flags)。

    `chunk_type` 是主类型；`chunk_flags` 记录混合块里的所有信号，例如
    “标题 + 摘要 + 收稿日期”会同时带 title/abstract/front_matter 标记。
    `is_front_matter` 只在主类型为 front_matter 时为 True，避免把混合块整块误删。
    """

    text = str(content or "").strip()
    stripped = _IMAGE_PLACEHOLDER.sub("", text).strip()
    flags: set[str] = set()

    if _IMAGE_PLACEHOLDER.search(text):
        flags.add("image")
    # 全角英文（如 Ａｂｓｔｒａｃｔ）先 NFKC 再判断是否有正文，
    # 否则会被误判成纯图片块。
    if not _TEXT_PATTERN.search(_nfkc_casefold(stripped)):
        return "image", False, ["image"]

    if _looks_like_back_matter(text, section, page_start):
        flags.add("back_matter")
    if _looks_like_title_block(text, section, paper_title, page_start):
        flags.add("title")
    any_front, strong_front = _front_matter_signal(text, section, page_start)
    if any_front:
        flags.add("front_matter")
    if _looks_like_abstract(text, section):
        flags.add("abstract")
    if len(_TABLE_LINE.findall(text)) >= 3:
        flags.add("table")
    if _FIGURE_CAPTION_PATTERN.match(stripped):
        flags.add("figure_caption")

    if "back_matter" in flags:
        chunk_type = "back_matter"
    elif "title" in flags:
        chunk_type = "title"
    elif strong_front:
        chunk_type = "front_matter"
    elif "abstract" in flags:
        chunk_type = "abstract"
    elif "table" in flags:
        chunk_type = "table"
    elif "figure_caption" in flags:
        chunk_type = "figure_caption"
    else:
        chunk_type = "body"

    return chunk_type, chunk_type == "front_matter", sorted(flags)


def _apply_chunk_types(chunks: list[TextChunk], paper: PaperDocument) -> None:
    """把类型字段写进每个 chunk 的 metadata；不改变内容与边界。"""

    paper_title = str(paper.title or "")
    for chunk in chunks:
        chunk_type, is_front_matter, flags = classify_chunk(
            content=chunk.content,
            page_start=chunk.page_start,
            section=chunk.section,
            paper_title=paper_title,
        )
        chunk.metadata["chunk_type"] = chunk_type
        chunk.metadata["is_front_matter"] = is_front_matter
        chunk.metadata["chunk_flags"] = flags


def _collapse_blank_lines(text: str) -> str:
    """把 3 行以上连续空行压缩成 1 个空行。"""

    return re.sub(r"\n{3,}", "\n\n", text)


def _dedupe_leading_headings(text: str) -> str:
    """合并块首连续的多级标题，只保留最近的叶子标题。

    例如：

        ## 2.1 技术层面的防御措施
        ## 2.1.1 加密和认证
        正文……

    只保留 `## 2.1.1 加密和认证`。完整层级仍保存在 `metadata.section_path`，
    所以不会丢失章节上下文。
    """

    lines = text.splitlines()
    first = next((index for index, line in enumerate(lines) if line.strip()), None)
    if first is None or _parse_heading(lines[first].strip()) is None:
        return text

    heading_indexes: list[int] = []
    index = first
    while index < len(lines):
        stripped = lines[index].strip()
        if not stripped:
            # 跳过空行，看下一个非空行是否还是标题。
            lookahead = index + 1
            while lookahead < len(lines) and not lines[lookahead].strip():
                lookahead += 1
            if lookahead < len(lines) and _parse_heading(lines[lookahead].strip()) is not None:
                index = lookahead
                continue
            break
        if _parse_heading(stripped) is None:
            break
        heading_indexes.append(index)
        index += 1

    if len(heading_indexes) <= 1:
        return text

    # 保留最后一个标题（最接近正文的叶子标题），删除前面重复的父标题。
    remove = set(heading_indexes[:-1])
    kept = [line for line_index, line in enumerate(lines) if line_index not in remove]
    return _collapse_blank_lines("\n".join(kept)).strip()


def _strip_front_matter_lines(text: str) -> str:
    """删除混在正文/标题块里的前置元数据行（收稿日期/基金/作者简介等）。"""

    kept = [
        line
        for line in text.splitlines()
        if not _FRONT_MATTER_PATTERN.match(line)
    ]
    return _collapse_blank_lines("\n".join(kept)).strip()


def _clean_chunk_content(chunks: list[TextChunk]) -> None:
    """清理块内容中的图片占位、重复标题和混入的前置元数据行。

    - `image` 块：清空内容（索引层会排除，保留块用于审计/ID 稳定）；
    - `front_matter`/`back_matter`：保留原内容，索引层整块排除；
    - 其它类型：删除 `<!-- image -->`、块首重复标题、前置元数据行。
    """

    for chunk in chunks:
        chunk_type = str(chunk.metadata.get("chunk_type") or "body")
        if chunk_type == "image":
            chunk.content = ""
            continue
        if chunk_type in {"front_matter", "back_matter"}:
            continue

        content = _IMAGE_PLACEHOLDER.sub("", chunk.content)
        content = _dedupe_leading_headings(content)
        content = _strip_front_matter_lines(content)
        content = _collapse_blank_lines(content).strip()
        if content:
            chunk.content = content


def _split_by_page_marker(markdown: str) -> list[JsonObject]:
    """按 Markdown 里的页码标记切分内容。"""

    text = _remove_front_matter(markdown)
    pattern = re.compile(r"<!--\s*page:\s*(\d+)\s*-->")
    matches = list(pattern.finditer(text))
    if not matches:
        return []
    parts: list[JsonObject] = []
    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        parts.append({"page": int(match.group(1)), "content": text[start:end].strip()})
    return parts


def _remove_front_matter(markdown: str) -> str:
    """去掉 Markdown 开头的元数据块，只保留正文。"""

    text = markdown.strip()
    if not text.startswith("---"):
        return markdown
    match = re.match(r"(?s)^---\s*.*?\s*---\s*", text)
    return text[match.end() :] if match else markdown


_PARENT_EXCLUDED_TYPES = {"front_matter", "back_matter", "image"}


def _parent_id_for(paper_id: str, child: TextChunk, used: set[str]) -> str:
    """用父组第一个子块的 ID 派生稳定、可读的 parentId。"""

    suffix = child.chunk_id.split(":", 1)[1] if ":" in child.chunk_id else f"c{child.chunk_index:04d}"
    base = f"{paper_id}:par:{suffix}"
    candidate = base
    counter = 2
    while candidate in used:
        candidate = f"{base}-{counter}"
        counter += 1
    used.add(candidate)
    return candidate


def _build_parents(
    chunks: list[TextChunk],
    paper_id: str,
    *,
    max_characters: int = PageChunker.parent_max_characters,
    max_tokens: int = 0,
    token_counter=None,
) -> list[ParentChunk]:
    """把同一章节内相邻的子块合并成父块。

    父块逻辑从 v9 开始；v10 子块边界变化，但父块仍只用于上下文回填，
    不参与向量检索。
    """

    use_tokens = token_counter is not None and max_tokens > 0
    max_size = max_tokens if use_tokens else max_characters

    def size(text: str) -> int:
        return token_counter(text) if use_tokens else len(text)

    groups: list[list[TextChunk]] = []
    current: list[TextChunk] = []
    current_key: tuple[str, str] | None = None
    current_size = 0

    def flush() -> None:
        nonlocal current, current_key, current_size
        if current:
            groups.append(current)
        current = []
        current_key = None
        current_size = 0

    for chunk in chunks:
        chunk_type = str(chunk.metadata.get("chunk_type") or "body")
        if chunk_type in _PARENT_EXCLUDED_TYPES or not chunk.content.strip():
            flush()
            continue
        key = (chunk.paperId, str(chunk.metadata.get("section_path") or chunk.section or ""))
        if current and key != current_key:
            flush()
        if current and current_size + size(chunk.content) + 2 > max_size:
            flush()
        current.append(chunk)
        current_key = key
        current_size += size(chunk.content) + 2
    flush()

    parents: list[ParentChunk] = []
    used_ids: set[str] = set()
    for group in groups:
        # 单块章节没有“父块回填”的收益，保持原来的子块检索即可。
        if len(group) < 2:
            continue
        first = group[0]
        last = group[-1]
        parent_id = _parent_id_for(paper_id, first, used_ids)
        section_path = str(first.metadata.get("section_path") or "")
        parent = ParentChunk(
            parent_id=parent_id,
            paperId=paper_id,
            parent_index=len(parents),
            content="\n\n".join(chunk.content.strip() for chunk in group),
            child_ids=[chunk.chunk_id for chunk in group],
            page_start=first.page_start,
            page_end=last.page_end,
            section=first.section,
            metadata={
                "chunker": PageChunker.name,
                "chunker_version": CHUNKER_VERSION,
                "section_path": section_path,
                "section_level": first.metadata.get("section_level") or 0,
                "child_count": len(group),
            },
        )
        parents.append(parent)
        for chunk in group:
            chunk.parent_chunk_id = parent_id
            chunk.metadata["parent_chunk_id"] = parent_id
    return parents


def _attach_neighbors(chunks: list[TextChunk]) -> None:
    """给每个 chunk 补上前后相邻 chunk 的编号。"""

    for index, chunk in enumerate(chunks):
        chunk.previous_chunk_id = chunks[index - 1].chunk_id if index > 0 else None
        chunk.next_chunk_id = chunks[index + 1].chunk_id if index + 1 < len(chunks) else None


def _optional_int(value: Any) -> int | None:
    """把可能为空的页码转成整数。"""

    try:
        return int(value) if value not in {None, ""} else None
    except (TypeError, ValueError):
        return None


def _optional_text(value: Any) -> str | None:
    """把可能为空的字段转成字符串或 None。"""

    text = str(value).strip() if value is not None else ""
    return text or None
