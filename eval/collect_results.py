"""把云端跑完的结果打成一个回传包。

用法：
    python eval/collect_results.py

产物：eval/results/results_bundle.zip
      ├── results.json          逐篇指标（解析器、页数、字数、分块、噪声、耗时）
      ├── summary.md            人看的汇总表
      ├── run.log               run_eval 的控制台输出（有就带上）
      └── docs/<文档>/
            ├── paper.md        解析出的 Markdown（这是判断解析质量的关键）
            └── chunk.json      分块结果
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "eval" / "results"
WORK = ROOT / "eval" / "work"
BUNDLE = RESULTS / "results_bundle.zip"


def build_summary(rows: list[dict]) -> str:
    lines = [
        "# 云端解析结果汇总",
        "",
        "| # | 文档 | 解析器 | 页 | 字符 | 标题行 | 分块 | 空页 | 耗时(s) |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        md = r.get("md_stats", {}) or {}
        chunks = r.get("chunks", {}) or {}
        parser = r.get("parser_used") or ("-")
        lines.append(
            f"| {r.get('index')} | {Path(r.get('file', '')).stem[:28]} | {parser} | "
            f"{r.get('page_count_field') or 0} | {md.get('chars', 0)} | "
            f"{r.get('heading_lines', '-')} | {chunks.get('count', 0)} | "
            f"{(r.get('raw_pypdf', {}) or {}).get('empty_or_blank_pages', 0)} | "
            f"{r.get('convert_seconds', '-')} |"
        )

    problems = [r for r in rows if r.get("warnings") or r.get("error")]
    if problems:
        lines += ["", "## 需要关注的篇目", ""]
        for r in problems:
            detail = r.get("error") or "；".join(r.get("warnings", []))
            lines.append(f"- **{r.get('file')}**：{detail}")
    return "\n".join(lines) + "\n"


def main() -> None:
    result_json = RESULTS / "results.json"
    if not result_json.is_file():
        raise SystemExit("找不到 eval/results/results.json，先跑 eval/run_eval.py")

    rows = json.loads(result_json.read_text(encoding="utf-8"))
    summary = build_summary(rows)
    (RESULTS / "summary.md").write_text(summary, encoding="utf-8")

    BUNDLE.unlink(missing_ok=True)
    with zipfile.ZipFile(BUNDLE, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(result_json, "results.json")
        zf.write(RESULTS / "summary.md", "summary.md")
        for log_name in ("run.log", "docling_run.log"):
            log_path = RESULTS / log_name
            if log_path.is_file():
                zf.write(log_path, "run.log")
                break

        for doc_dir in sorted(WORK.glob("*")):
            if not doc_dir.is_dir():
                continue
            for name in ("paper.md", "chunk.json"):
                path = doc_dir / name
                if path.is_file():
                    zf.write(path, f"docs/{doc_dir.name}/{name}")

    size_kb = BUNDLE.stat().st_size / 1024
    print(summary)
    print(f"回传包：{BUNDLE}  ({size_kb:.0f} KB)")
    print("把这个 zip 传回本地即可。")


if __name__ == "__main__":
    main()
