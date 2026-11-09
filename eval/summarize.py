"""把 results.json 汇总成一张可读的表。

注：比较两种解析器时必须用 chars_nospace（去空白字符数）。
含空白字符数会被解析器"按版面补空格"的行为放大（PyMuPDF 会为列位置补空格，
同一批页面能比 pypdf 多出 40% 空白），拿它算"保留率"会得出错误结论。
"""

from __future__ import annotations

import json
from pathlib import Path

RESULT = Path(__file__).resolve().parent / "results" / "results.json"


def main() -> None:
    rows = json.loads(RESULT.read_text(encoding="utf-8"))
    header = (
        f"{'#':<3}{'文档':<24}{'MB':>6}{'页':>5}{'pypdf':>8}{'PyMuPDF':>9}"
        f"{'一致度':>8}{'md字':>8}{'区块':>5}{'空页':>5}  警告"
    )
    print(header)
    print("-" * 100)
    for r in rows:
        rp = r.get("raw_pypdf", {})
        rm = r.get("raw_pymupdf", {})
        c = r.get("chunks", {})
        keep = ""
        if rp.get("chars_nospace") and rm.get("chars_nospace"):
            keep = f"{rp['chars_nospace'] / rm['chars_nospace'] * 100:.0f}%"
        print(
            f"{r['index']:<3}{r['file'][:24]:<24}{r['size_mb']:>6}{rp.get('pages', 0):>5}"
            f"{rp.get('chars_nospace', 0):>8}{rm.get('chars_nospace', 0):>9}{keep:>8}"
            f"{r.get('md_stats', {}).get('chars', 0):>8}{c.get('count', 0):>5}"
            f"{rp.get('empty_or_blank_pages', 0):>5}  {';'.join(r.get('warnings', []))[:30]}"
        )

    print("\n注：pypdf / PyMuPDF 两列是「去空白字符数」，一致度接近 100% 说明 pypdf 并不丢字；")
    print("    两者的差异在版面与顺序，不在字符数量。md字 为处理后 Markdown 的字符数。")

    print()
    for r in rows:
        if "noise" in r:
            print(
                f"#{r['index']:<3}{r['file'][:26]:<28} 预处理丢弃={r.get('preprocess', {}).get('dropped_ratio'):<6} "
                f"纯数字残行={r['noise']['line_start_digit_only']:<4} 残留引文={r['noise']['year_citation_hits']:<4} "
                f"参考文献字样={r['noise']['has_references_word']}"
            )


if __name__ == "__main__":
    main()
