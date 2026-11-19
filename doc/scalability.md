# 数据量增长后的优化方向

当前 10 篇、源 547 个 chunk（索引 538 子块 + 132 父块），sidecar + 人工核对完全够用。到几百、上千篇时，需要把
“人工修元数据、逐篇看质量、全量重跑”换成自动化流水线。

## 现在 vs 未来

| 环节 | 现在（10 篇） | 未来（千级） |
|---|---|---|
| 元数据 | 手工 sidecar + 人工核对 | 自动抽取 + Crossref/OpenAlex + LLM 兜底 + 置信度 + 只复核低置信度 |
| 解析 | 单进程逐篇，每篇重建 Docling converter | GPU worker 池、converter 复用、批量解析、扫描件单独队列 |
| 缓存 | `paper.md`/`chunk.json` + hash/version | 内容寻址 + 阶段级 manifest/DB，断点续跑 |
| 质量 | 逐篇看 paper.md/chunk.json | 自动质量门禁 + 分层抽样人工复核 |
| 评测 | `run_eval` 全量重跑 | 增量结果、复用缓存、JSONL、resume |
| 索引 | 手工脚本 | 批量 embedding、向量库增量 upsert、版本化 |
| 失败处理 | 看终端/日志 | 重试、死信队列、告警 |

## 推荐流水线

```text
data/incoming/*.pdf
  → ingest      sha256、去重、写 manifest（status=received）
  → parse       Docling GPU worker 池，失败回退 pypdf
  → normalize   页眉页脚/参考文献/文末声明清洗
  → metadata    启发式 + Crossref/OpenAlex + LLM 兜底 + 置信度
  → quality     自动门禁：parser/pages/chars/headings/sections/OCR/噪声
  → review      低置信度或质量异常 → 人工复核队列
  → chunk       标题层级切块 + 小块合并 + 版本号
  → embed       批量 embedding（GPU），按 chunkId 增量写入
  → index       Qdrant/Milvus/FAISS + 元数据过滤
```

每个阶段的产物按 `sha256 + parser_version + chunker_version + metadata_version + embedding_model`
做幂等键，阶段之间不重复计算。

## 四个关键优化点

### 1. 元数据自动化，sidecar 只做人工覆盖

- 先用启发式抽 title/authors/year/DOI；
- 用 DOI 或标题查 Crossref/OpenAlex/Semantic Scholar；中文论文查 CNKI/万方或 DOI；
- 仍失败时用低成本 LLM 按 JSON Schema 抽，低 temperature；
- 每个字段给 `confidence`，只有低置信度进入人工复核队列；
- sidecar 保持最高优先级，但不再是主路径。

当前 `metadata.py` 的启发式在 10 篇里踩过的坑（封面横幅、Keywords 当作者、期刊页眉、
年份取到正文/收稿日期）正是需要置信度 + 外部数据源 + LLM 兜底的原因。

### 2. 解析吞吐

现在 `DoclingPdfParser.parse()` 每篇都会 `_build_docling_converter()`，即**每篇重新加载模型**。
10 篇无所谓，1000 篇会浪费大量时间。

- 每个 worker 进程复用一个 `DocumentConverter`；
- 一个 GPU worker 顺序处理多篇，避免反复加载模型；
- 扫描件/OCR 单独队列，避免拖慢文本 PDF；
- 不要每篇都重新构造 pipeline options；默认 `auto` 是快路径。

### 3. 流水线编排与缓存

- 用 SQLite（小规模）或 Postgres（大规模）维护 manifest：
  `paperId、sha256、status、parser、pages、chunks、versions、warnings、confidence`；
- 任务队列用 RQ/Celery/Arq 或简单 multiprocessing worker；
- 失败重试 + 死信队列；
- `run_eval` 目前每次 `rmtree` 并重新解析，不适合大规模；生产管线应“有缓存就跳过、只跑缺失阶段”。

### 4. 质量门禁与索引

- 自动检查：`parser=docling`、`pages>0`、`chars/page`、`headings>0`、`sections>0`、
  参考文献/文末声明是否清除、乱码/PUA、块长分布、chunkId 唯一；
- 按语言/版式/扫描件分层抽样人工看，比如 5%–10%；
- embedding 按批次跑，向量库用 `chunkId` 做增量 upsert；
  `chunker_version` 或 `embedding_model` 变化时只重建对应阶段；
- 检索时用 `paperId/year/section_path` 过滤，用 `previous/next_chunk_id` 扩上下文。

## 分阶段落地

- **< 100 篇（现在）**：sidecar + 人工核对；加一个 `manifest.jsonl` 和质量报告即可，不需要重构。
- **100–1,000 篇**：SQLite manifest + 批量 CLI + converter 复用 + 自动元数据（外部 API/LLM）+ 置信度 + 抽样复核。
- **1,000–10,000 篇**：队列化 worker、GPU 池、Postgres、向量库、复核界面、监控告警。

## 这个项目最值得先改的三件事

1. **`run_eval` 不再全量重跑**：复用 `paper.md`/`chunk.json`，增量写 JSONL，支持 resume。
2. **`DoclingPdfParser` 复用 converter**：每个 worker 一个实例，批量处理多篇。
3. **元数据加置信度和外部数据源**：sidecar 降级为人工覆盖，不再逐篇手写。
