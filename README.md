# rag_pdf_cloud

面向论文知识库的 RAG 项目：**PDF → paper.md → chunk.json → 向量索引 → 检索 → 答案 → 后端 API**。

- 解析：**Docling 优先，pypdf 自动兜底**（导入失败、解析异常、抽不到正文时回退）。
- 清洗：页眉页脚、摘要、参考文献、文末声明、版权/伦理段落。
- 切块：按 PDF 页码 + Markdown 标题层级，小块合并，句子边界断开；
  同章节生成父子块（子块检索、父块回填）。
- 元数据：标题、作者、关键词、年份、期刊/会议、DOI；支持手工 sidecar 覆盖。
- 检索：Qwen3-Embedding-0.6B + numpy 余弦；可选 BM25 + RRF 混合检索、bge-reranker 重排；
  支持 paper/year/section/keyword 过滤。
- 生成：echo / OpenAI 兼容接口 / 本地 transformers 三种 provider；
  16GB 卡跑 Qwen3-8B 可开启 bitsandbytes 4-bit。
- 后端：FastAPI + SSE + 快照，SQLite/内存队列可替换。
- 前端：`web/`，Next.js + TypeScript；调用 Python 后端，不重复实现 RAG。
- 运行时缓存/模型下载/前端依赖缓存固定在项目目录内，不写 `~/.cache` 或共享 `/tmp`。

## 当前状态

10 篇论文、178 页、源 427 个 chunk；索引 418 子块（已排除前置元数据/文末/纯图片）
+ 84 个父块，dim=1024；检索、单轮答案、后端 API/SSE、60 条 RAG 评测集与 baseline 均已跑通。
v11 token 感知切块 + 碎块合并后，60 条检索：section_hit@5 0.942、MRR@10 0.845；
8B 4-bit + prompt v4 生成：citation precision 0.787、recall 0.677。

进度、未完成项和下一步**以 [`doc/项目状态.md`](doc/项目状态.md) 为唯一事实源**；
评测指标见 [`doc/rag_eval_baseline.md`](doc/rag_eval_baseline.md)。

## 快速开始

```bash
source .venv/bin/activate

# 单篇：解析 + 切块 + 元数据
python -m utils.read_utils "data/某论文.pdf" --cache data/paper_cache --prefer auto

# 批量：data/ 下所有 PDF
python -m utils.read_utils --dir data --cache data/paper_cache --prefer auto
```

每篇产物固定在 `data/paper_cache/<paperId>/`：

```text
original.pdf  paper.md  chunk.json  metadata.json  result.json
```

## 前端（TypeScript）

```text
web/  Next.js + React + TypeScript
```

前端只负责会话、消息流、sources、取消和 SSE；检索/embedding/reranker/LLM 仍在
`server/` 的 Python 后端。启动：

```bash
# 终端 1：Python 后端（默认 dev profile：echo，不需要 GPU）
uvicorn server.main:app --host 127.0.0.1 --port 8000

# 终端 2：前端
cd web
./scripts/dev.sh
```

首次安装依赖：

```bash
cd web
source scripts/env.sh
npm install
```

后端配置优先读 `config/app.yaml`，用 profile 切换本地/API 模型：

```bash
ASSISTANT_PROFILE=local-gpu uvicorn server.main:app --host 127.0.0.1 --port 8000
```

旧的 `RAG_*` / `SERVER_*` 环境变量仍然兼容。详见
[doc/configuration.md](doc/configuration.md)。

`web/scripts/env.sh` 会把 npm/Next/Playwright 等缓存限制在 `web/` 内，
`TMPDIR` 指向项目根目录 `.tmp/`。

## RAG 索引与查询

`rag/config.py` 默认指向本机 Qwen3-Embedding-0.6B；也可用环境变量覆盖：

```bash
export RAG_EMBEDDING_MODEL=/abs/path/to/Qwen3-Embedding-0.6B

python -m rag.build_index
python -m rag.query "大模型如何用于自动化渗透测试？" --top-k 5
```

没有模型时，用 `hash` 后端验证索引/查询流程：

```bash
python -m rag.build_index --backend hash --output-dir .tmp/rag_smoke
python -m rag.query "自动化渗透测试" --backend hash --index-dir .tmp/rag_smoke
```

## 答案生成

```bash
# 不接模型，先验证检索 → 上下文 → 引用流程
python -m rag.answer "多智能体系统有哪些安全防护技术？" --provider echo --show-context

# OpenAI 兼容接口（vLLM / Ollama / LM Studio / DashScope 兼容模式）
RAG_LLM_BACKEND=openai RAG_LLM_BASE_URL=http://127.0.0.1:8000/v1 \
RAG_LLM_MODEL=Qwen3-8B python -m rag.answer "多智能体系统有哪些安全防护技术？"

# 本地 transformers（1.7B 用于流程验证，8B 用于正式效果）
RAG_LLM_BACKEND=local RAG_LLM_MODEL_PATH=/abs/path/to/Qwen3-8B \
python -m rag.answer "多智能体系统有哪些安全防护技术？"
```

详细模型配置见 [`doc/rag.md`](doc/rag.md)。

## 后端 API

```bash
# 默认 echo 生成，先验证 API/SSE 链路
uvicorn server.main:app --host 127.0.0.1 --port 8000

# 接本地生成模型
RAG_LLM_BACKEND=local RAG_LLM_MODEL_PATH=/abs/path/to/Qwen3-8B \
uvicorn server.main:app --host 127.0.0.1 --port 8000
```

- `POST /api/v1/sessions`
- `POST /api/v1/sessions/{id}/commands`（`submit_query` / `cancel_run`）
- `GET /api/v1/sessions/{id}/snapshot`
- `GET /api/v1/sessions/{id}/events`（SSE）
- `GET /api/v1/runs/{run_id}`、`GET /api/v1/health`
- OpenAPI：`http://127.0.0.1:8000/docs`

详细契约、事件类型和测试见 [`doc/backend.md`](doc/backend.md)。

## 评测

```bash
# 只校验评测集与 gold 映射（不加载模型）
python eval/run_rag_eval.py --validate-only

# 检索 + 生成 baseline
python eval/run_rag_eval.py --all --provider local \
  --model-path /abs/path/to/Qwen3-1.7B --top-k 5,10 --answer-top-k 6
```

产物在 `eval/rag_results/<run>/`（已 gitignore）；tracked 摘要写到
`doc/rag_eval_baseline.md`。

## 目录

```text
archive/              已归档、当前链路未使用的模块
data/                 PDF、sidecar、正式缓存
  paper_cache/        正式数据集（每篇一个目录）
doc/                  项目文档
deploy/               安装/运行脚本与部署说明
eval/                 解析质量评测 + RAG 评测（产物在 eval/work、eval/rag_results）
rag/                  RAG 索引/检索/答案生成/评测核心
server/               后端 API（domain/adapters/services/api + tests）
utils/read_utils/     解析、元数据、切块核心代码
```

## 文档

完整文档索引见 [`doc/README.md`](doc/README.md)。最常用的几篇：

- [`doc/项目状态.md`](doc/项目状态.md)：**唯一活文档**，进度、已完成/未完成、下一步
- [`doc/architecture.md`](doc/architecture.md)：模块划分、数据流、缓存
- [`doc/rag.md`](doc/rag.md)：索引/检索/答案配置与命令
- [`doc/rag_eval_baseline.md`](doc/rag_eval_baseline.md)：当前检索/生成 baseline
- [`doc/backend.md`](doc/backend.md)：后端分层、API/SSE、测试

## 注意

- `eval/run_eval.py` 是**解析质量评测**（产物在 `eval/work/`、`eval/results/`）；
  `eval/run_rag_eval.py` 是 **RAG 评测**（产物在 `eval/rag_results/`）。两者都不是正式数据。
- 建索引只读 `data/paper_cache/*/chunk.json`，不要从 `eval/work` 建索引。
- `data/*.pdf` 和 `data/paper_cache/*/original.pdf` 默认被 `.gitignore` 忽略（避免大二进制）；
  解析后的 `paper.md`/`chunk.json`/`metadata.json`/`result.json` 默认纳入版本控制。
- 手工元数据放在 `data/<文件名>.meta.json`；修改后重跑该篇 CLI 即可（会命中 `paper.md` 缓存）。
