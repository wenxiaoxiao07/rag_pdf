# RAG 索引与检索

## 目标

```text
data/paper_cache/*/chunk.json
  → 子块文本 embedding
  → data/index/{embeddings.npy, chunks.jsonl, parents.jsonl, manifest.json}
  → python -m rag.query "问题" --top-k 5
```

当前索引 418 个子块（源 427，排除 front_matter/back_matter/image）、84 个父块；
用 numpy 做余弦暴力检索即可（毫秒级），后续可换 FAISS/Chroma/Qdrant。

## 代码

```text
rag/
├── config.py         模型路径、索引目录、query instruction、batch/device
├── embedder.py       Qwen3Embedder（transformers 直接加载）+ HashEmbedder（smoke）
├── index_store.py    manifest/chunks/parents/embeddings 统一加载与一致性检查
├── build_index.py    读 chunk.json，embedding 子块，写索引 + parents.jsonl
├── bm25.py           轻量 BM25：中文 char bigram + 英文 token
├── reranker.py       bge-reranker-base cross-encoder 封装
├── retriever.py      唯一检索实现：vector/bm25/hybrid + rerank + 父块回填
├── query.py          检索 CLI（薄封装）
├── answer_service.py 检索 → 上下文 → LLM → 引用校验
├── llm.py            echo / openai / local provider
├── answer.py         答案 CLI
├── diagnostics.py    分块质量诊断
└── evaluation.py     RAG 评测核心
```

## Embedding 模型

正式模型：**Qwen3-Embedding-0.6B**（1024 维，last-token pooling，L2 normalize）。

- query 侧使用官方 instruction：
  `Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery:`
- document 侧不加 instruction。
- 模型目录可以在项目外；代码只读，不复制。
- 如果使用 HF 仓库名而不是本地路径，模型会下载到项目 `.hf`（`runtime_env.py` 已固定）。

模型路径三选一（`rag/config.py` 已默认指向本机路径）：

```bash
# 1. 环境变量（推荐，临时）
export RAG_EMBEDDING_MODEL=/abs/path/to/Qwen3-Embedding-0.6B

# 2. 编辑 rag/config.py 的 EMBEDDING_MODEL

# 3. 单次命令覆盖
python -m rag.build_index --model /abs/path/to/Qwen3-Embedding-0.6B
```

本机已检测到两个完整模型目录，任选其一：

```text
/home/user/data/2025/wen/Pre_Models/Qwen3-Embedding-0.6B
/home/user/data/2025/gs/models/Qwen3-Embedding-0.6B
```

> 注意：`rag/embedder.py` 里的 `PLACEHOLDER` 只是判断“是否已填写模型”的哨兵，
> 不要把它改成真实模型路径；真实路径只填 `EMBEDDING_MODEL` 或环境变量。

没有模型时，可以先用 `hash` 后端验证索引/查询流程（检索质量没有意义）：

```bash
python -m rag.build_index --backend hash --output-dir .tmp/rag_smoke
python -m rag.query "自动化渗透测试" --backend hash --index-dir .tmp/rag_smoke --top-k 3
```

## 建索引

```bash
export RAG_EMBEDDING_MODEL=/abs/path/to/Qwen3-Embedding-0.6B
python -m rag.build_index
```

默认产物：

```text
data/index/
├── embeddings.npy   float32, L2 normalized, (418, 1024)
├── chunks.jsonl     每行一个子块（元数据 + content + parent_chunk_id + keywords）
├── parents.jsonl    每行一个父块（content + child_ids，不参与 embedding）
└── manifest.json    backend/model/dim/chunk_count/parent_count/source_chunk_count/
                     chunk_type_counts/excluded_types/query_instruction/…
```

当前实测：10 篇、源 427 chunks、索引 418 子块、84 父块、dim=1024、索引约 2.9 MB。

`data/index/` 是生成物，已加入 `.gitignore`；换模型或 chunker 版本变化后重建。

默认过滤与增量重建：

```bash
# 默认排除 front_matter/back_matter/image（title/abstract/table 保留）
python -m rag.build_index

# 临时索引全部非空块（纯图片块内容为空，仍不会进入索引）
python -m rag.build_index --exclude-types ""

# 只改了一部分 chunk 内容时，复用旧索引中未变化块的 embeddings
python -m rag.build_index --reuse-embeddings-from /path/to/old/index
```

## 查询

```bash
python -m rag.query "大模型如何用于自动化渗透测试？" --top-k 5
python -m rag.query "恶意域名检测 异构图 大语言模型" --top-k 3
```

过滤：

```bash
# 按 paperId（精确）
python -m rag.query "多智能体安全" --paper-id "多智能体系统安全防护技术研究综述"

# 按年份
python -m rag.query "自动化渗透测试" --year 2024

# 按章节子串（section / section_path）
python -m rag.query "攻击图 强化学习" --section "自动化渗透"

# 按论文关键词子串（metadata.keywords）
python -m rag.query "安全防护" --keyword "多智能体系统"
```

### 检索模式

```bash
# 默认：纯向量
python -m rag.query "多智能体系统安全防护" --retrieval-mode vector

# 只用 BM25
python -m rag.query "多智能体系统安全防护" --retrieval-mode bm25

# 混合：向量 + BM25 → RRF
python -m rag.query "多智能体系统安全防护" \
  --retrieval-mode hybrid --candidate-k 20 --bm25-weight 0.05

# 混合 + cross-encoder 重排
python -m rag.query "多智能体系统安全防护" \
  --retrieval-mode hybrid --candidate-k 20 --bm25-weight 0.05 \
  --rerank --rerank-model /home/user/data/2025/wen/Pre_Models/bge-reranker-base \
  --rerank-top-n 10
```

- `vector`：Qwen3-Embedding 余弦相似度；
- `bm25`：中文 char bigram + 英文/数字 token，关键词 metadata 拼入文档；
- `hybrid`：两路各取 `candidate-k`，用 RRF 融合，`bm25-weight` 控制 BM25 权重；
- `--rerank`：对召回 top-N 用 bge-reranker-base 重排，再截断到 top-k；
- 默认仍是 `vector`，避免未验证的行为变化。

JSON 输出：

```bash
python -m rag.query "大模型 渗透测试" --top-k 3 --json
```

查询结果包含：`score`、`chunkId`、`parent_chunk_id`、`paperId`、`title`、`authors`、
`keywords`、`year`、`section`、`section_path`、`page_start/page_end`、`content`。
`retriever.parent(chunkId)` 可取父块；`neighbors()` 优先返回同一父块内的兄弟块。

## 答案生成

核心逻辑在 `rag/answer_service.py`（`answer_question`）；CLI（`rag/answer.py`）和后端 worker
（`server/adapters/rag_unit.py`）共用同一份逻辑。

`rag/answer.py`：检索 top-k chunks → 组装带 `chunkId` 的上下文 → 调用 LLM → 输出答案 + 来源。
后端 API/SSE 见 [backend.md](backend.md)。

### 三种 provider

| provider | 用途 | 配置 |
|---|---|---|
| `echo` | 不接模型，先验证检索/上下文/引用流程 | 默认 |
| `openai` | OpenAI 兼容接口（vLLM / Ollama / LM Studio / DashScope 兼容模式） | `RAG_LLM_BASE_URL`、`RAG_LLM_MODEL`、`RAG_LLM_API_KEY` |
| `local` | 本地 transformers 生成模型 | `RAG_LLM_MODEL_PATH` |

### 先跑通（不接模型）

```bash
python -m rag.answer "多智能体系统有哪些安全防护技术？" --provider echo --top-k 3 --show-context
```

会打印检索上下文、echo 答案和 sources；echo 会引用第一个 chunkId，用于验证引用提取。

### 接 OpenAI 兼容接口

```bash
RAG_LLM_BACKEND=openai \
RAG_LLM_BASE_URL=http://127.0.0.1:8000/v1 \
RAG_LLM_MODEL=Qwen3-8B \
python -m rag.answer "多智能体系统有哪些安全防护技术？" --top-k 6
```

常见配置：

- **vLLM**：`RAG_LLM_BASE_URL=http://127.0.0.1:8000/v1`，`RAG_LLM_MODEL` 用启动时的 `--served-model-name`；
- **Ollama**：`RAG_LLM_BASE_URL=http://localhost:11434/v1`，`RAG_LLM_MODEL=qwen3:8b`；
- **LM Studio**：`RAG_LLM_BASE_URL=http://localhost:1234/v1`，`RAG_LLM_MODEL` 用模型列表里的名字；
- **DashScope 兼容模式**：`RAG_LLM_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1`，
  `RAG_LLM_API_KEY=...`，`RAG_LLM_MODEL=qwen-plus` 等；
- 本地服务通常不需要 API key，留空即可。

### 接本地 transformers 模型

```bash
RAG_LLM_BACKEND=local \
RAG_LLM_MODEL_PATH=/abs/path/to/Qwen3-8B \
RAG_LLM_LOAD_IN_4BIT=1 \
python -m rag.answer "多智能体系统有哪些安全防护技术？" --top-k 6
```

- 8B bf16 约 16GB，16GB 卡会 OOM；使用 `--load-in-4bit` 或
  `RAG_LLM_LOAD_IN_4BIT=1`，权重约 5.7GB；
- 4-bit 需要 `bitsandbytes`；当前 `.venv` 已安装；
- `local` 模式会在同一进程同时加载 embedding 和生成模型；4-bit 后
  16GB 卡可同时容纳 embedding + 8B + KV cache；
- 也可以改用 OpenAI 兼容服务（vLLM/Ollama）把生成放到另一个进程；
- Qwen3 默认关闭 thinking；需要推理过程时加 `--enable-thinking`，并把 `--max-tokens` 调到
  4096 左右，否则 `<think>` 会挤占答案 token；
- 1.7B 可以跑通流程，但答案完整度和细节有限；正式使用建议 4B/8B 或 vLLM/Ollama。
- 长文本/高并发建议用 vLLM 或 Ollama，本地 `transformers` 更适合验证；
- 模型路径可以在项目外，代码只读；HF 仓库名会下载到项目 `.hf`。

### 上下文与引用

- 默认取 top-k=6；`--neighbors 1` 会把每个命中块的前后相邻块一起带入；
- 命中子块有父块时，默认把父块完整上下文送入 LLM；`--no-parents` 可关闭；
- 上下文块包含 `chunkId` 或 `parentId`、论文标题/年份、章节路径、页码、正文；
  父块会额外列出“可引用子块”；
- system prompt 要求：只依据检索片段回答、每个结论标注 `[chunkId]`、
  父块 `parentId` 只用于定位、引用必须使用子块 chunkId、片段不足时明确说无法回答；
- `answer.py` 会检查回答里的引用是否都在上下文中，`invalid_citations` 会告警；
- `--json` 输出 `answer / citations / invalid_citations / sources`；
- 支持 `--paper-id`、`--year`、`--section`、`--keyword` 过滤；
- `--temperature` 默认 0，`--max-tokens` 默认 2048，`--max-context-chars` 默认 12000；
- `--enable-thinking` 默认关闭；Qwen3 打开后请同步增大 `--max-tokens`。

### 注意

- 生成模型路径/接口目前是占位符，需要你填写；脚本不会自动下载大模型。
- 前置元数据已在索引层排除；剩余噪声主要是 OCR/页序错位和表格 Markdown，
  见 [chunking_and_quality.md](chunking_and_quality.md) 的“已知非阻塞噪声”。
- `echo` 不是真实答案，只用于验证流程。

## 当前验证

- `hash` 后端：索引流程正常（检索质量没有意义，只用于 smoke test）。
- Qwen3-Embedding-0.6B：GPU、dim=1024、向量归一化正常。
- 真实查询：
  - `大模型如何用于自动化渗透测试？` → 自动化渗透测试综述（0.7107）、PentestGPT（0.7076）等；
  - `恶意域名检测 异构图 大语言模型` → 王闪闪那篇前 3 条（0.8584 / 0.8258 / 0.8173）。
- 正式 `data/index/` 已生成（源 427 → 索引 418 子块、84 父块，dim=1024，
  `index_version=6`）；chunk 或模型变化后运行 `python -m rag.build_index` 重建。

### V9 → V11 检索实验（60 条，2026-11-21）

| 配置 | section_hit@5 | MRR@10 | noise@5 | section_hit@10 |
|---|---:|---:|---:|---:|
| v9 vector | 0.923 | 0.763 | 0.123 | 0.942 |
| v9 hybrid + rerank | 0.942 | 0.771 | 0.096 | 0.962 |
| v10 vector（默认） | 0.942 | 0.830 | 0.115 | 0.962 |
| v10 hybrid | 0.942 | 0.836 | 0.119 | 0.962 |
| v10 hybrid + rerank | 0.923 | 0.782 | 0.100 | 0.962 |
| v11 vector（默认） | 0.942 | **0.845** | 0.115 | 0.962 |

结论：

- v10 把 MRR 从 0.763 提升到 0.830；
- v11 合并 1 个碎块后 MRR 进一步提升到 **0.845**，@5 保持 0.942；
- v10/v11 修复 q029@5、q027@10，q039 保持命中；
- q012/q033 仍未命中，属于 query 歧义/语义问题；
- 子块 300–600 token，bge-reranker-base 的 512 上限会截断，
  重排反而使 MRR 下降；默认关闭 rerank；
- 默认检索仍为 `vector`，hybrid 可选用。

## 重建规则

- `data/paper_cache` 的 chunk 内容/chunker 版本变化 → 重建索引；
- 更换 embedding 模型或维度 → 重建索引（query 会检查维度是否一致）；
- `data/index` 不入 git，避免把模型相关产物提交进去。

## 分块诊断

只读诊断当前索引的 chunk 质量：

```bash
python -m rag.diagnostics
python -m rag.diagnostics --json
```

统计字符/token 长度分布、句末标点、标题开头/重复标题、跨页块、空 section_path、
纯图片块、前置元数据类、表格类、重复块，并打印最小块/前置元数据示例。
详细的分块优化分析与方案见 [项目优化清单.md](项目优化清单.md) 第 6 节。

## 规模扩展

- 当前索引 418 子块 / 84 父块：numpy 余弦足够；
- 1 万+：换 FAISS（本地、快）或 Chroma/Qdrant（元数据过滤/增量）；
- 查询时每次加载 0.6B 模型约几秒；高频查询可做常驻服务或缓存 query embedding；
- 嵌入模型/索引版本应写入 manifest，重建时据此判断。

## 已知检索质量问题

P0 后前置元数据/文末/纯图片块已不进入索引；当前剩余问题主要是：

- 4 条语义/对比类 query 仍未命中（q012/q027/q029/q033），需要 BM25/reranker；
- 表格 Markdown 和部分 OCR/页序噪声仍会影响向量相似度；
- 父子块只改善答案上下文，不改变子块向量检索指标。

优化 backlog 见 [项目优化清单.md](项目优化清单.md)。
