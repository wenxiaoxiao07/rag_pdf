# 配置、模型与提示词

## 文件

```text
config/
  app.yaml                 # 主配置 + profiles
  prompts/
    answer.v4.yaml         # 版本化系统提示词
```

`config/app.local.yaml` 不提交，可用于本地覆盖；当前实现优先使用
`ASSISTANT__*` 环境变量。

## 优先级

```text
代码默认值
  < config/app.yaml defaults
  < selected profile
  < RAG_*/SERVER_* 兼容环境变量
  < ASSISTANT__* 环境变量
```

选择 profile：

```bash
export ASSISTANT_PROFILE=local-gpu
# 或
python -m server
```

内置 profile：

| profile | 用途 |
|---|---|
| `dev` | echo + qwen3 embedding，不加载生成模型 |
| `local-gpu` | 本地 transformers + 4-bit |
| `api` | OpenAI 兼容接口 |
| `test` | echo + hash embedding，不加载模型 |

## 密钥

YAML 只写环境变量名：

```yaml
api_key_env: RAG_LLM_API_KEY
```

运行模型时从环境读取，不写入 YAML、事件、日志或 snapshot。
`config.to_snapshot()` 只包含配置结构，不包含解析后的密钥。每个新 run 会把这个
snapshot 和 `config_hash` 写入 `runs.config_json`，后续配置变化不会改变已入队
run 的行为。

## 运行时

```yaml
runtime:
  queue_backend: sqlite   # sqlite | memory
  lease_seconds: 60
  max_attempts: 2
  max_background_runs: 2
```

`sqlite` 使用 `data/server.sqlite3` 的 `tasks` 表，支持 API/worker 分进程；
`memory` 只适合测试或单进程。`python -m server.worker_main` 启动独立 worker。

## 上传

```yaml
uploads:
  max_bytes: 52428800
  max_pages: 300
  allowed_extensions: [".pdf"]
  max_uploads_per_user: 200
  staging_ttl_hours: 24
```

上传需要 FastAPI 的 `python-multipart` 依赖；文件先进入
`data/uploads` staging，再由 ingest task 写入 `paper_cache`。

## 模型

```yaml
models:
  chat:
    default: echo
    definitions:
      echo: {provider: echo}
      local-qwen: {provider: local, model_path: ...}
      api-qwen: {provider: openai, model: ..., base_url: ..., api_key_env: ...}
  embedding:
    default: qwen3
    definitions:
      qwen3: {provider: qwen3, model_path: ...}
      hash: {provider: hash}
```

`assistant/models.py` 的 `ModelRegistry`：

- 按 id 懒加载；
- chat 复用 `rag.llm.build_llm_client`；
- embedding 复用 `rag.embedder.build_embedder`；
- 同进程内每个模型只构造一次；
- `health(kind, id, deep=False)` 默认不加载 8B 模型。

## 提示词

提示词文件是不可变版本：

```yaml
id: answer
version: v4
variables: [question, context]
system: |
  ...
user: |
  问题：{{ question }}
  ...
```

`assistant/prompts.py`：

- 使用 sandbox Jinja2 + `StrictUndefined`；
- 支持 `answer@v4` 和 `answer@4`；
- 计算并保存 `sha256`；
- 每个 run 的 `prompt_id` / `prompt_version` / `prompt_hash` 进入结果。

`answer.v4.yaml` 与改造前的 `SYSTEM_PROMPT` / `_build_messages` 有逐字 parity 测试。

## 兼容旧环境变量

以下变量仍可用，会被映射到新配置：

```text
RAG_LLM_BACKEND / RAG_LLM_MODEL / RAG_LLM_MODEL_PATH
RAG_LLM_BASE_URL / RAG_LLM_API_KEY
RAG_EMBEDDING_BACKEND / RAG_EMBEDDING_MODEL
RAG_RETRIEVAL_MODE / RAG_RERANK / RAG_RERANK_MODEL
RAG_ANSWER_TOP_K / RAG_ANSWER_MAX_CONTEXT_CHARS
SERVER_HOST / SERVER_PORT / SERVER_START_WORKER / ...
```

## 验证

```bash
python -m unittest discover -s assistant/tests -v
python -m unittest discover -s server/tests -v
python -m assistant.diagnostics --json
```
