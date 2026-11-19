"""命令行入口：把 PDF 跑完两步并打印每一步的结果。

    # 单篇
    python -m utils.read_utils data/usenixsecurity24-deng.pdf

    # 批量（按文件名排序）
    python -m utils.read_utils --dir data --limit 3

    # 指定解析器 / 缓存目录
    python -m utils.read_utils data/x.pdf --prefer pypdf --cache data/paper_cache
"""

from __future__ import annotations

import argparse
import asyncio
import os
import re
import sys
from pathlib import Path

from .process import ProcessResult, process_pdf


def _print_steps(result: ProcessResult) -> None:
    """按「第 1 步 / 第 2 步 / 结果」打印一篇的处理情况。"""

    mark = "✓" if result.ok else "✗"
    print(f"\n{mark} {result.paper_id}")

    if result.markdown_path:
        print(
            f"  第1步 解析  paper.md   页={result.page_count}"
            f"  解析器={result.parser_used or '-'}"
            f"  用时={result.parse_seconds:.1f}s"
        )
    else:
        print(f"  第1步 解析  失败：{'；'.join(result.warnings) or '无正文'}")
        return

    if result.chunk_count:
        print(
            f"  第2步 切块  chunk.json 块={result.chunk_count} 父块={result.parent_count}"
            f"  平均={result.chunk_avg_chars:.0f}字  最大={result.chunk_max_chars}字"
            f"  标题行={result.headings}  用时={result.chunk_seconds:.1f}s"
        )
    else:
        print("  第2步 切块  没有产出任何块")

    for note in result.notes:
        print(f"  提示：{note}")
    for warning in result.warnings:
        print(f"  告警：{warning}")
    print(f"  产物目录：{result.doc_dir}")


async def _main(args: argparse.Namespace) -> int:
    if args.dir:
        data_dir = Path(args.dir)
        pdfs = sorted(data_dir.glob("*.pdf"))
        if args.limit:
            pdfs = pdfs[: args.limit]
        if not pdfs:
            print(f"{data_dir} 里没有 PDF", file=sys.stderr)
            return 2
    else:
        if not args.pdf:
            print("需要给出 PDF 路径，或用 --dir 指定目录", file=sys.stderr)
            return 2
        pdfs = [Path(args.pdf)]

    single = len(pdfs) == 1
    authors = [value.strip() for value in re.split(r"[,，;；]", args.authors) if value.strip()]
    if not single and (args.authors or args.year or args.venue or args.doi):
        print(
            "提示：--authors/--year/--venue/--doi 只对单篇生效；"
            "批量请用 <pdf文件名>.meta.json",
            file=sys.stderr,
        )

    effective_prefer = args.prefer or os.environ.get("PDF_PARSER") or "auto"
    print(f"共 {len(pdfs)} 篇  cache={args.cache}  prefer={effective_prefer}")
    results: list[ProcessResult] = []
    for index, pdf in enumerate(pdfs, start=1):
        print(f"\n[{index}/{len(pdfs)}] {pdf.name}")
        result = await process_pdf(
            pdf,
            cache_root=args.cache,
            paper_id=args.paper_id if single else None,
            title=args.title if single else "",
            authors=authors if single else None,
            year=(args.year or None) if single else None,
            venue=args.venue if single else "",
            doi=args.doi if single else "",
            prefer=args.prefer,
        )
        _print_steps(result)
        results.append(result)

    ok = sum(1 for r in results if r.ok)
    print(f"\n=== 汇总：{ok}/{len(results)} 篇产出可用切块 ===")
    print(f"{'论文':<34}{'页':>5}{'解析器':>9}{'块':>5}{'平均字':>7}{'标题行':>6}")
    for r in results:
        print(
            f"{r.paper_id[:32]:<34}{r.page_count or 0:>5}{r.parser_used or '-':>9}"
            f"{r.chunk_count:>5}{r.chunk_avg_chars:>7.0f}{r.headings:>6}"
        )
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="utils.read_utils", description="PDF → Markdown → chunk.json（两步）")
    parser.add_argument("pdf", nargs="?", help="单个 PDF 路径")
    parser.add_argument("--dir", default="", help="批量处理的 PDF 目录")
    parser.add_argument("--limit", type=int, default=0, help="批量时只处理前 N 篇")
    parser.add_argument("--cache", default="data/paper_cache", help="每篇论文的产物根目录")
    parser.add_argument(
        "--prefer",
        default=None,
        choices=["auto", "docling", "pypdf"],
        help="解析器；不指定时读 PDF_PARSER 环境变量，默认 auto",
    )
    parser.add_argument("--paper-id", default="", help="单篇时指定编号（决定目录名与 chunkId 前缀）")
    parser.add_argument("--title", default="", help="单篇时指定标题")
    parser.add_argument("--authors", default="", help="单篇时指定作者，用逗号/分号分隔")
    parser.add_argument("--year", type=int, default=0, help="单篇时指定出版年份")
    parser.add_argument("--venue", default="", help="单篇时指定期刊/会议")
    parser.add_argument("--doi", default="", help="单篇时指定 DOI")
    args = parser.parse_args(argv)
    return asyncio.run(_main(args))


if __name__ == "__main__":
    raise SystemExit(main())
