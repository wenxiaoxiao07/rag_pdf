"""分析 RAG baseline 的 bad cases（只读）。

用法：
    python eval/analyze_bad_cases.py \
      --run-dir eval/rag_results/v10_baseline_8b_4bit \
      --output doc/bad_cases_v10_8b_4bit.md
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _first_gold_rank(top: list[dict[str, Any]], gold: set[str]) -> int | None:
    for rank, record in enumerate(top, start=1):
        if str(record.get("chunkId")) in gold:
            return rank
    return None


def _flags(item: dict[str, Any]) -> list[str]:
    generation = item.get("generation") or {}
    retrieval = item.get("retrieval") or {}
    flags: list[str] = []

    if item.get("answerable"):
        if retrieval.get("section_hit@5") is False:
            flags.append("retrieval_miss@5")
        if retrieval.get("section_hit@10") is False:
            flags.append("retrieval_miss@10")
        if generation.get("abstained_soft"):
            flags.append("false_abstention")
        if generation.get("citation_precision_gold") == 0:
            flags.append("zero_gold_precision")
        elif (generation.get("citation_precision_gold") or 1.0) < 0.5:
            flags.append("low_citation_precision")
        if (generation.get("citation_recall_gold") or 1.0) < 0.5:
            flags.append("low_citation_recall")
        if not generation.get("cited_chunk_ids"):
            flags.append("no_citation")
    else:
        if generation.get("cited_chunk_ids"):
            flags.append("negative_with_citation")
        if generation.get("abstained_soft"):
            flags.append("negative_abstained_soft")
        else:
            flags.append("negative_no_abstention")

    if generation.get("invalid_chunk_ids"):
        flags.append("invalid_citation")
    if (generation.get("citation_precision_paper") or 1.0) < 1.0:
        flags.append("citation_paper_mismatch")
    if (generation.get("answer_chars") or 0) < 100 and item.get("answerable"):
        flags.append("short_answer")
    reference = generation.get("reference") or {}
    if (reference.get("ref_char_f1") or 1.0) < 0.2 and item.get("answerable"):
        flags.append("low_ref_f1")
    return flags


def analyze(run_dir: Path) -> list[dict[str, Any]]:
    retrieval_path = run_dir / "retrieval.json"
    answers_path = run_dir / "answers.jsonl"
    if not retrieval_path.is_file() or not answers_path.is_file():
        raise FileNotFoundError(f"{run_dir} 缺少 retrieval.json 或 answers.jsonl")

    retrieval = json.loads(retrieval_path.read_text(encoding="utf-8"))
    answers = {str(item["id"]): item for item in _load_jsonl(answers_path)}
    rows: list[dict[str, Any]] = []
    for item in retrieval.get("per_query") or []:
        query_id = str(item["id"])
        answer = answers.get(query_id, {})
        merged = {**item, "generation": answer.get("generation")}
        rows.append({**merged, "flags": _flags(merged)})
    return rows


def _fmt(value: Any, digits: int = 3) -> str:
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def _answer_excerpt(answer: str, limit: int = 260) -> str:
    text = " ".join(str(answer or "").split())
    return text if len(text) <= limit else text[:limit] + "…"


def render(rows: list[dict[str, Any]]) -> str:
    flag_counts: Counter[str] = Counter(flag for row in rows for flag in row["flags"])
    lines = [
        "# V10 8B 4-bit bad cases",
        "",
        "> 自动分析，后续需要人工复核。",
        "",
        "## 概览",
        "",
        f"- queries: {len(rows)}",
        f"- answerable: {sum(1 for row in rows if row.get('answerable'))}",
        f"- negatives: {sum(1 for row in rows if not row.get('answerable'))}",
        "",
        "| flag | count |",
        "|---|---:|",
    ]
    for flag, count in flag_counts.most_common():
        lines.append(f"| {flag} | {count} |")

    flagged = [row for row in rows if row["flags"]]
    lines += [
        "",
        "## 有问题的 query",
        "",
        "| id | type | answerable | hit@5 | hit@10 | gold_rank | cite_p | cite_r | abstain | chars | flags |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for row in flagged:
        generation = row.get("generation") or {}
        retrieval = row.get("retrieval") or {}
        gold = set(row.get("gold_chunk_ids") or [])
        top = retrieval.get("top") or []
        rank = _first_gold_rank(top, gold) if gold else None
        lines.append(
            "| {id} | {type} | {answerable} | {h5} | {h10} | {rank} | {cp} | {cr} | {abstain} | {chars} | {flags} |".format(
                id=row.get("id"),
                type=row.get("type"),
                answerable="Y" if row.get("answerable") else "N",
                h5=_fmt(retrieval.get("section_hit@5")),
                h10=_fmt(retrieval.get("section_hit@10")),
                rank=rank or "-",
                cp=_fmt(generation.get("citation_precision_gold")),
                cr=_fmt(generation.get("citation_recall_gold")),
                abstain=_fmt(generation.get("abstained_soft")),
                chars=generation.get("answer_chars", "-"),
                flags=", ".join(row["flags"]),
            )
        )

    lines += ["", "## 逐条摘录", ""]
    for row in flagged:
        generation = row.get("generation") or {}
        retrieval = row.get("retrieval") or {}
        lines += [
            f"### {row['id']}",
            "",
            f"- query：{row.get('query')}",
            f"- expected paper：{row.get('expected_paper_id')}",
            f"- expected section：{row.get('expected_section')}",
            f"- gold：{row.get('gold_chunk_ids')}",
            f"- flags：{', '.join(row['flags'])}",
            f"- answer：{_answer_excerpt(generation.get('answer', ''))}",
            f"- citations：{generation.get('cited_chunk_ids')}",
            f"- retrieval top-5：",
        ]
        for index, record in enumerate((retrieval.get("top") or [])[:5], start=1):
            mark = " gold" if str(record.get("chunkId")) in set(row.get("gold_chunk_ids") or []) else ""
            lines.append(
                f"  {index}. {record.get('chunkId')} | {record.get('section')} | "
                f"{record.get('page_start')}-{record.get('page_end')}{mark}"
            )
        lines.append("")

    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="分析 RAG baseline bad cases")
    parser.add_argument("--run-dir", default="eval/rag_results/v10_baseline_8b_4bit")
    parser.add_argument("--output", default="doc/bad_cases_v10_8b_4bit.md")
    args = parser.parse_args()
    rows = analyze(Path(args.run_dir))
    report = render(rows)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(report, encoding="utf-8")
    print(f"wrote {output} ({len(rows)} queries)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
