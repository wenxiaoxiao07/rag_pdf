"""用现有 utils 代码原样跑 10 篇 PDF，量化「当前处理效果」。

只读原代码：不修改 utils/ 下任何文件。产物写到 eval/work/<slug>/ 与 eval/results/。

运行前请确认已经激活项目 `.venv`（或直接用 `.venv/bin/python` 运行）。系统 Python
通常没有 docling，`--prefer auto` 会静默回退 pypdf；脚本开头会打印当前解释器、
是否在 venv 中、docling/pymupdf 是否可用，回退原因也会写进 notes。
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import re
import shutil
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.dont_write_bytecode = True

from utils.read_utils.chunkers import (  # noqa: E402
    build_chunks_file,
    count_headings,
    preprocess_markdown_body,
)
from utils.read_utils.models import PaperDocument  # noqa: E402
from utils.read_utils.pdf_parsers import docling_available  # noqa: E402
from utils.read_utils.read_fulltext import async_convert_fulltext_to_markdown  # noqa: E402

DATA_DIR = PROJECT_ROOT / "data"
WORK_DIR = HERE / "work"
RESULT_DIR = HERE / "results"

DEFAULT_DOCS = [
    "大语言模型驱动的网络渗透测试智能体综述.pdf",
    "多智能体系统安全防护技术研究综述.pdf",
    "基于本体的网络安全知识图谱构建方法.pdf",
    "基于深度语义解析的API越权漏洞攻击主动防御方法（含封皮目录扫描件）.pdf",
    "一种基于多智能体架构的自动化渗透测试系统.pdf",
    "自动化渗透测试技术研究综述.pdf",
    "s10664-025-10758-3.pdf",
    "usenixsecurity24-deng.pdf",
    "融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪.pdf",
    "人工智能大模型安全机理研究.pdf",
]

_CJK = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
_PUA = re.compile(r"[\ue000-\uf8ff]")
_MOJIBAKE = re.compile(r"[锟斤烫�]{1,}")


def slugify(name: str, index: int) -> str:
    stem = Path(name).stem
    cleaned = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in stem)
    return f"{index:02d}_{cleaned[:40]}"


def _module_available(name: str) -> bool:
    """不真正 import，只检查模块是否装在当前解释器里。"""

    return importlib.util.find_spec(name) is not None


def text_stats(text: str) -> dict:
    """基础文本质量指标。"""
    lines = [line for line in text.splitlines() if line.strip()]
    cjk = len(_CJK.findall(text))
    repl = text.count("\ufffd")
    pua = len(_PUA.findall(text))
    mojibake = sum(len(m) for m in _MOJIBAKE.findall(text))
    return {
        "chars": len(text),
        "chars_nospace": len(re.sub(r"\s+", "", text)),
        "cjk_chars": cjk,
        "replacement_chars": repl,
        "pua_chars": pua,
        "mojibake_hits": mojibake,
        "lines": len(lines),
        "avg_line_len": round(statistics.fmean(len(x) for x in lines), 1) if lines else 0.0,
        "words": len(re.findall(r"[A-Za-z][A-Za-z\-]+", text)),
    }


def raw_extract(engine: str, pdf_path: Path) -> dict:
    """独立抽取，用于和管线内部结果对照。"""
    started = time.perf_counter()
    pages: list[str] = []
    try:
        if engine == "pypdf":
            from pypdf import PdfReader

            reader = PdfReader(str(pdf_path))
            pages = [page.extract_text() or "" for page in reader.pages]
        elif engine == "pymupdf":
            import pymupdf

            doc = pymupdf.open(str(pdf_path))
            pages = [page.get_text("text", sort=True) or "" for page in doc]
            doc.close()
        else:
            raise ValueError(engine)
    except Exception as exc:  # noqa: BLE001
        return {"engine": engine, "error": f"{type(exc).__name__}: {exc}", "seconds": 0.0}
    joined = "\n\n".join(pages)
    empty_pages = [i + 1 for i, page in enumerate(pages) if len(page.strip()) < 20]
    stats = text_stats(joined)
    stats.update(
        {
            "engine": engine,
            "pages": len(pages),
            "empty_or_blank_pages": len(empty_pages),
            "blank_page_numbers": empty_pages[:20],
            "chars_per_page": round(len(joined) / max(len(pages), 1), 1),
            "page_char_list": [len(p) for p in pages],
            "seconds": round(time.perf_counter() - started, 2),
        }
    )
    return stats


def markdown_body(md_path: Path) -> str:
    text = md_path.read_text(encoding="utf-8")
    return text


def stage_doc(pdf: Path, slug: str) -> tuple[Path, PaperDocument]:
    """每篇论文单独一个目录：原代码固定写 <pdf目录>/paper.md，同目录多篇会互相覆盖。"""
    doc_dir = WORK_DIR / slug
    if doc_dir.exists():
        shutil.rmtree(doc_dir)
    doc_dir.mkdir(parents=True)
    staged = doc_dir / "paper.pdf"
    shutil.copy2(pdf, staged)
    paper = PaperDocument(id=slug, paperId=slug, title=Path(pdf.name).stem, url=None)
    return staged, paper


async def run_one(pdf: Path, index: int) -> dict:
    slug = slugify(pdf.name, index)
    record: dict = {
        "index": index,
        "file": pdf.name,
        "slug": slug,
        "size_mb": round(pdf.stat().st_size / 1024 / 1024, 2),
    }
    staged, paper = stage_doc(pdf, slug)

    # 独立对照抽取（pypdf 与 PyMuPDF 各一遍）
    record["raw_pypdf"] = raw_extract("pypdf", staged)
    record["raw_pymupdf"] = raw_extract("pymupdf", staged)

    # ---- 走现有管线：PDF -> paper.md ----
    t0 = time.perf_counter()
    try:
        conversion = await async_convert_fulltext_to_markdown(
            paper, source_path=staged, source_url=None
        )
    except Exception as exc:  # noqa: BLE001
        record["error"] = f"convert failed: {type(exc).__name__}: {exc}"
        return record
    record["convert_seconds"] = round(time.perf_counter() - t0, 2)
    record["warnings"] = list(conversion.warnings)
    record["notes"] = list(conversion.notes)
    record["parser_used"] = conversion.parser_used
    record["markdown_written"] = bool(conversion.markdown_path)
    record["page_count_field"] = conversion.page_count
    if not conversion.markdown_path:
        return record

    md_path = conversion.markdown_path
    md = markdown_body(md_path)
    record["md_stats"] = text_stats(md)
    record["md_has_page_markers"] = len(re.findall(r"<!--\s*page:\s*\d+\s*-->", md))
    # Docling 的价值集中在结构：标题层级与表格。这两项是 pypdf 与 Docling 的分水岭。
    record["heading_lines"] = count_headings(md)
    record["table_lines"] = len(re.findall(r"(?m)^\|", md))

    # ---- 分块 ----
    t1 = time.perf_counter()
    try:
        built = await asyncio.to_thread(build_chunks_file, paper, markdown_path=md_path)
    except Exception as exc:  # noqa: BLE001
        record["error"] = f"chunk failed: {type(exc).__name__}: {exc}"
        return record
    record["chunk_seconds"] = round(time.perf_counter() - t1, 2)
    chunks = built.chunks
    lengths = [len(c.content) for c in chunks]
    body = preprocess_markdown_body(md)
    record["chunks"] = {
        "count": len(chunks),
        "len_min": min(lengths) if lengths else 0,
        "len_mean": round(statistics.fmean(lengths), 1) if lengths else 0,
        "len_max": max(lengths) if lengths else 0,
        "len_over_1200": sum(1 for n in lengths if n > 1200),
        "len_under_200": sum(1 for n in lengths if n < 200),
        "sections": sorted({c.section for c in chunks}),
        "pages_start": sorted({c.page_start for c in chunks if c.page_start}),
        "chunks_without_page": sum(1 for c in chunks if c.page_start is None),
        "ids_sample": [c.chunk_id for c in chunks[:3]],
    }
    record["preprocess"] = {
        "md_chars": len(md),
        "body_chars": len(body),
        "dropped_ratio": round(1 - len(body) / max(len(md), 1), 3),
        "body_stats": text_stats(body),
        "body_head": body[:400],
    }
    # 正文里是否仍残留文献条目 / 页码行
    record["noise"] = {
        "line_start_digit_only": sum(
            1 for line in body.splitlines() if re.fullmatch(r"\s*\d{1,3}\s*", line)
        ),
        "has_references_word": bool(re.search(r"(?i)\breferences?\b|参考文献", body)),
        "year_citation_hits": len(re.findall(r"\[\d{1,3}\]", body)),
    }
    record["sample"] = {
        "first_chunk": chunks[0].content[:300] if chunks else "",
        "last_chunk": chunks[-1].content[:300] if chunks else "",
    }
    return record


async def main() -> None:
    import argparse
    import os

    parser = argparse.ArgumentParser(description="批量解析 PDF 并量化处理效果")
    parser.add_argument("docs", nargs="*", help="要处理的 PDF 文件名（默认用内置的 10 篇）")
    parser.add_argument("--data-dir", default=str(DATA_DIR), help="PDF 所在目录，默认 ./data")
    parser.add_argument("--limit", type=int, default=0, help="只处理前 N 篇，0 表示全部")
    parser.add_argument("--prefer", default="auto", choices=["auto", "docling", "pypdf"],
                        help="解析器选择；auto = 有 Docling 就用 Docling")
    parser.add_argument("--out", default=str(RESULT_DIR / "results.json"), help="结果 JSON 路径")
    args = parser.parse_args()

    # 通过环境变量把解析器选择传给 parse_pdf，避免给 read_fulltext 加参数。
    os.environ["PDF_PARSER"] = args.prefer

    data_dir = Path(args.data_dir).expanduser().resolve()
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)

    if args.docs:
        names = list(args.docs)
    elif (data_dir / "docs.txt").is_file():
        names = [line.strip() for line in (data_dir / "docs.txt").read_text(encoding="utf-8").splitlines() if line.strip()]
    else:
        names = [p.name for p in sorted(data_dir.glob("*.pdf"))]
    if not names:
        raise SystemExit(f"{data_dir} 里没有 PDF")
    if args.limit:
        names = names[: args.limit]

    pdfs = [(i, data_dir / name) for i, name in enumerate(names, start=1)]
    missing = [str(p) for _, p in pdfs if not p.is_file()]
    if missing:
        raise SystemExit(f"缺少文件：{missing}")

    using_venv = Path(sys.prefix).resolve() == (PROJECT_ROOT / ".venv").resolve()
    docling_ok = docling_available()
    pymupdf_ok = _module_available("pymupdf")
    print(
        f"python={sys.executable}\n"
        f"venv={using_venv}  docling={docling_ok}  pymupdf={pymupdf_ok}",
        flush=True,
    )
    if args.prefer == "auto" and not docling_ok:
        print(
            "警告：当前解释器没有 docling，--prefer auto 会回退 pypdf。\n"
            "      请先 source .venv/bin/activate，或用 .venv/bin/python eval/run_eval.py ...",
            file=sys.stderr,
            flush=True,
        )
    elif args.prefer == "docling" and not docling_ok:
        print(
            "警告：--prefer docling，但当前解释器没有 docling，实际会回退 pypdf。",
            file=sys.stderr,
            flush=True,
        )
    if not pymupdf_ok:
        print("提示：未安装 pymupdf，raw_pymupdf 对照列将为空。", file=sys.stderr, flush=True)

    print(f"data_dir={data_dir}  篇数={len(pdfs)}  解析器={args.prefer}", flush=True)
    results = []
    for index, pdf in pdfs:
        print(f"[{index}/{len(pdfs)}] {pdf.name}", flush=True)
        started = time.perf_counter()
        record = await run_one(pdf, index)
        results.append(record)
        status = "ok" if "error" not in record else f"ERROR {record['error']}"
        print(f"    -> {status}  ({time.perf_counter() - started:.1f}s, "
              f"parser={record.get('parser_used') or '-'})", flush=True)
        for note in record.get("notes", []):
            print(f"       note: {note}", flush=True)
        for warning in record.get("warnings", []):
            print(f"       warn: {warning}", flush=True)

    out = Path(args.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n{'#':<3}{'文档':<28}{'解析器':>8}{'页':>5}{'字符':>9}{'块':>5}{'耗时(s)':>9}")
    print("-" * 72)
    for record in results:
        if "error" in record:
            print(f"{record['index']:<3}{record['file'][:26]:<28}ERROR: {record['error']}")
            continue
        md_chars = (record.get("md_stats") or {}).get("chars", 0)
        chunk_count = (record.get("chunks") or {}).get("count", 0)
        print(
            f"{record['index']:<3}{record['file'][:26]:<28}"
            f"{record.get('parser_used') or '-':>8}"
            f"{record.get('page_count_field') or 0:>5}"
            f"{md_chars:>9}{chunk_count:>5}"
            f"{record.get('convert_seconds') or 0:>9}"
        )
    print(f"\n结果已写入 {out}  ({out.stat().st_size / 1024:.1f} KB)")
    print("查看汇总表：python eval/summarize.py")


if __name__ == "__main__":
    asyncio.run(main())
