# 后端架构（前后端分离 MVP）

目标：把 RAG 能力包装成可测试、可替换的后端服务，web / 调度 / 执行解耦。

`server/` 仍是**唯一的 Python RAG 后端**；`web/` 的 TypeScript 前端只调用这里的
REST/SSE，不重写检索、embedding、reranker 或 LLM 编排。

## 目录与分层

```text
server/
├── domain/          领域模型 + 端口协议（不依赖 FastAPI/SQLite/rag）
│   ├── models.py    Session / Run / Event / Task / AnswerResult
│   └── ports.py     Store / TaskQueue / AnswerUnit 协议
├── adapters/        可替换实现
│   ├── sqlite_store.py   SQLite：会话、run、命令幂等、事件日志、快照
│   ├── memory_queue.py   进程内任务队列（后续换 Redis/Celery）
│   └── rag_unit.py       唯一直接依赖 rag 包的执行器适配
├── services/
│   ├── scheduler.py  命令校验、幂等、会话状态机、入队
│   └── worker.py     消费任务、执行 AnswerUnit、写结果、发事件
├── api/
│   ├── schemas.py    Pydantic 请求模型
│   ├── security.py   简单内存限流
│   └── routes.py     POST 命令 / 快照 / SSE / run / health
├── main.py           create_app() + uvicorn 入口
└── tests/            FakeAnswerUnit 驱动的 API 测试
```

关键点：

- `services` 只依赖 `domain/ports.py`，不 import FastAPI、SQLite、rag；
- 只有 `adapters/rag_unit.py` import `rag.*`；
- 测试通过 `create_app(..., answer_unit=FakeAnswerUnit())` 注入假执行器，不加载 embedding/LLM；
- 后续换 Postgres / Redis 只改 adapters，不动调度/worker/API。

## API

### 创建会话

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/sessions \
  -H 'Content-Type: application/json' -H 'X-User-Id: u1' -d '{}'
```

### 提交 / 控制命令

```bash
# 提交查询
curl -s -X POST http://127.0.0.1:8000/api/v1/sessions/<sid>/commands \
  -H 'Content-Type: application/json' -H 'X-User-Id: u1' \
  -d '{"command_id":"c1","type":"submit_query","payload":{"query":"多智能体系统有哪些安全防护技术？","top_k":6,"keyword":"多智能体系统","use_parents":true}}'

# 取消
curl -s -X POST http://127.0.0.1:8000/api/v1/sessions/<sid>/commands \
  -H 'Content-Type: application/json' -H 'X-User-Id: u1' \
  -d '{"command_id":"c2","type":"cancel_run","payload":{"run_id":"<run_id>"}}'

# 后台任务
curl -s -X POST http://127.0.0.1:8000/api/v1/sessions/<sid>/commands \
  -H 'Content-Type: application/json' -H 'X-User-Id: u1' \
  -d '{"command_id":"c3","type":"submit_task","payload":{"task_type":"compare","query":"比较两篇论文","paper_ids":["p1","p2"]}}'

# 给运行中的后台任务追加要求
curl -s -X POST http://127.0.0.1:8000/api/v1/sessions/<sid>/commands \
  -H 'Content-Type: application/json' -H 'X-User-Id: u1' \
  -d '{"command_id":"c4","type":"steer_run","payload":{"run_id":"<run_id>","message":"补充实验结果","mode":"queue"}}'

# 打断后台任务
curl -s -X POST http://127.0.0.1:8000/api/v1/sessions/<sid>/commands \
  -H 'Content-Type: application/json' -H 'X-User-Id: u1' \
  -d '{"command_id":"c5","type":"interrupt_run","payload":{"run_id":"<run_id>"}}'
```

- 提交返回 `202 + {command_id, run_id, status, kind, lane}`；
- `payload` 可选 `keyword`（按论文关键词过滤）和 `use_parents`（默认 `true`，
  命中子块时回填父块上下文）；
- `command_id` 幂等，重复提交返回同一 run（status 取当前 run 状态）；
- 同一会话同时只允许一个非终态 foreground run，冲突返回 409；background run
  的数据模型已预留，Phase 2 接入 API。
- 同一 `command_id` 复用不同 payload 返回 `409 command_id_conflict`。

后台任务由 `assistant/runtime/agent_loop.py` 执行，是一个有界流水线：

```text
retrieve -> summarize / compare -> cite.validate
```

`steer_run` 写入 `run_inbox`，agent 在 retrieval 前后读取并加入下一轮 prompt；
`interrupt_run` 设置 cancel 意图，worker 在安全点结束任务。不执行任意代码、
不访问外部网络、不做多 Agent 规划。

### 上传

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/uploads \
  -H 'X-User-Id: u1' \
  -F 'session_id=<sid>' \
  -F 'file=@paper.pdf'
```

上传返回 `202 {upload_id, run_id, status:queued}`；文件进入 staging，
自动创建 ingest run，由 worker 解析、切块、构建 `index_versions/<snapshot>`
并原子切换 `data/index`。详见 [upload.md](upload.md)。

### 会话列表

```bash
curl -s 'http://127.0.0.1:8000/api/v1/sessions?limit=30' -H 'X-User-Id: u1'
```

返回 `{items: [...]}`，包含 `title`（首条用户消息）、`last_message` 和
`last_message_at`。

### 会话上下文

```bash
curl -s http://127.0.0.1:8000/api/v1/sessions/<sid>/context -H 'X-User-Id: u1'
```

返回 `summary`、`active_paper_id`、`last_citations`、`turn_count`。
worker 每轮完成后更新摘要和 active paper；追问中的“它/该文/这篇”会用上一轮
用户问题做保守改写，并在指代明确时优先使用 active paper 过滤。

### 快照

```bash
curl -s http://127.0.0.1:8000/api/v1/sessions/<sid>/snapshot -H 'X-User-Id: u1'
```

返回：

```json
{
  "session": {"id": "...", "status": "idle", "active_run_id": null, "last_seq": 8},
  "messages": [{"role": "user", "kind": "chat"}, {"role": "assistant", "kind": "chat"}],
  "active_run": null,
  "active_foreground_run": null,
  "active_background_runs": [],
  "runs": [],
  "run_progress": {},
  "context": null,
  "last_seq": 8,
  "has_more_messages": false,
  "next_before": null
}
```

### SSE 事件流

```bash
curl -N 'http://127.0.0.1:8000/api/v1/sessions/<sid>/events?after=0&user_id=u1'
```

- 每行事件：`id: <seq>` + `data: <JSON>`；
- 断线重连带 `Last-Event-ID` 或 `?after=<last_seq>`；
- 事件类型：
  - `run.queued`
  - `run.started`
  - `step.started` / `step.completed` / `step.failed`
  - `retrieval.completed`
  - `message.created`
  - `run.completed`（canonical）
  - `answer.completed`（chat 兼容别名，后续移除）
  - `run.cancelling`
  - `run.cancelled`
  - `run.failed`
  - `run.interrupting`
  - `message.injected`
- 事件 envelope 带 `event_version` / `durable` / `seq`；`seq` 按 session 单调递增。
- step 事件同时更新 `run_progress`，用于刷新页面后恢复当前阶段。
- `EventSource` 不能自定义 header，MVP 用 `?user_id=` 作为开发期身份；真实部署应换成同站 Cookie 或短时效 stream token。

### Run / Health

```bash
curl -s http://127.0.0.1:8000/api/v1/runs/<run_id> -H 'X-User-Id: u1'
curl -s http://127.0.0.1:8000/api/v1/health
curl -s http://127.0.0.1:8000/api/v1/health/ready
curl -s http://127.0.0.1:8000/api/v1/diagnostics
```

`/health` 是轻量存活检查；`/health/ready` 会检查配置、提示词、模型配置、
索引、SQLite 和磁盘，异常时返回 503。`python -m assistant.diagnostics --json`
可在终端做同样的检查。

OpenAPI 文档：`http://127.0.0.1:8000/docs`。

## 启动

配置来自 `config/app.yaml`，profile 用 `ASSISTANT_PROFILE` 选择；旧的
`RAG_*` / `SERVER_*` 环境变量仍然兼容。详见 [configuration.md](configuration.md)。

```bash
# 默认 LLM provider 是 echo（不接生成模型，验证链路）
uvicorn server.main:app --host 127.0.0.1 --port 8000

# 接本地生成模型（1.7B 用于流程验证，8B 用于正式效果）
RAG_LLM_BACKEND=local \
RAG_LLM_MODEL_PATH=/home/user/data/2025/wen/Pre_Models/Qwen3_8B \
RAG_LLM_LOAD_IN_4BIT=1 \
uvicorn server.main:app --host 127.0.0.1 --port 8000

# 接 OpenAI 兼容服务
RAG_LLM_BACKEND=openai \
RAG_LLM_BASE_URL=http://127.0.0.1:8000/v1 \
RAG_LLM_MODEL=Qwen3-8B \
uvicorn server.main:app --host 127.0.0.1 --port 8001

# 启用混合检索 + 重排（可选；默认 vector）
# 注意：v10 子块 300–600 token，bge-reranker-base 的 512 上限会截断，
# 当前 v10 默认不建议开启 rerank。
RAG_RETRIEVAL_MODE=hybrid \
RAG_RETRIEVAL_CANDIDATE_K=20 \
RAG_BM25_WEIGHT=0.05 \
RAG_RERANK=1 \
RAG_RERANK_MODEL=/home/user/data/2025/wen/Pre_Models/bge-reranker-base \
RAG_RERANK_TOP_N=10 \
uvicorn server.main:app --host 127.0.0.1 --port 8000
```

也可以用 `python -m server`。注意：`uvicorn` 和 RAG 的 LLM 服务不要占用同一个端口（示例里 RAG 服务用 8001）。

单机 API/worker 分进程：

```bash
# API 进程只接 HTTP/SSE
SERVER_START_WORKER=0 uvicorn server.main:app --host 127.0.0.1 --port 8000

# worker 进程消费同一个 SQLite tasks 表
python -m server.worker_main
```

8B bf16 在 16GB 卡上会与 embedding 一起 OOM；启动时加
`RAG_LLM_LOAD_IN_4BIT=1`（依赖 `bitsandbytes`），权重约 5.7GB。

## 测试

```bash
python -m unittest discover -s server/tests -v
python -m unittest discover -s assistant/tests -v
```

测试使用 `FakeAnswerUnit`，不加载 embedding/LLM，覆盖：

- 提交 → worker → completed；
- 快照一致性；
- command_id 幂等 / 同 ID 不同 payload 409；
- 跨用户 403；
- queued run 取消；
- 终态幂等、seq 单调、SQLite 迁移、双车道唯一约束；
- health。

SSE 可以手工用 `curl -N` 验证，或用 `TestClient.stream`。

## 存储与队列

- `data/server.sqlite3`：会话/run/事件/命令幂等/run_progress/session_context/tasks/run_inbox/uploads
  （已加入 `.gitignore`，schema 当前为 v7）；
- `SQLiteTaskQueue`：`tasks` 表 + claim/lease/extend/ack/nack，支持单机多进程；
- `MemoryTaskQueue`：进程内模式，适合测试或 `SERVER_QUEUE_BACKEND=memory`；
- `Worker`：claim 任务后执行；heartbeat 延长 lease；成功 ack，异常 nack/重试；
- `python -m server.worker_main`：只启动 worker；API 进程用
  `SERVER_START_WORKER=0` 启动；
- 后续水平扩展：实现 `Store` 的 Postgres 版本 + `TaskQueue` 的 Redis/Celery 版本，services 不用改。

## 当前限制（MVP）

- 一个会话同时只允许一个 foreground run（409）；background run 的数据模型已预留，API/worker 双车道在 Phase 2 实现；
- 还没有 token 级流式输出；SSE 先推 `retrieval.completed` + 最终 `run.completed`；
- 运行中取消是协作式的：worker 在检索后/生成后检查；本地生成模型无法中途逐 token 中断；
- 鉴权是开发期 `X-User-Id`，限流是进程内内存版；
- 单 worker、单进程；多 worker 需要 Postgres/Redis 与任务租约（SQLite 字段已预留）；
- 还没有多轮对话、答案忠实度评测、人工审批；检索/生成 baseline 已建（见
  [rag_eval_baseline.md](rag_eval_baseline.md)）。

## 下一步

1. LLM `stream_chat` + SSE `llm.token`（按批发送），前端增量渲染；
2. Postgres Store + Redis Stream 队列/事件，worker 水平扩展；
3. 前端页面：会话列表、消息流、sources 面板、取消按钮、断线重连；
4. 多轮会话与 Agent 多步工作流；复杂后再考虑 Temporal。
