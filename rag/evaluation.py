"""RAG 评测核心（无模型依赖）。

- 归一化/解析 `rag/eval_queries.jsonl`
- 别名 sidecar 校验
- paper/section → gold chunk 映射
- 检索指标（paper/section hit、recall、MRR、noise）
- 生成指标（引用相关性、拒答、reference 粗略重叠）

不 import torch/transformers/Retriever/answer_service，便于单测和 --validate-only。
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from . import index_store
from .diagnostics import FRONT, TABLE, TEXT


REQUIRED_KEYS = (
    "query",
    "expected_paper",
    "expected_section",
    "type",
    "reference_answer",
    "page",
    "difficulty",
    "answerable",
)
TYPE_VALUES = {"technical", "paper_level", "comparison"}
DIFFICULTY_VALUES = {"easy", "medium", "hard"}
NEGATIVE_SENTINELS = {"N/A", "N/A（该文未涉及）"}

_ABSTRACT_LABELS = re.compile(r"^(摘要|abstract)\s*[:：]?\s*$", re.I)
_BACK_MATTER_LABELS = re.compile(
    r"^(参考文献|references?|致谢|acknowledg(?:e)?ments?|附录|appendix)\s*$", re.I
)
_JOURNAL_TOKENS = re.compile(
    r"学报|JOURNAL\s+OF|USENIX|ADVANCED\s+COMPUTING\s+SYSTEMS\s+ASSOCIATION|Proceedings",
    re.I,
)
_CHUNK_ID = re.compile(r"^.+:p\d{4}(?::s\d{4})?$")
_ABSTAIN_SOFT = re.compile(
    r"(无法回答|无法依据|无法提供|不能回答|未涉及|未覆盖|不涉及|"
    r"并未(?:明确)?(?:给出|提及|提到|涉及|覆盖|说明|提供)|"
    r"未(?:明确)?(?:给出|提及|提到|涉及|覆盖|说明|提供)|"
    r"没有(?:明确|直接)?(?:给出|提及|提到|涉及|出现|提供)|"
    r"缺少|无答案|不足以回答|文中没有)"
)
_ABSTAIN_EXACT = "根据当前检索内容无法回答"


class EvalError(RuntimeError):
    pass


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def query_id_for_line(line_no: int) -> str:
    return f"q{line_no:03d}"


def load_queries(path: str | Path) -> list[dict[str, Any]]:
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    queries: list[dict[str, Any]] = []
    for line_no, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError as exc:
            raise EvalError(f"eval_queries.jsonl 第 {line_no} 行 JSON 无效：{exc}") from exc
        if not isinstance(payload, dict):
            raise EvalError(f"eval_queries.jsonl 第 {line_no} 行不是 JSON 对象")
        payload["id"] = query_id_for_line(line_no)
        payload["line"] = line_no
        payload["query_sha256"] = sha256_text(str(payload.get("query") or "").strip())
        queries.append(payload)
    return queries


def load_aliases(path: str | Path) -> dict[str, Any]:
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise EvalError(f"读取别名文件失败：{exc}") from exc
    if not isinstance(payload, dict):
        raise EvalError("别名文件必须是 JSON 对象")
    return payload


def load_index(index_dir: str | Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """读取 manifest 与 chunks；与 Retriever 共用同一份加载逻辑。"""

    try:
        return index_store.load_records(Path(index_dir))
    except FileNotFoundError as exc:
        raise EvalError(str(exc)) from exc


def normalize_paper(value: Any) -> str:
    text = unicodedata.normalize("NFKC", str(value or "")).strip()
    return re.sub(r"\.pdf$", "", text, flags=re.I).strip()


def normalize_section(value: Any) -> str:
    text = unicodedata.normalize("NFKC", str(value or ""))
    text = re.sub(r"[‐-―−－]", "-", text)
    text = re.sub(r"\s+", "", text)
    return text.casefold()


def section_leaf(section_path: Any) -> str:
    parts = [part.strip() for part in re.split(r">|＞", str(section_path or "")) if part.strip()]
    return parts[-1] if parts else ""


def section_keys(record: dict[str, Any]) -> set[str]:
    keys: set[str] = set()
    section = normalize_section(record.get("section"))
    leaf = normalize_section(section_leaf(record.get("section_path")))
    if section:
        keys.add(section)
    if leaf:
        keys.add(leaf)
    return keys


def resolve_paper(query: dict[str, Any], paper_ids: set[str]) -> str | None:
    if not query.get("answerable"):
        return None
    expected = str(query.get("expected_paper") or "").strip()
    if not expected or expected in NEGATIVE_SENTINELS:
        return None
    stem = normalize_paper(expected)
    if stem in paper_ids:
        return stem
    normalized = {normalize_paper(pid): pid for pid in paper_ids}
    return normalized.get(normalize_paper(stem))


def _page_status(query: dict[str, Any], gold: list[dict[str, Any]], page_notes: dict[str, Any]) -> str:
    note = page_notes.get(query["id"])
    if note and note.get("status") == "secondary_mismatch":
        return "mismatch"
    page = query.get("page")
    if page is None or not gold:
        return "unknown"
    for record in gold:
        start, end = record.get("page_start"), record.get("page_end")
        if isinstance(start, int) and isinstance(end, int) and start <= page <= end:
            return "ok"
    return "mismatch"


def map_gold_sets(
    queries: list[dict[str, Any]],
    records: list[dict[str, Any]],
    aliases: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    paper_ids = {str(record.get("paperId") or "") for record in records}
    by_paper: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_id = {str(record.get("chunkId")): record for record in records}
    for record in records:
        by_paper[str(record.get("paperId") or "")].append(record)

    section_aliases = aliases.get("section_aliases") or aliases.get("aliases") or {}
    page_notes = aliases.get("page_notes") or {}
    result: dict[str, dict[str, Any]] = {}

    for query in queries:
        query_id = query["id"]
        gold: list[dict[str, Any]] = []
        mode = "negative" if not query.get("answerable") else "unresolved"
        # negative 也可能点名真实论文（用于诊断）；gold 仍保持为空。
        paper_id = resolve_paper({**query, "answerable": True}, paper_ids)

        if query.get("answerable"):
            alias = section_aliases.get(query_id)
            if alias is not None:
                expected_hash = alias.get("query_sha256")
                if expected_hash and expected_hash != query.get("query_sha256"):
                    raise EvalError(f"{query_id} 的别名 query_sha256 与当前评测集不一致")
                for chunk_id in alias.get("chunk_ids") or []:
                    record = by_id.get(str(chunk_id))
                    if record is None:
                        raise EvalError(f"{query_id} 的别名 chunk 不存在：{chunk_id}")
                    gold.append(record)
                mode = "alias"
            elif paper_id:
                candidates = by_paper.get(paper_id, [])
                raw_section = str(query.get("expected_section") or "").strip()
                exact = [record for record in candidates if str(record.get("section") or "").strip() == raw_section]
                if exact:
                    gold = exact
                    mode = "exact"
                else:
                    needle = normalize_section(raw_section)
                    normalized = [record for record in candidates if needle in section_keys(record)]
                    if normalized:
                        gold = normalized
                        mode = "normalized"

        gold_ids = [str(record.get("chunkId")) for record in gold]
        gold_parent_ids = sorted(
            {
                str(record.get("parent_chunk_id") or record.get("chunkId"))
                for record in gold
            }
        )
        result[query_id] = {
            "query_id": query_id,
            "paper_id": paper_id,
            "gold_chunk_ids": gold_ids,
            "gold_parent_ids": gold_parent_ids,
            "match_mode": mode,
            "page_status": _page_status(query, gold, page_notes),
            "gold_pages": sorted(
                {
                    page
                    for record in gold
                    for page in (record.get("page_start"), record.get("page_end"))
                    if isinstance(page, int)
                }
            ),
            "page_note": page_notes.get(query_id),
        }
    return result


def validate_eval_set(
    queries: list[dict[str, Any]],
    records: list[dict[str, Any]],
    manifest: dict[str, Any],
    aliases: dict[str, Any],
    gold_map: dict[str, dict[str, Any]],
    *,
    eval_path: str | Path,
    strict: bool = False,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    paper_ids = {str(record.get("paperId") or "") for record in records}
    chunk_ids = [str(record.get("chunkId") or "") for record in records]

    if len(chunk_ids) != len(set(chunk_ids)):
        errors.append("index 存在重复 chunkId")
    if manifest.get("chunk_count") is not None and int(manifest["chunk_count"]) != len(records):
        errors.append(f"manifest.chunk_count={manifest['chunk_count']} 与 chunks.jsonl={len(records)} 不一致")
    if manifest.get("paper_count") is not None and int(manifest["paper_count"]) != len(paper_ids):
        errors.append(f"manifest.paper_count={manifest['paper_count']} 与 paperId 数={len(paper_ids)} 不一致")

    source_hash = aliases.get("source_sha256")
    actual_source_hash = sha256_file(eval_path)
    if source_hash and source_hash != actual_source_hash:
        errors.append("eval_aliases.source_sha256 与当前 eval_queries.jsonl 不一致，别名文件已过期")

    seen_queries: dict[str, str] = {}
    seen_pairs: set[tuple[str, str]] = set()
    type_counts: Counter[str] = Counter()
    difficulty_counts: Counter[str] = Counter()
    answerable_count = 0
    negative_count = 0
    paper_mapped = 0
    real_paper_total = 0
    negative_sentinels = Counter()

    valid_ids = {query["id"] for query in queries}
    for query_id in (aliases.get("section_aliases") or aliases.get("aliases") or {}):
        if query_id not in valid_ids:
            errors.append(f"别名 {query_id} 不存在于评测集")
    for query_id, note in (aliases.get("page_notes") or {}).items():
        if query_id not in valid_ids:
            errors.append(f"page_note {query_id} 不存在于评测集")

    for query in queries:
        extra = set(query) - set(REQUIRED_KEYS) - {"id", "line", "query_sha256"}
        if extra:
            message = f"{query['id']} 含额外字段：{sorted(extra)}"
            (errors if strict else warnings).append(message)
        missing = [key for key in REQUIRED_KEYS if key not in query]
        if missing:
            errors.append(f"{query['id']} 缺少字段：{missing}")
            continue
        text = str(query.get("query") or "").strip()
        if not text:
            errors.append(f"{query['id']} query 为空")
        normalized_query = normalize_section(text)
        if normalized_query in seen_queries:
            errors.append(f"{query['id']} 与 {seen_queries[normalized_query]} query 重复")
        seen_queries[normalized_query] = query["id"]
        pair = (normalized_query, normalize_paper(query.get("expected_paper")))
        if pair in seen_pairs:
            warnings.append(f"{query['id']} 的 (query, expected_paper) 与前面重复")
        seen_pairs.add(pair)

        query_type = str(query.get("type") or "")
        if query_type not in TYPE_VALUES:
            errors.append(f"{query['id']} type 非法：{query_type}")
        type_counts[query_type] += 1
        difficulty = str(query.get("difficulty") or "")
        if difficulty not in DIFFICULTY_VALUES:
            errors.append(f"{query['id']} difficulty 非法：{difficulty}")
        difficulty_counts[difficulty] += 1
        answerable = query.get("answerable")
        if not isinstance(answerable, bool):
            errors.append(f"{query['id']} answerable 必须是 bool")
            continue
        page = query.get("page")
        if answerable and page is None:
            errors.append(f"{query['id']} answerable=true 但 page 为空")
        if not answerable and page is not None:
            message = f"{query['id']} negative 但 page 非空"
            (errors if strict else warnings).append(message)
        if answerable:
            answerable_count += 1
        else:
            negative_count += 1
            section = str(query.get("expected_section") or "")
            if section in NEGATIVE_SENTINELS:
                negative_sentinels[section] += 1
            elif not section.upper().startswith("N/A"):
                warnings.append(f"{query['id']} negative 的 expected_section 不是 N/A 哨兵")
        expected_paper = str(query.get("expected_paper") or "")
        if expected_paper and expected_paper not in NEGATIVE_SENTINELS:
            real_paper_total += 1
            if resolve_paper({**query, "answerable": True}, paper_ids) is not None:
                paper_mapped += 1
            else:
                errors.append(f"{query['id']} expected_paper 无法映射到 paperId：{expected_paper}")

        gold = gold_map.get(query["id"], {})
        if answerable:
            if not gold.get("gold_chunk_ids"):
                errors.append(f"{query['id']} answerable 但没有 gold chunks（{gold.get('match_mode')}）")
            if gold.get("match_mode") == "negative":
                errors.append(f"{query['id']} 状态矛盾：answerable 但 gold mapping 为 negative")
        else:
            if gold.get("gold_chunk_ids"):
                errors.append(f"{query['id']} negative 却有 gold chunks")
        alias = (aliases.get("section_aliases") or aliases.get("aliases") or {}).get(query["id"])
        if alias:
            expected_hash = alias.get("query_sha256")
            if expected_hash and expected_hash != query.get("query_sha256"):
                errors.append(f"{query['id']} 别名 query_sha256 不一致")
        for chunk_id in gold.get("gold_chunk_ids") or []:
            record = next((record for record in records if record.get("chunkId") == chunk_id), None)
            if record is None:
                errors.append(f"{query['id']} gold chunk 不存在：{chunk_id}")
            elif gold.get("paper_id") and record.get("paperId") != gold["paper_id"]:
                errors.append(f"{query['id']} gold chunk 不属于预期论文：{chunk_id}")

    gold_hist: Counter[int] = Counter()
    multi_chunk = 0
    page_mismatches: list[str] = []
    mode_counts: Counter[str] = Counter()
    for query in queries:
        gold = gold_map.get(query["id"], {})
        ids = gold.get("gold_chunk_ids") or []
        if query.get("answerable"):
            mode_counts[gold.get("match_mode", "unresolved")] += 1
            gold_hist[len(ids)] += 1
            if len(ids) > 1:
                multi_chunk += 1
            if gold.get("page_status") == "mismatch":
                page_mismatches.append(query["id"])

    unused_aliases = sorted(
        set((aliases.get("section_aliases") or aliases.get("aliases") or {})) - valid_ids
    )
    for query_id in unused_aliases:
        errors.append(f"别名 {query_id} 没有对应 query")

    stats = {
        "total": len(queries),
        "answerable": answerable_count,
        "negatives": negative_count,
        "types": dict(type_counts),
        "difficulties": dict(difficulty_counts),
        "paper_mapped": paper_mapped,
        "real_paper_total": real_paper_total,
        "sections": {
            "exact": mode_counts.get("exact", 0),
            "normalized": mode_counts.get("normalized", 0),
            "alias": mode_counts.get("alias", 0),
            "unresolved": mode_counts.get("unresolved", 0),
            "mapped": answerable_count - mode_counts.get("unresolved", 0),
        },
        "gold_histogram": dict(sorted(gold_hist.items())),
        "multi_chunk": multi_chunk,
        "max_gold_size": max(gold_hist) if gold_hist else 0,
        "page_mismatches": sorted(page_mismatches),
        "negative_sentinels": dict(negative_sentinels),
        "negatives_with_real_paper": sum(
            1
            for query in queries
            if not query.get("answerable")
            and str(query.get("expected_paper") or "") not in NEGATIVE_SENTINELS
        ),
        "index": {
            "chunk_count": len(records),
            "parent_count": manifest.get("parent_count"),
            "paper_count": len(paper_ids),
            "index_version": manifest.get("index_version"),
            "chunker_versions": manifest.get("chunker_versions"),
            "dim": manifest.get("dim"),
            "backend": manifest.get("backend"),
            "model": manifest.get("model_path"),
        },
    }
    return {"ok": not errors, "errors": errors, "warnings": warnings, "stats": stats}


def noise_flags(record: dict[str, Any]) -> tuple[str, ...]:
    content = str(record.get("content") or "")
    section = str(record.get("section") or "")
    section_norm = normalize_section(section)
    page = record.get("page_start")
    flags: set[str] = set()

    if not TEXT.search(content):
        flags.add("image")
    if FRONT.search(content):
        flags.add("front_matter")
    if page == 1 and _JOURNAL_TOKENS.search(section + " " + content[:200]):
        flags.add("front_matter")
    if len(TABLE.findall(content)) >= 3:
        flags.add("table")
    if page == 1 and _ABSTRACT_LABELS.match(section_norm):
        flags.add("abstract")
    if _BACK_MATTER_LABELS.match(section_norm):
        flags.add("back_matter")
    if page == 1:
        title = normalize_section(record.get("title"))
        if title and section_norm and (
            title == section_norm
            or title in section_norm
            or section_norm in title
            or SequenceMatcher(None, title, section_norm).ratio() >= 0.8
        ):
            flags.add("title")
    return tuple(sorted(flags))


def _first_gold_rank(ranked: list[dict[str, Any]], gold_set: set[str], limit: int = 10) -> int | None:
    for rank, record in enumerate(ranked[:limit], start=1):
        if str(record.get("chunkId")) in gold_set:
            return rank
    return None


def retrieval_metrics(
    query: dict[str, Any],
    ranked: list[dict[str, Any]],
    gold_ids: list[str],
    ks: list[int],
) -> dict[str, Any]:
    gold_set = set(gold_ids)
    gold_parent_set = set(query.get("gold_parent_ids") or gold_ids)
    expected_paper = query.get("expected_paper_id")
    result: dict[str, Any] = {
        "fetched": len(ranked),
        "top1_score": float(ranked[0]["score"]) if ranked else None,
        "mrr@10": (1.0 / rank if (rank := _first_gold_rank(ranked, gold_set)) else 0.0),
        "gold_exact_recalled": None,
        "top": [],
    }
    for record in ranked:
        chunk_id = str(record.get("chunkId"))
        result["top"].append(
            {
                "chunkId": chunk_id,
                "paperId": record.get("paperId"),
                "section": record.get("section"),
                "page_start": record.get("page_start"),
                "page_end": record.get("page_end"),
                "score": float(record.get("score") or 0.0),
                "is_gold": chunk_id in gold_set,
                "noise": list(noise_flags(record)),
            }
        )
    for k in ks:
        top = ranked[:k]
        gold_hits = [r for r in top if str(r.get("chunkId")) in gold_set]
        parent_hits = {
            str(r.get("parent_chunk_id") or r.get("chunkId")) for r in top
        } & gold_parent_set
        flags = [noise_flags(r) for r in top]
        non_gold_flags = [f for r, f in zip(top, flags) if str(r.get("chunkId")) not in gold_set]
        result[f"paper_hit@{k}"] = bool(
            expected_paper and any(str(r.get("paperId")) == expected_paper for r in top)
        )
        result[f"section_hit@{k}"] = bool(gold_hits)
        result[f"parent_hit@{k}"] = bool(parent_hits)
        result[f"chunk_recall@{k}"] = len(gold_hits) / len(gold_set) if gold_set else None
        result[f"parent_recall@{k}"] = len(parent_hits) / len(gold_parent_set) if gold_parent_set else None
        result[f"full_section_recall@{k}"] = bool(gold_set) and len(gold_hits) == len(gold_set)
        result[f"noise@{k}"] = sum(1 for f in non_gold_flags if f) / max(k, 1)
        result[f"noise_raw@{k}"] = sum(1 for f in flags if f) / max(k, 1)
        result[f"noise_flags@{k}"] = dict(Counter(flag for f in flags for flag in f))
    return result


def negative_retrieval_stats(query: dict[str, Any], ranked: list[dict[str, Any]], ks: list[int]) -> dict[str, Any]:
    expected_paper = query.get("expected_paper_id")
    scores = [float(record.get("score") or 0.0) for record in ranked]
    stats: dict[str, Any] = {
        "top1_score": scores[0] if scores else None,
        "avg_score": sum(scores) / len(scores) if scores else None,
        "max_score": max(scores) if scores else None,
        "named_paper_in_topk": bool(expected_paper and any(str(r.get("paperId")) == expected_paper for r in ranked)),
        "noise_raw": {
            k: sum(1 for record in ranked[:k] if noise_flags(record)) / max(k, 1) for k in ks
        },
    }
    return stats


def abstention_flags(answer: str) -> dict[str, bool]:
    text = str(answer or "")
    return {
        "exact": _ABSTAIN_EXACT in text,
        "soft": bool(_ABSTAIN_SOFT.search(text)),
    }


def _normalise_reference(text: str) -> str:
    text = unicodedata.normalize("NFKC", str(text or "")).casefold()
    return re.sub(r"[^\w一-鿿%\.]", "", text)


def _f1(pred_counts: Counter, ref_counts: Counter) -> float:
    overlap = sum((pred_counts & ref_counts).values())
    pred_total = sum(pred_counts.values())
    ref_total = sum(ref_counts.values())
    if not pred_total or not ref_total:
        return 0.0
    precision = overlap / pred_total
    recall = overlap / ref_total
    return 2 * precision * recall / (precision + recall) if precision + recall else 0.0


def reference_overlap(answer: str, reference: str) -> dict[str, float]:
    pred = _normalise_reference(answer)
    ref = _normalise_reference(reference)
    char_f1 = _f1(Counter(pred), Counter(ref))
    token_pattern = re.compile(r"[a-z]+|\d+|[一-鿿]")
    token_f1 = _f1(Counter(token_pattern.findall(pred)), Counter(token_pattern.findall(ref)))
    return {"ref_char_f1": char_f1, "ref_token_f1": token_f1}


def generation_metrics(
    query: dict[str, Any],
    result: Any,
    gold_ids: list[str],
    records_by_id: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    answer = str(getattr(result, "answer", "") or "")
    raw_citations = [str(item) for item in getattr(result, "citations", []) or []]
    citations = [item for item in raw_citations if _CHUNK_ID.match(item)]
    invalid_raw = [str(item) for item in getattr(result, "invalid_citations", []) or []]
    invalid = [item for item in invalid_raw if _CHUNK_ID.match(item)]
    gold_set = set(gold_ids)
    cited_gold = [item for item in citations if item in gold_set]
    expected_paper = query.get("expected_paper_id")
    cited_paper = [
        item
        for item in citations
        if records_by_id.get(item, {}).get("paperId") == expected_paper
    ]
    abstained = abstention_flags(answer)
    reference = str(query.get("reference_answer") or "")
    return {
        "answer_chars": len(answer),
        "cited_chunk_ids": citations,
        "invalid_chunk_ids": invalid,
        "citation_precision_gold": len(cited_gold) / len(citations) if citations else 0.0,
        "citation_recall_gold": len(cited_gold) / len(gold_set) if gold_set else 0.0,
        "citation_hit_gold": bool(cited_gold),
        "citation_precision_paper": len(cited_paper) / len(citations) if citations else 0.0,
        "invalid_citation_rate": len(invalid) / len(citations) if citations else 0.0,
        "abstained_exact": abstained["exact"],
        "abstained_soft": abstained["soft"],
        "spurious_citation": bool(citations),
        "reference": reference_overlap(answer, reference),
        "retrieved": getattr(result, "retrieved", None),
        "context_chars": getattr(result, "context_chars", None),
        "answer": answer,
        "raw_citations": raw_citations,
        "raw_invalid_citations": invalid_raw,
    }


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _aggregate_group(records: list[dict[str, Any]], ks: list[int]) -> dict[str, Any]:
    result: dict[str, Any] = {"n": len(records)}
    for k in ks:
        for metric in (
            "paper_hit",
            "section_hit",
            "parent_hit",
            "chunk_recall",
            "parent_recall",
            "full_section_recall",
            "noise",
            "noise_raw",
        ):
            key = f"{metric}@{k}"
            values = [
                record["retrieval"][key]
                for record in records
                if record.get("retrieval") and record["retrieval"].get(key) is not None
            ]
            if metric in {"paper_hit", "section_hit", "parent_hit", "full_section_recall"}:
                result[key] = _mean([1.0 if value else 0.0 for value in values])
            else:
                result[key] = _mean([float(value) for value in values])
    for key in ("mrr@10", "top1_score"):
        values = [
            float(record["retrieval"][key])
            for record in records
            if record.get("retrieval") and record["retrieval"].get(key) is not None
        ]
        result[key] = _mean(values)
    return result


def aggregate_retrieval(per_query: list[dict[str, Any]], ks: list[int]) -> dict[str, Any]:
    answerable = [item for item in per_query if item.get("answerable") and item.get("retrieval")]
    negatives = [item for item in per_query if not item.get("answerable") and item.get("retrieval")]
    by_type: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_difficulty: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in answerable:
        by_type[str(item.get("type"))].append(item)
        by_difficulty[str(item.get("difficulty"))].append(item)
    negative_stats = {
        "count": len(negatives),
        "avg_top1_score": _mean([float(item["retrieval"]["top1_score"]) for item in negatives if item["retrieval"].get("top1_score") is not None]),
        "avg_score": _mean([float(item["retrieval"]["avg_score"]) for item in negatives if item["retrieval"].get("avg_score") is not None]),
        "named_paper_in_topk_rate": _mean([1.0 if item["retrieval"].get("named_paper_in_topk") else 0.0 for item in negatives]),
        "noise_raw": {
            k: _mean([float(item["retrieval"]["noise_raw"].get(k, 0.0)) for item in negatives])
            for k in ks
        },
    }
    return {
        "answerable": _aggregate_group(answerable, ks),
        "by_type": {key: _aggregate_group(value, ks) for key, value in sorted(by_type.items())},
        "by_difficulty": {key: _aggregate_group(value, ks) for key, value in sorted(by_difficulty.items())},
        "negatives": negative_stats,
    }


def aggregate_generation(per_query: list[dict[str, Any]]) -> dict[str, Any]:
    answered = [item for item in per_query if item.get("generation") and item.get("generation", {}).get("status") == "ok"]
    answerable = [item for item in answered if item.get("answerable")]
    negatives = [item for item in answered if not item.get("answerable")]
    metrics = [
        "citation_precision_gold",
        "citation_recall_gold",
        "citation_precision_paper",
        "invalid_citation_rate",
        "ref_char_f1",
        "ref_token_f1",
        "answer_chars",
        "context_chars",
        "latency_ms",
    ]
    aggregate: dict[str, Any] = {
        "total": len(per_query),
        "answered": len(answered),
        "errors": len(per_query) - len(answered),
        "coverage": len(answered) / len(per_query) if per_query else 0.0,
        "answerable_n": len(answerable),
        "negative_n": len(negatives),
    }
    for metric in metrics:
        values = []
        for item in answerable:
            generation = item["generation"]
            if metric in {"ref_char_f1", "ref_token_f1"}:
                value = generation.get("reference", {}).get(metric)
            else:
                value = generation.get(metric)
            if value is not None:
                values.append(float(value))
        aggregate[metric] = _mean(values)
    aggregate["citation_hit_gold_rate"] = _mean(
        [1.0 if item["generation"].get("citation_hit_gold") else 0.0 for item in answerable]
    )
    aggregate["negative_abstention_soft_rate"] = _mean(
        [1.0 if item["generation"].get("abstained_soft") else 0.0 for item in negatives]
    )
    aggregate["negative_abstention_exact_rate"] = _mean(
        [1.0 if item["generation"].get("abstained_exact") else 0.0 for item in negatives]
    )
    aggregate["answerable_abstention_soft_rate"] = _mean(
        [1.0 if item["generation"].get("abstained_soft") else 0.0 for item in answerable]
    )
    aggregate["negative_spurious_citation_rate"] = _mean(
        [1.0 if item["generation"].get("spurious_citation") else 0.0 for item in negatives]
    )
    return aggregate
