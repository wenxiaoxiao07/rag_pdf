# RAG PDF Cloud

面向论文知识库的本地优先 RAG 助手：**PDF → Markdown → 结构化切块 → 向量/BM25 检索 → 引用可追溯的答案 → FastAPI/SSE → Next.js 前端**。

项目覆盖了从文档解析、索引构建、RAG 评测到异步任务和前端交互的完整链路，适合作为论文问答、知识库检索和多轮 Agent 任务的工程基线。

> **状态：可运行的 MVP，不是生产级高并发系统。**
> 当前规模为单机、10 篇论文、SQLite 存储；评测指标来自固定的 60 条 query，不代表开放域泛化能力。

![Python](https://img.shields.io/badge/Python-3.10--3.12-3776AB)
![FastAPI](https://img.shields.io/badge/FastAPI-0.163-009688)
![Next.js](https://img.shields.io/badge/Next.js-14-000000)
![Status](https://img.shields.io/badge/status-MVP-orange)

---

## 数据指标

以下指标来自 **2026-11-21 的冻结评测**：

```text
数据集：10 篇论文 / 178 页
切块：chunker v11，源 427 chunks
索引：418 个可检索子块 + 84 个父块，dim=1024，index_version=6
问题：60 条（52 answerable / 8 negative）
Embedding：Qwen3-Embedding-0.6B
生成：Qwen3-8B，4-bit NF4，prompt v4
```

### 检索

| 指标 | 结果 |
|---|---:|
| section_hit@5 | **0.942** |
| section_hit@10 | **0.962** |
| MRR@10 | **0.845** |
| noise@5 | **0.115** |

检索指标在 52 条 answerable query 上统计。`noise` 是基于 chunk 类型的启发式噪声标签，不是人工事实判定。

### 答案生成

| 指标 | 结果 |
|---|---:|
| 完成率 / 错误数 | **60/60 / 0** |
| citation_precision_gold | **0.787** |
| citation_recall_gold | **0.677** |
| citation_hit_gold_rate | **0.865** |
| citation_precision_paper | **0.923** |
| invalid_citation_rate | **0.0096** |
| negative_abstention_soft | **1.000** |
| negative_spurious_citation | **0.875** |
| answerable_abstention_soft | **0.000** |
| 平均答案长度 | 304 chars |
| 平均延迟 | 3,946 ms |

### 如何理解这些数字

- **检索强于生成**：在这 10 篇论文、60 条 query 上，section 命中率较高；但生成侧引用精度只有 0.787，仍有明显提升空间。
- **citation_precision_gold 不是事实忠实度**：它衡量引用是否对齐 gold chunk，不等同于“引用确实支持结论”。项目尚未独立度量 citation factual support。
- **负例仍有引用噪声**：8 条 negative 全部软拒答（1.000），但其中 87.5% 仍引用了片段（`negative_spurious_citation=0.875`）。这是当前最明确的质量缺口之一。
- **延迟不是 benchmark**：3,946 ms 是单机、16GB GPU、8B 4-bit 的参考值，受硬件、量化和上下文长度影响。
- **评测集很小**：60 条 query 来自固定 10 篇论文，不能外推为通用论文问答质量。

指标来源：

- [`doc/rag_eval_baseline.md`](doc/rag_eval_baseline.md) — 检索/生成 baseline
- [`doc/项目收尾.md`](doc/项目收尾.md) — 最终指标与已知限制

原始 PDF 默认不提交到 git；解析后的 `paper.md`、`chunk.json`、`metadata.json` 和评测集已提交。复现实验需要相同的 PDF 与模型。

---

## 核心能力

### 文档处理

- Docling 优先，pypdf 自动兜底
- 页眉页脚、参考文献、文末声明、版权/伦理段落清洗
- 标题层级 + 页码 + token 感知切块（chunker v11）
- 表格按行分组并重复表头
- 父子块：子块检索，父块回填
- 元数据：标题、作者、关键词、年份、期刊/会议、DOI
- 支持 sidecar 手工元数据覆盖

### 检索与答案

- Qwen3-Embedding-0.6B，numpy 余弦检索
- `vector` / `bm25` / `hybrid` 三种模式
- BM25 中文 bigram + 英文 token
- RRF 融合与可选 bge-reranker
- paper / year / section / keyword 过滤
- echo / OpenAI 兼容 / 本地 transformers 三种生成 provider
- 8B 4-bit（bitsandbytes NF4），16GB 显卡可运行
- 引用抽取、chunkId 校验、拒答与证据引用规则

### 后端运行时

- FastAPI + SSE + snapshot
- SQLite 持久化会话、run、event、command、upload
- durable queue：`queued → leased → done/dead`
- claim / lease / heartbeat / ack / nack / retry
- API 与 worker 可分进程运行
- 后台 `compare` / `summarize` 任务
- `steer_run` / `interrupt_run` 动态注入
- 上传 PDF → ingest run → 索引快照原子切换
- `/health/ready` 与 `/diagnostics`

### 前端

- Next.js 14 + React 18 + TypeScript
- 会话列表与恢复
- SSE 消息流、sources、运行步骤时间线
- 后台任务提交、状态、追加要求、打断、取消
- Markdown 渲染，`[chunkId]` 可点击定位 source
- PDF 上传进度与 ingest 状态
- 诊断面板

---

## 架构

```text
web/  Next.js + TypeScript
  │
  │ REST + SSE
  ▼
server/  FastAPI
  ├─ Scheduler ── commands / idempotency / session state
  ├─ SQLiteTaskQueue ── claim / lease / ack / nack
  ├─ Worker
  │    ├─ chat       → RAG answer
  │    ├─ compare    → AgentRunner
  │    ├─ summarize  → AgentRunner
  │    └─ ingest     → process_pdf + build_index + snapshot activation
  ├─ Store / EventLog / run_inbox / session_context
  └─ /health/ready + /diagnostics

assistant/   platform layer
  ├─ config / models / prompts
  ├─ observability / diagnostics
  ├─ context / workspace
  └─ runtime/agent_loop

rag/         retrieval and answer core
utils/       PDF → paper.md → chunk.json
data/        paper_cache / index_versions / uploads / SQLite
```

设计原则：

- `rag/` 不依赖 FastAPI、SQLite 或 server；
- `assistant/` 不依赖 FastAPI；
- `server/services` 尽量只依赖端口和纯 assistant 模块；
- `web/` 只调用 HTTP API，不重复实现 RAG。

---

## 快速开始

### 环境要求

- Python 3.10–3.12
- Node.js 20+
- 可选：CUDA GPU；本地 8B 建议 16GB 显存并使用 4-bit
- 本地模型：
  - `Qwen3-Embedding-0.6B`
  - `Qwen3-8B`（正式 baseline）或 `Qwen3-1.7B`（流程验证）

### 1. 安装 Python 依赖

```bash
git clone <your-repo-url> rag_pdf_cloud
cd rag_pdf_cloud

# 用户级安装，不写系统目录
bash deploy/setup_user.sh

source .venv/bin/activate

# 当前锁定文件主要覆盖 Docling/torch；后端服务依赖需额外安装
pip install "fastapi==0.163.1" "uvicorn[standard]==0.54.0" "python-multipart==0.0.34"
```

如果需要精确复现依赖：

```bash
USE_LOCK=1 bash deploy/setup_user.sh
```

### 2. 配置模型

默认 `dev` profile 使用 echo 生成，不需要 GPU。使用真实模型时：

```bash
export RAG_EMBEDDING_MODEL=/abs/path/to/Qwen3-Embedding-0.6B
export RAG_LLM_MODEL_PATH=/abs/path/to/Qwen3-8B
export RAG_DEVICE=cuda
export ASSISTANT_PROFILE=local-gpu
```

`config/app.yaml` / `local-gpu` profile 主要供 FastAPI、upload 和后台任务使用；
CLI 和评测脚本仍读取 `rag/config.py` 与 `RAG_*` 环境变量。
完整配置见 [`doc/configuration.md`](doc/configuration.md)。

### 3. 解析 PDF 并构建索引

```bash
# 批量解析 data/ 下的 PDF
python -m utils.read_utils --dir data --cache data/paper_cache --prefer auto

# 构建向量索引
python -m rag.build_index
```

每篇论文的产物：

```text
data/paper_cache/<paperId>/
  original.pdf   paper.md   chunk.json   metadata.json   result.json
```

### 4. 启动后端

```bash
uvicorn server.main:app --host 127.0.0.1 --port 8000
```

后端没有 `/` 首页，以下地址才有效：

```text
http://127.0.0.1:8000/docs
http://127.0.0.1:8000/api/v1/health
http://127.0.0.1:8000/api/v1/health/ready
```

API 与 worker 分进程：

```bash
# 终端 1：只启动 API
SERVER_START_WORKER=0 uvicorn server.main:app --host 127.0.0.1 --port 8000

# 终端 2：只启动 worker
python -m server.worker_main
```

### 5. 启动前端

```bash
cd web
source scripts/env.sh
npm install
./scripts/dev.sh
```

打开：

```text
http://127.0.0.1:3000
```

如果后端不在 8000：

```bash
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8891 ./scripts/dev.sh
```

---

## 上传论文

前端右侧面板支持选择 PDF。上传流程：

```text
POST /api/v1/uploads
  → staging
  → PDF 基础校验 + sha256 + 查重
  → 自动创建 ingest run
  → worker: validate → parse → index → activate
  → data/index 原子切换
  → 下一次 chat 自动加载新快照
```

接口示例：

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/uploads \
  -H 'X-User-Id: u1' \
  -F 'session_id=<session_id>' \
  -F 'file=@paper.pdf'
```

详见 [`doc/upload.md`](doc/upload.md)。

---

## API 概览

| 方法 | 路径 | 用途 |
|---|---|---|
| POST | `/api/v1/sessions` | 创建会话 |
| GET | `/api/v1/sessions` | 会话列表 |
| GET | `/api/v1/sessions/{id}/snapshot` | 消息、run、context、进度快照 |
| GET | `/api/v1/sessions/{id}/events` | SSE 事件流 |
| POST | `/api/v1/sessions/{id}/commands` | 提交/取消任务、steer/interrupt |
| GET | `/api/v1/sessions/{id}/context` | 会话摘要与 active paper |
| POST | `/api/v1/uploads` | 上传 PDF |
| GET | `/api/v1/uploads/{id}` | 上传/ingest 状态 |
| GET | `/api/v1/health` | 存活检查 |
| GET | `/api/v1/health/ready` | 配置/模型/索引/SQLite/磁盘检查 |
| GET | `/api/v1/diagnostics` | 结构化诊断 |

命令类型：

```text
submit_query
submit_task
steer_run
interrupt_run
cancel_run
```

完整契约见 [`doc/contracts.md`](doc/contracts.md)，后端细节见 [`doc/backend.md`](doc/backend.md)。

---

## 评测

只校验评测集：

```bash
python eval/run_rag_eval.py --validate-only
```

只跑检索：

```bash
python eval/run_rag_eval.py \
  --retrieval --retrieval-mode vector --top-k 5,10
```

完整 8B 4-bit baseline：

```bash
RAG_DEVICE=cuda PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
python eval/run_rag_eval.py --all --provider local \
  --model-path /abs/path/to/Qwen3-8B --device cuda --load-in-4bit \
  --retrieval-mode vector --top-k 5,10 --answer-top-k 6 \
  --temperature 0 --max-tokens 2048 \
  --run-name final_8b_4bit
```

产物在 `eval/rag_results/<run>/`，已 gitignore。
评测集在 `rag/eval_queries.jsonl`，别名在 `rag/eval_aliases.json`。

---

## 测试

```bash
# 平台配置/提示词/模型/诊断/Agent
python -m unittest discover -s assistant/tests -v

# 后端 API、契约、队列、上传
python -m unittest discover -s server/tests -v

# RAG 核心回归
python eval/test_chunk_types.py
python eval/test_parent_child.py
python eval/test_retrieval.py
python eval/test_rag_eval.py
python eval/test_parser_fallback.py
```

前端：

```bash
cd web
source scripts/env.sh
npm run typecheck
npm run build
```

当前测试状态（本地）：

```text
assistant tests     26 passed
server tests        33 passed
RAG eval core       18 passed
web typecheck/build passed
```

---

## 目录

```text
assistant/       平台层：配置、模型、提示词、诊断、上下文、AgentLoop
config/          app.yaml、prompt 版本文件
data/            PDF 缓存、索引版本、上传 staging、SQLite
deploy/          安装与运行脚本
doc/             架构、契约、评测、上传等文档
eval/            解析质量评测 + RAG 评测
rag/             索引、检索、答案生成、评测核心
server/          FastAPI、SQLite、任务队列、worker、API
utils/read_utils/ PDF 解析、元数据、切块
web/             Next.js + TypeScript 前端
```

---

## 数据与隐私

- 所有运行时缓存、模型下载、npm 缓存和临时文件都限制在项目目录内：
  - Python：`.hf/`、`.cache/`、`.tmp/`、`.uvcache/`
  - 前端：`web/.npm-cache/`、`web/.next/`、`web/.playwright/`
- 服务默认不发送遥测数据。
- 原始 PDF 和 `paper_cache/*/original.pdf` 默认不提交到 git；解析产物和评测集可跟踪。
- 当前认证仍是开发期 `X-User-Id`，不是生产级身份系统。

---

## 已知限制

1. **评测集小**：10 篇论文、60 条 query，不能代表开放域论文问答效果。
2. **引用精度不是事实忠实度**：`citation_precision_gold` 只衡量与 gold 的对齐。
3. **负例引用噪声**：`negative_spurious_citation=0.875`，拒答时仍可能引用片段。
4. **q012 / q033**：指代消歧和特定章节检索仍有失败案例；q033 偶发猜测不存在 chunkId。
5. **4-bit 是容量折中**：16GB 卡上 8B 4-bit 的质量低于 bf16。
6. **不是分布式系统**：单机 SQLite + 单机 worker；没有多租户、Postgres/Redis、任务租约治理。
7. **多轮上下文仍有优化空间**：summary 与 recent history 存在内容重叠，prompt v4 不是专门的多轮 prompt。
8. **上传仍是全局论文库**：所有 session 共享上传内容；暂不支持删除、重传、OCR 审核、多用户权限。
9. **没有 token 流式输出**：当前是 step 事件 + 最终答案。
10. **没有 CI**：测试需本地运行。

---

## 开发约定

- 分支开发，避免直接改 `main`。
- 配置和提示词改动应新增版本，不覆盖已发布版本。
- 评测指标变化必须更新 [`doc/rag_eval_baseline.md`](doc/rag_eval_baseline.md)。
- 新功能应补单元测试；涉及 run/event 的改动必须遵守 [`doc/contracts.md`](doc/contracts.md)。
- 所有数据必须留在项目目录内，不使用共享 `/tmp` 或 `~/.cache`。

---

## 文档

- [`doc/README.md`](doc/README.md) — 文档索引
- [`doc/architecture.md`](doc/architecture.md) — 模块、数据流、解析回退
- [`doc/contracts.md`](doc/contracts.md) — run/event/command/upload 契约
- [`doc/configuration.md`](doc/configuration.md) — YAML 配置、模型、提示词
- [`doc/backend.md`](doc/backend.md) — API、SSE、队列、worker
- [`doc/upload.md`](doc/upload.md) — 上传、ingest、索引快照
- [`doc/rag.md`](doc/rag.md) — 索引/检索/答案配置
- [`doc/rag_eval.md`](doc/rag_eval.md) — 评测方法与指标定义
- [`doc/rag_eval_baseline.md`](doc/rag_eval_baseline.md) — 当前 baseline
- [`doc/项目收尾.md`](doc/项目收尾.md) — 最终交付、限制、backlog

---

## Contributing

1. 从 `main` 创建功能分支，避免直接修改主分支。
2. 改动 run/event/command/upload 契约时，同步更新
   [`doc/contracts.md`](doc/contracts.md) 和对应测试。
3. 提交前至少运行：

```bash
python -m unittest discover -s assistant/tests -v
python -m unittest discover -s server/tests -v
python eval/test_rag_eval.py
cd web && source scripts/env.sh && npm run typecheck && npm run build
```

4. 如果修改了检索/答案行为，请附上
   [`doc/rag_eval_baseline.md`](doc/rag_eval_baseline.md) 的前后对比，而不是只给单条样例。
5. 数据文件、模型权重和本地密钥不要提交。

---

## License

当前仓库尚未提交 `LICENSE` 文件。
在公开发布或接受外部贡献前，请先选择并添加许可证（例如 MIT 或 Apache-2.0）。

---

## Acknowledgements

- [Docling](https://github.com/docling-project/docling) — PDF 解析
- [pypdf](https://github.com/py-pdf/pypdf) — PDF 回退解析
- [Qwen3-Embedding](https://huggingface.co/Qwen) / [Qwen3](https://huggingface.co/Qwen) — 检索与生成模型
- [FastAPI](https://fastapi.tiangolo.com/) / [Next.js](https://nextjs.org/) — 后端与前端
- 所有参与论文数据整理、评测和 bad-case 分析的工作
