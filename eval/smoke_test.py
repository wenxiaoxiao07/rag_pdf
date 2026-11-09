"""云端装完环境后的冒烟测试（单篇，几十秒）。

用法：
    python eval/smoke_test.py                 # 自动挑 data/ 里最小的 PDF
    python eval/smoke_test.py 某文件名.pdf
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

from utils.read_utils.pdf_parsers import docling_available, parse_pdf


def main() -> None:
    data_dir = ROOT / "data"
    if len(sys.argv) > 1:
        pdf = Path(sys.argv[1])
        if not pdf.is_absolute():
            pdf = data_dir / pdf
    else:
        candidates = sorted(data_dir.glob("*.pdf"), key=lambda p: p.stat().st_size)
        if not candidates:
            raise SystemExit(f"{data_dir} 里没有 PDF")
        pdf = candidates[0]

    print(f"环境：docling 可用 = {docling_available()}")
    try:
        import torch

        print(f"      torch {torch.__version__}  CUDA {torch.cuda.is_available()}"
              + (f"  {torch.cuda.get_device_name(0)}" if torch.cuda.is_available() else ""))
    except Exception as exc:  # noqa: BLE001
        print(f"      torch 不可用：{exc}")

    print(f"解析：{pdf.name}（{pdf.stat().st_size / 1024 / 1024:.2f} MB）")
    started = time.perf_counter()
    result = parse_pdf(pdf)
    elapsed = time.perf_counter() - started

    print(f"耗时：{elapsed:.1f}s")
    print(f"解析器：{result.parser_used or '-'}   页数：{len(result.pages)}")
    if result.notes:
        print(f"提示：{result.notes}")
    if result.warnings:
        print(f"告警：{result.warnings}")
    if result.pages:
        headings = sum(
            1 for line in result.pages[0].text.splitlines() if line.lstrip().startswith("#")
        )
        print(f"第 1 页标题行数：{headings}")
        print("--- 第 1 页前 500 字 ---")
        print(result.pages[0].text[:500])


if __name__ == "__main__":
    main()
