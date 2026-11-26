# 架构与处理链路

## 目标

把 PDF 变成可检索、可引用的知识库：

```text
PDF → paper.md（带页码标记）→ chunk.json → 向量索引
    → 检索 → 答案（带 chunkId 引用）→ 后端 API / SSE
```

## 分层与模块职责

| 层 | 目录 | 职责 | 不应依赖 |
|---|---|---|---|
| 入库 | `utils/read_utils/` | PDF 解析、书目信息、清洗、切块 | rag / server |
| 索引与检索 | `rag/` | embedding、索引构建、检索、答案、评测核心 | server |
| 评测入口 | `eval/` | 解析质量评测 + RAG 评测 CLI/测试 | 正式数据集产物 |
| 后端 | `server/` | 会话/命令/任务/事件/API/SSE | 除 `adapters/rag_unit.py` 外不 import rag |
| 前端 | `web/` | Next.js + TypeScript：会话/消息流/sources/SSE | 只调用 `server/` API |
| 归档 | `archive/` | 当前链路未使用的旧模块 | 主链路 |

关键约定：

- `rag/retriever.py` 是**唯一检索实现**；`rag/query.py` 只是 CLI。
- `rag/index_store.py` 是**唯一索引文件加载入口**（manifest/chunks/parents/embeddings）。
- `rag/answer_service.py` 是**唯一答案编排逻辑**；CLI 和后端 worker 共用。
- `server/services/` 只依赖 `server/domain/ports.py`，换 SQLite/Redis/Postgres 只改 adapters。

## 目录

```text
utils/read_utils/
├── pdf_parsers.py        PDF → 逐页文字（Docling / pypdf / auto 回退）
├── read_fulltext.py      逐页文字 → paper.md（<!-- page: N -->），读取缓存
├── metadata.py           标题/作者/年份/DOI、sidecar、metadata.json、front matter
├── chunkers.py           清洗 + 按标题层级切块 + chunk.json 缓存
├── process.py            单篇管线：解析 → 元数据 → 切块 → result.json
├── paths.py              缓存目录与文件名约定
├── runtime_env.py        把 HF/torch/临时缓存固定在项目目录内
├── cli.py / __main__.py  `python -m utils.read_utils` 入口
└── models.py             PaperDocument / LLMResponse

rag/
├── config.py             embedding/LLM/检索模式/rerank 配置
├── embedder.py           Qwen3Embedder + HashEmbedder
├── index_store.py        manifest/chunks/parents/embeddings 统一加载
├── build_index.py        chunk.json → data/index（子块向量 + 父块上下文）
├── bm25.py               轻量 BM25（中文 char bigram）
├── reranker.py           bge-reranker-base cross-encoder
├── retriever.py          唯一检索实现（vector/bm25/hybrid + rerank + 过滤）
├── query.py              检索 CLI（薄封装）
├── answer_service.py     检索 → 上下文 → LLM → 引用校验
├── llm.py                echo / openai / local provider
├── answer.py             答案 CLI
├── diagnostics.py        分块质量诊断
└── evaluation.py         RAG 评测核心（无模型依赖）

server/
├── domain/               模型 + Store/TaskQueue/AnswerUnit 协议
├── adapters/             SQLiteStore / MemoryTaskQueue / RagAnswerUnit
├── services/             Scheduler / Worker
├── api/                  routes / schemas / security
├── main.py               create_app + uvicorn 入口
└── tests/                FakeAnswerUnit 驱动的 API 测试

web/
├── app/                  Next.js App Router（页面 + 全局样式）
├── hooks/                useChatSession（snapshot + SSE）
├── lib/                  API client + TypeScript 类型
└── scripts/              本地缓存环境 + dev/build 包装

archive/read_utils_extraction/   已归档的结构化抽取/核查模块（未接入主链路）
```

## 数据流与入口

| 入口 | 输入 | 产物 | 用途 |
|---|---|---|---|
| `python -m utils.read_utils` | `data/*.pdf` | `data/paper_cache/<paperId>/` | **正式数据集** |
| `python -m rag.build_index` | `data/paper_cache/*/chunk.json` | `data/index/` | 建索引 |
| `python -m rag.query` | 问题 | top-k chunk | 检索调试 |
| `python -m rag.answer` | 问题 | 答案 + sources | 单轮答案 |
| `uvicorn server.main:app` | HTTP/SSE | 会话/run/事件 | 后端服务 |
| `eval/run_eval.py` | `data/*.pdf` | `eval/work/`、`eval/results/` | 解析质量评测 |
| `eval/run_rag_eval.py` | 评测集 + 索引 | `eval/rag_results/<run>/` | RAG 检索/生成评测 |

RAG 建索引只读 `data/paper_cache/*/chunk.json`；**不要从 `eval/work` 建索引**，
否则同一篇会出现两套 paperId/chunkId。

## 单篇管线（process.py）

```text
process_pdf(pdf)
  1. 复制原文到 <cache>/<paperId>/original.pdf
  2. build_metadata：sidecar / CLI > paper.md 首页规则 > PDF 内嵌元数据 > 文件名
     写 metadata.json（基础版）
  3. 第 1 步 parse：
     - 若 paper.md 存在且非空 → 直接复用
     - 否则 Docling 优先，pypdf 兜底
     - 写入 paper.md（YAML 头 + <!-- page: N --> + 每页正文）
  4. 再次 build_metadata（从 paper.md 首页补全）
     重写 paper.md 的 YAML 头；更新 metadata.json
  5. 第 2 步 chunk：
     - 清洗页眉页脚/摘要/参考文献/文末声明/版权段落
     - 按页码 + Markdown 标题层级切子块
     - v10：Qwen tokenizer 计数，semchunk 按 300–600 token 切分；表格按行分组
     - 合并小块；同章节相邻子块生成父块（`parents`），子块写 `parent_chunk_id`
     - 写 chunk.json（含 paper 书目块、keywords、chunker_version、markdown_sha256）
  6. 写 result.json（parse/chunk 统计与告警）
```

## 解析器回退（pdf_parsers.py）

`parse_pdf(prefer=...)`：

- `auto`（默认）：`docling_available()` 为真 → Docling；否则 pypdf，并在 `notes` 记录“未检测到 docling”。
- `docling`：强制 Docling；导入失败、解析异常、抽不到正文 → pypdf，`notes` 记录原因。
- `pypdf`：强制 pypdf。

Docling 的价值：双栏阅读顺序、标题层级、表格转 Markdown、扫描件 OCR；pypdf 保证任何环境
都有一条可跑通的路径。

## 缓存与版本

- `paper.md`：存在且非空即复用。**已知限制：没有按源 PDF 内容 hash 失效**，同一 `paperId`
  换了 PDF 仍会复用旧 `paper.md`。未来应加 `source_sha256`。
- `chunk.json`：只有 `chunker_version` 和 `markdown_sha256` 都匹配、`chunks`/`parents`
  都存在、且块长合法时才复用；清洗/切块规则变化时递增 `CHUNKER_VERSION`。
- `metadata.json`：每次运行都会从 sidecar/paper.md 重新生成；`paper.md` 头部同步重写。
- `result.json`：本次处理的统计；缓存命中时 `parse.seconds` 接近 0。

## 运行时目录

`runtime_env.py` 在包导入时把以下变量指向项目目录（默认强制，`RAG_KEEP_EXTERNAL_CACHES=1` 可放开）：

```text
TMPDIR=.tmp
HF_HOME=.hf
HF_HUB_CACHE=.hf/hub
HF_DATASETS_CACHE=.hf/datasets
TORCH_HOME=.cache/torch
XDG_CACHE_HOME=.cache
CUDA_CACHE_PATH=.cache/cuda
PIP_CACHE_DIR=.pipcache
UV_CACHE_DIR=.uvcache
```

`deploy/setup.sh`、`deploy/setup_user.sh`、`deploy/run.sh` 也设置了同样的路径
（目前有重复，后续可抽成 `deploy/env.sh`）。

## 当前设计限制

- `paper.md` 缓存不按源文件 hash 失效（见上）。
- `eval/run_eval.py` 每次都重新解析，且会 `rmtree` 对应 `eval/work/<slug>`；不适合大规模重复评测。
- Docling 转换器在每个文档解析时重新构造，模型会重复加载；千级数据需要按 worker 复用。
- 结构化抽取/核查模块已归档到 `archive/read_utils_extraction/`，主链路不依赖 LLM 抽取。
- 后端尚无 token 级流式输出；SSE 目前推 `retrieval.completed` + 最终 `run.completed`（chat 保留 `answer.completed` 兼容别名）。
- 检索仍会把首页元数据/引用格式当作正文（见 [项目优化清单.md](项目优化清单.md) P0）。
