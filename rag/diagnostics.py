"""分块质量诊断（只读）。

读取 data/index/chunks.jsonl（或指定的 chunks.jsonl），输出：
- 字符/token 长度分布
- 句末标点、标题开头、重复标题行
- 跨页块、空 section_path、纯图片块
- 前置元数据类块、表格类块、重复块
- v10 `chunk_type` / `chunk_flags` 分布和 parent 数量（索引记录没有类型字段时显示 untagged）
- 每篇 chunk 数、最小块示例、前置元数据示例

用法：
    python -m rag.diagnostics
    python -m rag.diagnostics --json
    python -m rag.diagnostics --chunks data/index/chunks.jsonl --worst 10
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path

from .config import EMBEDDING_MODEL, INDEX_DIR

SENT_END = tuple("。！？.!?；;）)】]")
FRONT = re.compile(
    r"(?m)^\s*(?:#{1,6}\s*)?(?:"
    r"中图分类号|文献标志码|文章编号|中文引用格式|英文引用格式|引用格式|"
    r"收稿日期|收稿时间|修改时间|采用时间|基金项目|作者简介|通信作者|"
    r"DOI\s*[:：]|doi\s*[:：]"
    r")",
    re.I,
)
TABLE = re.compile(r"(?m)^\s*\|")
HEADING = re.compile(r"(?m)^#{1,6}\s")
TEXT = re.compile(r"[A-Za-z一-鿿]")


def _pct(values: list[int], p: float) -> int:
    if not values:
        return 0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(len(ordered) * p))]


def _load(path: Path) -> list[dict]:
    if not path.is_file():
        raise FileNotFoundError(f"找不到 {path}，请先运行 python -m rag.build_index")
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def analyze(records: list[dict], tokenizer_path: str | None) -> dict:
    chars = [len(record.get("content") or "") for record in records]
    tokens: list[int] | None = None
    tokenizer = None
    if tokenizer_path:
        try:
            from transformers import AutoTokenizer

            tokenizer = AutoTokenizer.from_pretrained(tokenizer_path, local_files_only=True)
        except Exception as exc:  # noqa: BLE001
            print(f"tokenizer 不可用，跳过 token 统计：{type(exc).__name__}: {exc}", file=sys.stderr)
    if tokenizer is not None:
        tokens = [
            len(tokenizer(record.get("content") or "", add_special_tokens=False)["input_ids"])
            for record in records
        ]

    hashes: dict[str, list[str]] = {}
    for record in records:
        normalized = re.sub(r"\s+", "", record.get("content") or "")
        digest = hashlib.sha1(normalized.encode("utf-8")).hexdigest()
        hashes.setdefault(digest, []).append(record.get("chunkId", ""))

    front = [record for record in records if FRONT.search(record.get("content") or "")]
    tables = [record for record in records if len(TABLE.findall(record.get("content") or "")) >= 3]
    indexed = list(enumerate(records))
    smallest = sorted(indexed, key=lambda pair: len(pair[1].get("content") or ""))

    per_paper: dict[str, int] = {}
    for record in records:
        paper = str(record.get("paperId") or "")
        per_paper[paper] = per_paper.get(paper, 0) + 1

    chunk_types: dict[str, int] = {}
    chunk_flags: dict[str, int] = {}
    tags: dict[str, int] = {}
    for record in records:
        metadata = record.get("metadata") or {}
        # 索引记录把类型字段提升到了顶层；旧索引则可能只在 metadata 里。
        chunk_type = str(record.get("chunk_type") or metadata.get("chunk_type") or "untagged")
        chunk_types[chunk_type] = chunk_types.get(chunk_type, 0) + 1
        if record.get("is_front_matter") or metadata.get("is_front_matter"):
            tags["is_front_matter"] = tags.get("is_front_matter", 0) + 1
        for flag in record.get("chunk_flags") or metadata.get("chunk_flags") or []:
            chunk_flags[str(flag)] = chunk_flags.get(str(flag), 0) + 1

    result = {
        "chunks": len(records),
        "chars": {
            "min": min(chars) if chars else 0,
            "p50": _pct(chars, 0.50),
            "p90": _pct(chars, 0.90),
            "p95": _pct(chars, 0.95),
            "max": max(chars) if chars else 0,
        },
        "tokens": None
        if tokens is None
        else {
            "min": min(tokens),
            "p50": _pct(tokens, 0.50),
            "p90": _pct(tokens, 0.90),
            "p95": _pct(tokens, 0.95),
            "max": max(tokens),
            "gt_256": sum(1 for n in tokens if n > 256),
            "gt_512": sum(1 for n in tokens if n > 512),
            "gt_1024": sum(1 for n in tokens if n > 1024),
        },
        "tiny_chars_lt_200": sum(1 for n in chars if n < 200),
        "end_with_sentence_punct": sum(
            1 for record in records if (record.get("content") or "").rstrip().endswith(SENT_END)
        ),
        "starts_with_heading": sum(
            1 for record in records if (record.get("content") or "").lstrip().startswith("#")
        ),
        "multiple_heading_lines": sum(
            1 for record in records if len(HEADING.findall(record.get("content") or "")) >= 2
        ),
        "cross_page": sum(
            1 for record in records if record.get("page_start") != record.get("page_end")
        ),
        "empty_section_path": sum(1 for record in records if not record.get("section_path")),
        "no_text": sum(
            1
            for record in records
            if not TEXT.search(unicodedata.normalize("NFKC", record.get("content") or ""))
        ),
        "front_matter_like": len(front),
        "table_like": len(tables),
        "chunk_types": dict(sorted(chunk_types.items())),
        "chunk_flags": dict(sorted(chunk_flags.items())),
        "tags": dict(sorted(tags.items())),
        "duplicate_groups": sum(1 for ids in hashes.values() if len(ids) > 1),
        "chunks_in_duplicate_groups": sum(len(ids) for ids in hashes.values() if len(ids) > 1),
        "per_paper": dict(sorted(per_paper.items(), key=lambda item: -item[1])),
        "smallest": [
            {
                "chars": len(record.get("content") or ""),
                "tokens": tokens[original_index] if tokens is not None else None,
                "chunkId": record.get("chunkId"),
                "section": record.get("section"),
                "content": (record.get("content") or "")[:80],
            }
            for original_index, record in smallest[:10]
        ],
        "front_matter_examples": [
            {
                "chunkId": record.get("chunkId"),
                "section": record.get("section"),
                "content": (record.get("content") or "")[:120],
            }
            for record in front[:5]
        ],
    }
    return result


def _load_manifest(chunks_path: Path) -> dict:
    """读取同目录的 manifest.json；不存在时返回空字典。"""

    path = chunks_path.parent / "manifest.json"
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="分块质量诊断（只读）")
    parser.add_argument("--chunks", default=str(INDEX_DIR / "chunks.jsonl"))
    parser.add_argument("--tokenizer", default=EMBEDDING_MODEL, help="用于 token 统计的 tokenizer 路径")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--worst", type=int, default=10)
    args = parser.parse_args(argv)

    try:
        records = _load(Path(args.chunks).expanduser().resolve())
    except Exception as exc:  # noqa: BLE001
        print(str(exc), file=sys.stderr)
        return 2

    tokenizer_path = None if args.tokenizer in ("", "none") else args.tokenizer
    report = analyze(records, tokenizer_path)
    manifest = _load_manifest(Path(args.chunks).expanduser().resolve())
    if manifest:
        report["index"] = {
            key: manifest.get(key)
            for key in (
                "index_version",
                "chunk_count",
                "parent_count",
                "source_chunk_count",
                "chunker_versions",
                "excluded_types",
                "excluded_counts",
                "source_chunk_type_counts",
                "parents_file",
            )
        }

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    print(f"chunks: {report['chunks']}")
    print(f"chars   min/p50/p90/p95/max: {report['chars']}")
    if report["tokens"]:
        print(f"tokens  min/p50/p90/p95/max: {report['tokens']}")
        print(
            f"tokens >256/512/1024: {report['tokens']['gt_256']}/"
            f"{report['tokens']['gt_512']}/{report['tokens']['gt_1024']}"
        )
    print(f"tiny chars <200: {report['tiny_chars_lt_200']}")
    print(f"end with sentence punct: {report['end_with_sentence_punct']}")
    print(f"starts with heading: {report['starts_with_heading']}")
    print(f"multiple heading lines: {report['multiple_heading_lines']}")
    print(f"cross-page chunks: {report['cross_page']}")
    print(f"empty section_path: {report['empty_section_path']}")
    print(f"no-text chunks: {report['no_text']}")
    print(f"front-matter-like: {report['front_matter_like']}")
    print(f"table-like (>=3 pipe lines): {report['table_like']}")
    index = report.get("index") or {}
    if index:
        print(
            f"index: version={index.get('index_version')} chunks={index.get('chunk_count')} "
            f"parents={index.get('parent_count')} source={index.get('source_chunk_count')} "
            f"excluded={index.get('excluded_counts')}"
        )
        print(f"source chunk types: {index.get('source_chunk_type_counts')}")
    print(f"chunk types: {report['chunk_types']}")
    print(f"chunk flags: {report['chunk_flags']}")
    print(f"tags: {report['tags']}")
    print(
        f"duplicate groups: {report['duplicate_groups']} "
        f"(chunks: {report['chunks_in_duplicate_groups']})"
    )
    print("\nper paper:")
    for paper, count in report["per_paper"].items():
        print(f"  {count:>4}  {paper}")
    print("\nsmallest chunks:")
    for item in report["smallest"][: args.worst]:
        print(
            f"  {item['chars']:>4} chars / {item['tokens']} tok | {item['chunkId']} | "
            f"{item['section']} | {item['content']!r}"
        )
    print("\nfront-matter examples:")
    for item in report["front_matter_examples"]:
        print(f"  {item['chunkId']} | {item['section']} | {item['content']!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
