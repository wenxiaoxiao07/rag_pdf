# RAG 评测集与 Baseline

## 1. 评测集

文件：`rag/eval_queries.jsonl`

- 60 条，逐行 JSON；8 个字段：
  `query, expected_paper, expected_section, type, reference_answer, page, difficulty, answerable`
- 52 answerable / 8 negative。
- type：technical 43、paper_level 10、comparison 7。
- difficulty：easy 9、medium 30、hard 21。
- `expected_paper` 是 PDF 文件名（含 `.pdf`）；评测时去掉后缀匹配 index `paperId`。
- 没有显式 `id` / `expected_chunk_ids`；评测脚本按行号派生 `q001..q060`，并记录 query SHA256。

## 2. 别名 sidecar

文件：`rag/eval_aliases.json`

评测集本身不改写；无法直接映射的章节和页码差异放在 sidecar：

- `section_aliases`：
  - q002：reference 对应 PentestAgent 三步 → `p0004:s0002`（原 2.1 节 gold 偏差）；
  - q006：6.1.6 正文 + 表 4 评估场景行；
  - q014：`2.1.1 资产数据降噪技术` → `p0002`；
  - q026：OCR 损坏的 `3.3 HGAT-LLM指标表现` → `p0007:s0002`；
  - q047：`3.1.1 命名实体识别实验` → `p0009:s0001` + `p0010:s0003` + `p0010:s0004`。
- `page_notes`：q006、q013、q034 的 page 只作辅助，不参与 gold 选择。
- `negative_sentinels`：`N/A`、`N/A（该文未涉及）`。
- `source_sha256` + 每条 alias 的 `query_sha256`：评测集被编辑/重排时校验会失败，提示更新别名。

## 3. Gold 映射规则

- paper：`normalize_paper` 去掉 `.pdf`，与 index `paperId` 精确匹配（必要时 NFKC 归一化）。
- section：
  - 先做 `record["section"] == expected_section` 精确匹配；
  - 再 NFKC、统一破折号、去空白、casefold 后做子串匹配；
  - `section_path` 只取叶子（不取父级），避免把父章节全部扩进 gold；
  - 多 chunk 章节采用 **any-of** 相关性。
- page：只做辅助校验/告警，不作为 gold 过滤条件。
- 负例：gold 为空，不进入 recall/MRR 分母。

校验结果必须为：

```text
queries=60 answerable=52 negatives=8
paper mapped=55/55
section exact=38 normalized=9 alias=5 unresolved=0 mapped=52
gold histogram={1:23, 2:13, 3:9, 4:4, 5:2, 6:1}
multi_chunk=29 max_gold_size=6
page mismatches=q006,q013,q034
negative sentinels={N/A:5, N/A（该文未涉及）:3}
index=418 chunks / 84 parents / 10 papers / dim 1024 / chunker v11 / index_version=6
（源 427，排除 9）
```

## 4. 指标

### 检索

| 指标 | 定义 |
|---|---|
| `paper_hit@k` | top-k 中任一 chunk 的 paperId == expected paper |
| `section_hit@k` | top-k 中任一 chunk 的 chunkId ∈ gold（any-of） |
| `parent_hit@k` | top-k 中任一 chunk 所属父块 ∈ gold 父块（无父块时用自身 chunkId） |
| `chunk_recall@k` | top-k 命中的 gold / gold 总数 |
| `parent_recall@k` | top-k 命中的 gold 父块 / gold 父块总数 |
| `full_section_recall@k` | 所有 gold 是否都在 top-k（更严格，辅助） |
| `MRR@10` | 第一个 gold 排名的倒数；无命中为 0 |
| `noise@k` | top-k 中非 gold 且带启发式噪声标签的比例 |
| `noise_raw@k` | top-k 中带噪声标签的比例（包含 gold） |
| `front_matter/table/title/abstract/back_matter/image` | 各类噪声标签数量；table 单独看，不默认算噪声 |

负例单独报告：top1/avg score、named-paper-in-topk、noise_raw，不进入 answerable 分母。

### 生成

| 指标 | 定义 |
|---|---|
| `citation_precision_gold` | 引用的 chunk 中属于 gold 的比例 |
| `citation_recall_gold` | 被引用的 gold / gold 总数 |
| `citation_hit_gold_rate` | 有任一 gold 引用的回答比例 |
| `citation_precision_paper` | 引用的 chunk 属于预期论文的比例 |
| `invalid_citation_rate` | 引用中不在上下文里的 chunk-like ID 比例 |
| `negative_abstention_soft_rate` | 8 条负例中明确拒答的比例 |
| `answerable_abstention_soft_rate` | 52 条可回答中误拒答的比例 |
| `negative_spurious_citation_rate` | 负例中仍给出引用的比例 |
| `ref_char_f1` / `ref_token_f1` | 与 reference_answer 的粗略重叠（非正确率） |
| `latency_ms` / `answer_chars` / `context_chars` | 生成耗时、答案长度、上下文字符数 |

注意：

- `invalid_citations` 只证明引用 ID 在上下文中，不证明内容支持结论；
- `citation_precision_gold` 只表示引用对齐 gold，不等同事实忠实度；
- `ref_*_f1` 是词面重叠，不能当作正确率优化目标。

## 5. 运行

```bash
# 1. 校验（不加载模型）
.venv/bin/python eval/run_rag_eval.py --validate-only

# 2. 检索 baseline（纯向量）
.venv/bin/python eval/run_rag_eval.py --retrieval --top-k 5,10 --run-name baseline

# 2b. 混合检索 + 重排
.venv/bin/python eval/run_rag_eval.py --retrieval \
  --retrieval-mode hybrid --candidate-k 20 --bm25-weight 0.05 \
  --rerank --rerank-top-n 10 --rerank-device cuda \
  --top-k 5,10 --run-name hybrid_rerank

# 3. 生成冒烟（echo，不加载 LLM）
.venv/bin/python eval/run_rag_eval.py --answers --provider echo --limit 2 --run-name smoke

# 4. 全量 baseline（检索 + 生成，60 条）
.venv/bin/python eval/run_rag_eval.py \
  --all --provider local \
  --model-path /home/user/data/2025/wen/Pre_Models/Qwen3_1.7B \
  --device auto --top-k 5,10 --answer-top-k 6 \
  --temperature 0 --max-tokens 2048 \
  --run-name baseline
```

产物：

```text
eval/rag_results/<run>/
├── queries.jsonl       解析后的 gold/mapping
├── retrieval.json      检索指标 + per_query
├── answers.jsonl       逐条生成（增量）
├── answers.json        生成汇总
└── summary.md          人读摘要
```

`eval/rag_results/` 已加入 `.gitignore`；tracked 的 baseline 摘要写到 `doc/rag_eval_baseline.md`（用 `--summary` 指定）。

## 6. 当前 baseline

指标只在 [rag_eval_baseline.md](rag_eval_baseline.md) 维护，本文件不再复制数字。
该文档由评测脚本生成，包含检索/生成聚合、分类型表现、未命中 query 和负例统计。

> 2026-11-18 P0：v7 增加 chunk 类型；v8 清理图片占位/重复标题/前置行，并在索引层排除
> `front_matter/back_matter/image`（源 547 → 索引 538）。
> 2026-11-19 v9：保持子块边界不变，增加 132 个父块、`parent_chunk_id` 和 keywords；
> 索引升级到 `index_version=4`。检索指标与 v8 一致（子块未变），新增
> `parent_hit@k` / `parent_recall@k` 用于观察父子块覆盖。
> 2026-11-20 v10：token 感知切分 + 表格分组；源 428 chunks → 索引 419 子块、
> 84 父块，`index_version=5`。别名从 v9 迁移到 v10；评测改用
> `rag/eval_aliases.json` 的 v10 映射。
> 2026-11-21 v11：保守合并 1 个碎块；源 427、索引 418、`index_version=6`；
> q002 gold 修正为 `p0004:s0002`，alias 从 4 条变为 5 条。

更新 baseline：

```bash
python eval/run_rag_eval.py --all --provider local \
  --model-path /abs/path/to/Qwen3-1.7B \
  --top-k 5,10 --answer-top-k 6 \
  --run-name baseline --summary doc/rag_eval_baseline.md
```

## 7. 限制

- 已做 chunk_type 标注、前置过滤、父子块、关键词 metadata、BM25+RRF、reranker
  和 v11 token 切分/碎块合并；尚未做表格摘要；noise 标签是启发式。
- 生成指标不是严格事实核查；reference F1 只是粗略重叠。
- 负例中 3 条指向真实论文，单独做拒答诊断，不进入 recall 分母。
- 1.7B 生成质量有限，baseline 只用于建立对比起点。
