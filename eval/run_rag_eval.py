"""RAG 评测 CLI：校验、检索指标、生成 baseline。

默认只做校验；显式 --retrieval / --answers / --all 才加载模型。

    python eval/run_rag_eval.py --validate-only
    python eval/run_rag_eval.py --retrieval --top-k 5,10
    python eval/run_rag_eval.py --answers --provider echo --limit 2
    python eval/run_rag_eval.py --all --provider local \
      --model-path /path/to/Qwen3_1.7B --top-k 5,10 --answer-top-k 6
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

from rag import config as rag_config  # noqa: E402
from rag.answer_service import answer_question  # noqa: E402
from rag.evaluation import (  # noqa: E402
    NEGATIVE_SENTINELS,
    aggregate_generation,
    aggregate_retrieval,
    generation_metrics,
    load_aliases,
    load_index,
    load_queries,
    map_gold_sets,
    negative_retrieval_stats,
    retrieval_metrics,
    validate_eval_set,
)
from rag.llm import build_llm_client  # noqa: E402
from rag.retriever import Retriever  # noqa: E402


DEFAULT_QUERIES = ROOT / "rag" / "eval_queries.jsonl"
DEFAULT_ALIASES = ROOT / "rag" / "eval_aliases.json"
DEFAULT_OUTPUT = ROOT / "eval" / "rag_results"


def _parse_ks(raw: str | list[Any]) -> list[int]:
    values: list[int] = []
    tokens = [raw] if isinstance(raw, str) else list(raw)
    for token in tokens:
        for item in str(token).replace(" ", ",").split(","):
            item = item.strip()
            if not item:
                continue
            try:
                value = int(item)
            except ValueError as exc:
                raise argparse.ArgumentTypeError(f"无效 top-k：{item}") from exc
            if value <= 0:
                raise argparse.ArgumentTypeError(f"无效 top-k：{item}")
            values.append(value)
    if not values:
        raise argparse.ArgumentTypeError("至少提供一个 top-k")
    return sorted(set(values))


def _git_info() -> dict[str, Any]:
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True, stderr=subprocess.DEVNULL
        ).strip()
        dirty = bool(
            subprocess.check_output(
                ["git", "status", "--porcelain"], cwd=ROOT, text=True, stderr=subprocess.DEVNULL
            ).strip()
        )
        return {"commit": commit, "dirty": dirty}
    except Exception:  # noqa: BLE001
        return {"commit": "", "dirty": None}


def _provenance(args: argparse.Namespace, manifest: dict[str, Any], queries_path: Path, aliases_path: Path) -> dict[str, Any]:
    return {
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "python": sys.version.split()[0],
        "git": _git_info(),
        "eval_file": str(queries_path),
        "eval_file_sha256": hashlib.sha256(queries_path.read_bytes()).hexdigest(),
        "alias_file": str(aliases_path),
        "alias_file_sha256": hashlib.sha256(aliases_path.read_bytes()).hexdigest(),
        "index_manifest": manifest,
        "config": {
            "top_k": args.top_k,
            "answer_top_k": args.answer_top_k,
            "provider": args.provider,
            "model": args.model,
            "model_path": args.model_path,
            "device": args.device,
            "temperature": args.temperature,
            "max_tokens": args.max_tokens,
            "max_context_chars": args.max_context_chars,
            "neighbors": args.neighbors,
            "limit": args.limit,
            "retrieval_mode": args.retrieval_mode,
            "candidate_k": args.candidate_k,
            "rrf_k": args.rrf_k,
            "bm25_weight": args.bm25_weight,
            "rerank": args.rerank,
            "rerank_model": args.rerank_model,
            "rerank_top_n": args.rerank_top_n,
            "query_instruction": args.query_instruction,
            "load_in_4bit": args.load_in_4bit,
            "device_map": args.device_map,
        },
    }


def _base_query(query: dict[str, Any], gold: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": query["id"],
        "line": query.get("line"),
        "query": query.get("query"),
        "type": query.get("type"),
        "difficulty": query.get("difficulty"),
        "answerable": bool(query.get("answerable")),
        "expected_paper": query.get("expected_paper"),
        "expected_paper_id": gold.get("paper_id"),
        "expected_section": query.get("expected_section"),
        "reference_answer": query.get("reference_answer"),
        "page": query.get("page"),
        "page_status": gold.get("page_status"),
        "gold_chunk_ids": gold.get("gold_chunk_ids") or [],
        "gold_match_mode": gold.get("match_mode"),
        "gold_pages": gold.get("gold_pages") or [],
        "page_note": gold.get("page_note"),
    }


def _selected(queries: list[dict[str, Any]], args: argparse.Namespace) -> list[dict[str, Any]]:
    result = queries
    if args.ids:
        wanted = {item.strip() for item in args.ids.split(",") if item.strip()}
        result = [query for query in result if query["id"] in wanted]
    if args.types:
        wanted = {item.strip() for item in args.types.split(",") if item.strip()}
        result = [query for query in result if query.get("type") in wanted]
    if args.limit:
        result = result[: args.limit]
    return result


def _run_retrieval(
    queries: list[dict[str, Any]],
    gold_map: dict[str, dict[str, Any]],
    retriever: Retriever,
    ks: list[int],
    fetched_k: int,
) -> list[dict[str, Any]]:
    records = []
    for index, query in enumerate(queries, start=1):
        gold = gold_map[query["id"]]
        started = time.perf_counter()
        try:
            ranked = retriever.search(query["query"], top_k=fetched_k)
            latency_ms = (time.perf_counter() - started) * 1000
            metric_query = {
                **query,
                "expected_paper_id": gold.get("paper_id"),
                "gold_parent_ids": gold.get("gold_parent_ids") or [],
            }
            if query.get("answerable"):
                metrics = retrieval_metrics(metric_query, ranked, gold.get("gold_chunk_ids") or [], ks)
            else:
                metrics = negative_retrieval_stats(metric_query, ranked, ks)
            item = _base_query(query, gold)
            item["retrieval"] = {**metrics, "latency_ms": round(latency_ms, 2)}
            records.append(item)
        except Exception as exc:  # noqa: BLE001
            item = _base_query(query, gold)
            item["retrieval"] = {"status": "error", "error": f"{type(exc).__name__}: {exc}"}
            records.append(item)
        if index % 10 == 0 or index == len(queries):
            print(f"  retrieval {index}/{len(queries)}", flush=True)
    return records


def _run_answers(
    queries: list[dict[str, Any]],
    gold_map: dict[str, dict[str, Any]],
    retriever: Retriever,
    client: Any,
    args: argparse.Namespace,
    output_dir: Path,
) -> list[dict[str, Any]]:
    records = []
    records_by_id = {str(record.get("chunkId")): record for record in retriever.records}
    answers_path = output_dir / "answers.jsonl"
    with answers_path.open("w", encoding="utf-8") as handle:
        for index, query in enumerate(queries, start=1):
            gold = gold_map[query["id"]]
            started = time.perf_counter()
            try:
                result = answer_question(
                    retriever,
                    client,
                    query["query"],
                    top_k=args.answer_top_k,
                    neighbors=args.neighbors,
                    use_parents=not args.no_parents,
                    max_context_chars=args.max_context_chars,
                    temperature=args.temperature,
                    max_tokens=args.max_tokens,
                )
                latency_ms = (time.perf_counter() - started) * 1000
                generation = generation_metrics(
                    {**query, "expected_paper_id": gold.get("paper_id")},
                    result,
                    gold.get("gold_chunk_ids") or [],
                    records_by_id,
                )
                generation["status"] = "ok"
                generation["latency_ms"] = round(latency_ms, 2)
                if args.save_context:
                    generation["context"] = result.context
                item = _base_query(query, gold)
                item["generation"] = generation
            except Exception as exc:  # noqa: BLE001
                item = _base_query(query, gold)
                item["generation"] = {
                    "status": "error",
                    "error": f"{type(exc).__name__}: {exc}",
                    "latency_ms": round((time.perf_counter() - started) * 1000, 2),
                }
            records.append(item)
            handle.write(json.dumps(item, ensure_ascii=False) + "\n")
            handle.flush()
            if index % 5 == 0 or index == len(queries):
                print(f"  answers {index}/{len(queries)}", flush=True)
    return records


def _render_summary(payload: dict[str, Any], ks: list[int]) -> str:
    provenance = payload.get("provenance") or {}
    validation = payload.get("validation") or {}
    stats = validation.get("stats") or {}
    retrieval = payload.get("retrieval")
    generation = payload.get("generation")
    lines = [
        "# RAG 评测 Baseline",
        "",
        f"- 创建时间：{provenance.get('created_at', '-')}",
        f"- Git：{provenance.get('git', {})}",
        f"- Eval SHA256：`{provenance.get('eval_file_sha256', '-')}`",
        f"- Alias SHA256：`{provenance.get('alias_file_sha256', '-')}`",
        f"- Index manifest：`{json.dumps(provenance.get('index_manifest', {}), ensure_ascii=False)}`",
        "",
        "## 1. 校验",
        "",
        f"- queries={stats.get('total')} answerable={stats.get('answerable')} negatives={stats.get('negatives')}",
        f"- paper mapped={stats.get('paper_mapped')}/{stats.get('real_paper_total')}",
        f"- section={stats.get('sections')}",
        f"- gold histogram={stats.get('gold_histogram')} multi_chunk={stats.get('multi_chunk')} max={stats.get('max_gold_size')}",
        f"- page mismatches={stats.get('page_mismatches')}",
        f"- negatives with real paper={stats.get('negatives_with_real_paper')} sentinels={stats.get('negative_sentinels')}",
        f"- index={stats.get('index')}",
        "",
        "## 2. 检索",
        "",
    ]
    if not retrieval:
        lines.append("未运行。")
    else:
        aggregate = retrieval.get("aggregate", {})
        answerable = aggregate.get("answerable", {})
        headers = ["metric"] + [f"@{k}" for k in ks]
        lines.append("| 指标 | " + " | ".join(f"@{k}" for k in ks) + " |")
        lines.append("|---|" + "---|" * len(ks))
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
            row = [metric]
            for k in ks:
                value = answerable.get(f"{metric}@{k}")
                row.append("-" if value is None else f"{value:.3f}")
            lines.append("| " + " | ".join(row) + " |")
        lines += [
            "",
            f"- MRR@10={answerable.get('mrr@10')}",
            f"- top1_score={answerable.get('top1_score')}",
            f"- negatives={json.dumps(aggregate.get('negatives', {}), ensure_ascii=False)}",
            "",
            "### by_type",
            "",
            "| type | n | section_hit@5 | mrr@10 |",
            "|---|---:|---:|---:|",
        ]
        for key, value in (aggregate.get("by_type") or {}).items():
            lines.append(
                f"| {key} | {value.get('n')} | "
                f"{value.get('section_hit@5')} | {value.get('mrr@10')} |"
            )
        lines += [
            "",
            "### by_difficulty",
            "",
            "| difficulty | n | section_hit@5 | mrr@10 |",
            "|---|---:|---:|---:|",
        ]
        for key, value in (aggregate.get("by_difficulty") or {}).items():
            lines.append(
                f"| {key} | {value.get('n')} | "
                f"{value.get('section_hit@5')} | {value.get('mrr@10')} |"
            )
        misses = [
            item
            for item in retrieval.get("per_query", [])
            if item.get("answerable")
            and item.get("retrieval", {}).get(f"section_hit@{min(ks)}") is False
        ]
        lines.append(f"### section_hit@{min(ks)} 未命中（{len(misses)}）")
        lines.append("")
        for item in misses[:20]:
            top = (item.get("retrieval", {}).get("top") or [])[:5]
            compact = "；".join(
                f"{entry.get('chunkId')}({entry.get('score'):.3f},{'/'.join(entry.get('noise') or []) or 'body'})"
                for entry in top
            )
            lines.append(f"- {item['id']} {item.get('query')} | gold={item.get('gold_chunk_ids')} | top={compact}")
    lines += ["", "## 3. 生成", ""]
    if not generation:
        lines.append("未运行。")
    else:
        aggregate = generation.get("aggregate", {})
        for key in (
            "total",
            "answered",
            "errors",
            "coverage",
            "citation_precision_gold",
            "citation_recall_gold",
            "citation_hit_gold_rate",
            "citation_precision_paper",
            "invalid_citation_rate",
            "negative_abstention_soft_rate",
            "negative_abstention_exact_rate",
            "answerable_abstention_soft_rate",
            "negative_spurious_citation_rate",
            "ref_char_f1",
            "ref_token_f1",
            "answer_chars",
            "context_chars",
            "latency_ms",
        ):
            lines.append(f"- {key}: {aggregate.get(key)}")
        lines += ["", "### 负例未拒答", ""]
        false_negatives = [
            item
            for item in generation.get("per_query", [])
            if not item.get("answerable")
            and item.get("generation", {}).get("status") == "ok"
            and not item.get("generation", {}).get("abstained_soft")
        ]
        if not false_negatives:
            lines.append("无。")
        for item in false_negatives:
            lines.append(f"- {item['id']} {item.get('query')}：{item.get('generation', {}).get('answer', '')[:200]}")
    lines += [
        "",
        "## 4. 说明",
        "",
        "- `noise@k` 是启发式标签，不是强事实判定；当前索引默认排除 front_matter/back_matter/image。",
        "- `parent_hit@k` 按命中子块所属父块判断；没有父块的子块按自身 chunkId 计入。",
        "- `citation_*` 只验证引用是否命中 gold / 预期论文，不等同于事实忠实度。",
        "- `ref_*_f1` 只是与 reference_answer 的字符/token 粗略重叠，不是正确率。",
        "- 本次已完成 chunk_type 标注、前置过滤、v9 父子块与关键词元数据；未做 reranker、混合检索或 prompt 优化。",
        "",
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RAG 评测：校验/检索/生成 baseline")
    parser.add_argument("--queries", default=str(DEFAULT_QUERIES))
    parser.add_argument("--alias-file", default=str(DEFAULT_ALIASES))
    parser.add_argument("--index-dir", default=str(rag_config.INDEX_DIR))
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT))
    parser.add_argument("--run-name", default="")
    parser.add_argument("--top-k", nargs="+", default=[5, 10], help="逗号或空格分隔，例如 5,10 或 5 10")
    parser.add_argument("--answer-top-k", type=int, default=rag_config.ANSWER_TOP_K)
    parser.add_argument("--provider", default="local", choices=["echo", "openai", "local"])
    parser.add_argument("--model", default=rag_config.LLM_MODEL)
    parser.add_argument("--model-path", default=rag_config.LLM_MODEL_PATH)
    parser.add_argument("--base-url", default=rag_config.LLM_BASE_URL)
    parser.add_argument("--api-key", default=rag_config.LLM_API_KEY)
    parser.add_argument("--device", default=rag_config.DEVICE, choices=["auto", "cuda", "cpu"])
    parser.add_argument("--temperature", type=float, default=rag_config.LLM_TEMPERATURE)
    parser.add_argument("--max-tokens", type=int, default=rag_config.LLM_MAX_TOKENS)
    parser.add_argument("--max-context-chars", type=int, default=rag_config.ANSWER_MAX_CONTEXT_CHARS)
    parser.add_argument("--neighbors", type=int, default=0)
    parser.add_argument(
        "--retrieval-mode",
        default=rag_config.RETRIEVAL_MODE,
        choices=["vector", "bm25", "hybrid"],
        help="检索模式：vector / bm25 / hybrid",
    )
    parser.add_argument(
        "--candidate-k",
        type=int,
        default=rag_config.RETRIEVAL_CANDIDATE_K,
        help="hybrid 每路候选数",
    )
    parser.add_argument(
        "--rrf-k",
        type=int,
        default=rag_config.RRF_K,
        help="RRF 融合常数",
    )
    parser.add_argument(
        "--bm25-weight",
        type=float,
        default=rag_config.BM25_WEIGHT,
        help="hybrid 中 BM25 的 RRF 权重",
    )
    parser.add_argument("--rerank", action="store_true", default=rag_config.RERANK, help="启用重排")
    parser.add_argument("--rerank-model", default=rag_config.RERANK_MODEL)
    parser.add_argument("--rerank-top-n", type=int, default=rag_config.RERANK_TOP_N)
    parser.add_argument(
        "--rerank-device",
        default=rag_config.RERANK_DEVICE,
        choices=["auto", "cuda", "cpu"],
    )
    parser.add_argument(
        "--query-instruction",
        default=rag_config.QUERY_INSTRUCTION,
        help="覆盖检索 embedding 的 query instruction",
    )
    parser.add_argument(
        "--no-parents",
        action="store_true",
        help="生成评测时不使用父块上下文（用于对比父子块效果）",
    )
    parser.add_argument("--enable-thinking", action="store_true", default=rag_config.LLM_ENABLE_THINKING)
    parser.add_argument(
        "--load-in-4bit",
        action="store_true",
        default=rag_config.LLM_LOAD_IN_4BIT,
        help="本地 8B 在 16GB 卡上使用 bitsandbytes 4-bit 量化",
    )
    parser.add_argument("--device-map", default=rag_config.LLM_DEVICE_MAP)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--ids", default="")
    parser.add_argument("--types", default="")
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--validate-only", action="store_true", help="只校验，不加载模型")
    parser.add_argument("--retrieval", action="store_true", help="运行检索指标")
    parser.add_argument("--answers", action="store_true", help="运行生成 baseline")
    parser.add_argument("--all", action="store_true", help="检索 + 生成")
    parser.add_argument("--summary", default="", help="额外写入的 tracked Markdown 摘要路径")
    parser.add_argument("--save-context", action="store_true")
    parser.add_argument("--json", action="store_true", help="打印校验 JSON")
    args = parser.parse_args(argv)
    try:
        args.top_k = _parse_ks(args.top_k)
    except argparse.ArgumentTypeError as exc:
        parser.error(str(exc))

    if not (args.validate_only or args.retrieval or args.answers or args.all):
        args.validate_only = True
    if args.all:
        args.retrieval = True
        args.answers = True

    queries_path = Path(args.queries).expanduser().resolve()
    aliases_path = Path(args.alias_file).expanduser().resolve()
    index_dir = Path(args.index_dir).expanduser().resolve()
    output_root = Path(args.output_dir).expanduser().resolve()
    output_root.mkdir(parents=True, exist_ok=True)

    started = time.perf_counter()
    try:
        queries = load_queries(queries_path)
        aliases = load_aliases(aliases_path)
        manifest, records = load_index(index_dir)
        gold_map = map_gold_sets(queries, records, aliases)
        validation = validate_eval_set(
            queries,
            records,
            manifest,
            aliases,
            gold_map,
            eval_path=queries_path,
            strict=args.strict,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"加载/校验失败：{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(validation, ensure_ascii=False, indent=2))
    else:
        stats = validation["stats"]
        print(
            f"queries={stats['total']} answerable={stats['answerable']} negatives={stats['negatives']} "
            f"paper={stats['paper_mapped']}/{stats['real_paper_total']} "
            f"sections={stats['sections']} pages_mismatch={stats['page_mismatches']}"
        )
        for warning in validation.get("warnings", []):
            print(f"WARN: {warning}", file=sys.stderr)
        for error in validation.get("errors", []):
            print(f"ERROR: {error}", file=sys.stderr)
    if not validation["ok"]:
        (output_root / "validation.json").write_text(
            json.dumps(validation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        return 2
    if args.validate_only:
        (output_root / "validation.json").write_text(
            json.dumps(validation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print("validation OK")
        return 0

    run_name = args.run_name or datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = output_root / run_name
    run_dir.mkdir(parents=True, exist_ok=True)
    selected = _selected(queries, args)
    if not selected:
        print("没有选中的 query", file=sys.stderr)
        return 2
    print(f"run={run_name} selected={len(selected)} output={run_dir}", flush=True)

    with (run_dir / "queries.jsonl").open("w", encoding="utf-8") as handle:
        for query in selected:
            handle.write(json.dumps(_base_query(query, gold_map[query["id"]]), ensure_ascii=False) + "\n")

    ks = args.top_k
    fetched_k = max(max(ks), 10, args.answer_top_k)
    retriever: Retriever | None = None
    retrieval_records: list[dict[str, Any]] = []
    answer_records: list[dict[str, Any]] = []
    try:
        if args.retrieval or args.answers:
            retriever = Retriever(
                str(index_dir),
                query_instruction=args.query_instruction,
                retrieval_mode=args.retrieval_mode,
                candidate_k=args.candidate_k,
                rrf_k=args.rrf_k,
                bm25_weight=args.bm25_weight,
                rerank=args.rerank,
                rerank_model=args.rerank_model,
                rerank_top_n=args.rerank_top_n,
                rerank_device=args.rerank_device,
            )
        if args.retrieval:
            print("retrieval …", flush=True)
            retrieval_records = _run_retrieval(selected, gold_map, retriever, ks, fetched_k)
        if args.answers:
            print("answers …", flush=True)
            client = build_llm_client(
                args.provider,
                base_url=args.base_url,
                api_key=args.api_key,
                model=args.model,
                model_path=args.model_path,
                device=args.device,
                max_tokens=args.max_tokens,
                enable_thinking=args.enable_thinking,
                load_in_4bit=args.load_in_4bit,
                device_map=args.device_map,
            )
            answer_records = _run_answers(selected, gold_map, retriever, client, args, run_dir)
    except Exception as exc:  # noqa: BLE001
        print(f"评测运行失败：{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    # 合并 per-query 的 retrieval / generation 块
    merged: dict[str, dict[str, Any]] = {}
    for item in retrieval_records + answer_records:
        target = merged.setdefault(item["id"], item)
        for key in ("retrieval", "generation"):
            if key in item:
                target[key] = item[key]
    per_query = [merged[query["id"]] for query in selected if query["id"] in merged]

    provenance = _provenance(args, manifest, queries_path, aliases_path)
    provenance["duration_seconds"] = round(time.perf_counter() - started, 1)
    payload: dict[str, Any] = {"provenance": provenance, "validation": validation}
    if args.retrieval:
        payload["retrieval"] = {
            "aggregate": aggregate_retrieval(per_query, ks),
            "per_query": per_query,
        }
        (run_dir / "retrieval.json").write_text(
            json.dumps(payload["retrieval"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    if args.answers:
        payload["generation"] = {
            "aggregate": aggregate_generation(per_query),
            "per_query": per_query,
        }
        (run_dir / "answers.json").write_text(
            json.dumps(payload["generation"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    summary = _render_summary(payload, ks)
    (run_dir / "summary.md").write_text(summary, encoding="utf-8")
    if args.summary:
        summary_path = Path(args.summary).expanduser()
        if not summary_path.is_absolute():
            summary_path = ROOT / summary_path
        summary_path.parent.mkdir(parents=True, exist_ok=True)
        summary_path.write_text(summary, encoding="utf-8")
        print(f"summary={summary_path}", flush=True)

    errors = sum(
        1
        for item in per_query
        if item.get("retrieval", {}).get("status") == "error"
        or item.get("generation", {}).get("status") == "error"
    )
    print(f"完成：{run_dir} errors={errors}", flush=True)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
