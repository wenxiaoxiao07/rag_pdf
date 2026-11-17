# rag_pdf_cloud

面向论文知识库的 PDF 入库链路：**PDF → paper.md → chunk.json**，为后续 RAG 索引提供统一、可引用的正文片段。

- 解析：**Docling 优先，pypdf 自动兜底**（导入失败、解析异常、抽不到正文时回退）。
- 清洗：页眉页脚、摘要、参考文献、文末声明、版权/伦理段落。
- 切块：按 PDF 页码 + Markdown 标题层级，小块合并，句子边界断开。
- 元数据：标题、作者、年份、期刊/会议、DOI；支持手工 sidecar 覆盖。
- 运行时缓存/模型下载固定在项目目录内，不写 `~/.cache` 或共享 `/tmp`。

## 当前状态（2026-11-09）

| 项 | 值 |
|---|---|
| 正式数据集 | `data/paper_cache/` |
| 论文数 | 10 |
| 总页数 | 178 |
| 总 chunk 数 | 547 |
| 解析器 | 10/10 Docling |
| chunker 版本 | 6 |
| 扫描件 OCR | 3 篇成功 |
| RAG 索引/查询 | `rag/` 已实现，Qwen3-Embedding-0.6B 已接入 |
| 答案生成 | `rag/answer.py` 已实现（echo/openai/local），生成模型待配置 |
| 后端 API | `server/` 已实现：POST 命令 + SSE + 快照 + SQLite/内存队列 |

详细审计见 [`doc/chunking_and_quality.md`](doc/chunking_and_quality.md)。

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

## RAG 索引与查询

模型路径先用占位符，填好后：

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

答案生成：

```bash
# 不接模型，先验证检索 → 上下文 → 引用流程
python -m rag.answer "多智能体系统有哪些安全防护技术？" --provider echo --show-context

# OpenAI 兼容接口（vLLM / Ollama / LM Studio / DashScope 兼容模式）
RAG_LLM_BACKEND=openai RAG_LLM_BASE_URL=http://127.0.0.1:8000/v1 \
RAG_LLM_MODEL=Qwen3-8B python -m rag.answer "多智能体系统有哪些安全防护技术？"
```

没有生成模型时 `--provider echo` 也能跑通；真实模型路径/接口见 [`doc/rag.md`](doc/rag.md)。

## 后端 API

```bash
# 默认 echo 生成，先验证 API/SSE 链路
uvicorn server.main:app --host 127.0.0.1 --port 8000

# 接本地生成模型
RAG_LLM_BACKEND=local \
RAG_LLM_MODEL_PATH=/home/user/data/2025/wen/Pre_Models/Qwen3_1.7B \
uvicorn server.main:app --host 127.0.0.1 --port 8000
```

- `POST /api/v1/sessions`
- `POST /api/v1/sessions/{id}/commands`（`submit_query` / `cancel_run`）
- `GET /api/v1/sessions/{id}/snapshot`
- `GET /api/v1/sessions/{id}/events`（SSE）
- `GET /api/v1/runs/{run_id}`、`GET /api/v1/health`
- OpenAPI：`http://127.0.0.1:8000/docs`

详细契约、事件类型和测试见 [`doc/backend.md`](doc/backend.md)。

## 目录

```text
data/                 PDF、sidecar、正式缓存
  paper_cache/        正式数据集（每篇一个目录）
doc/                  项目文档
deploy/               安装/运行脚本与部署说明
eval/                 批量评测脚本（产物在 eval/work，不是正式数据）
rag/                  RAG 索引/检索/答案生成（build_index / query / answer / diagnostics）
server/               后端 API（domain/adapters/services/api + tests）
utils/read_utils/     解析、元数据、切块核心代码
```

## 文档

- [`doc/项目状态.md`](doc/项目状态.md)：当前进度、已完成/未完成、更新记录（活文档）
- [`doc/README.md`](doc/README.md)：文档索引与当前状态
- [`doc/architecture.md`](doc/architecture.md)：模块、两步管线、回退与缓存
- [`doc/data_and_metadata.md`](doc/data_and_metadata.md)：目录约定、metadata、sidecar
- [`doc/chunking_and_quality.md`](doc/chunking_and_quality.md)：切块规则、质量审计、已知噪声
- [`doc/scalability.md`](doc/scalability.md)：数据量增长后的自动化方案
- [`doc/rag.md`](doc/rag.md)：RAG 索引/检索、模型占位、建索引、查询
- [`doc/backend.md`](doc/backend.md)：后端分层、API/SSE/快照、测试
- [`doc/runbook.md`](doc/runbook.md)：重建、验证、评测、RAG 准备、git

## 注意

- `eval/run_eval.py` 的产物在 `eval/work/` 和 `eval/results/`，用于质量评测；后续建索引只读 `data/paper_cache/*/chunk.json`。
- `data/*.pdf` 和 `data/paper_cache/*/original.pdf` 默认被 `.gitignore` 忽略（避免大二进制）；解析后的 `paper.md`/`chunk.json`/`metadata.json`/`result.json` 默认纳入版本控制。
- 手工元数据放在 `data/<文件名>.meta.json`；修改后重跑该篇 CLI 即可（会命中 `paper.md` 缓存，不重跑 Docling）。
