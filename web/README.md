# web

TypeScript / Next.js 前端。它调用根目录 `server/` 的 Python FastAPI RAG 服务，
不包含模型和检索逻辑。

## 启动后端

```bash
cd ..
python -m uvicorn server.main:app --host 127.0.0.1 --port 8000
```

默认 LLM provider 是 `echo`，不需要 GPU；也可以配置 `RAG_LLM_BACKEND=local`。

## 启动前端

```bash
./scripts/dev.sh
```

打开 `http://127.0.0.1:3000`。

首次安装依赖：

```bash
source scripts/env.sh
npm install
```

## 数据本地化

所有 Node/npm/Next 缓存都在 `web/` 内：

| 路径 | 用途 |
|---|---|
| `web/node_modules/` | 依赖 |
| `web/.next/` | Next 构建缓存 |
| `web/.npm-cache/` | npm cache |
| `web/.node-gyp/` | node-gyp |
| `web/.playwright/` | Playwright 浏览器 |
| `web/.cypress/` | Cypress cache |
| `web/.puppeteer/` | Puppeteer cache |
| `web/.turbo/` | Turborepo cache |

`scripts/env.sh` 还会把 `TMPDIR` 指向项目根目录的 `.tmp/`。

## 当前页面能力

- 自动创建/恢复会话；
- 会话列表切换（标题取首条用户消息）；
- 提交问题；
- snapshot 初始化；
- SSE 事件流（`run.queued` / `run.started` / `retrieval.completed` /
  `run.completed` / `answer.completed` 兼容别名 / `run.failed` / `run.cancelled`）；
- snapshot 在重连后重新同步，旧 snapshot 不会覆盖已推进的事件游标；
- sources 展示；
- Markdown 渲染，引用 `[chunkId]` 可点击定位到 source；
- step 时间线（`retrieve` / `generate` / `cite.validate`）；
- 后台任务提交、状态、追加要求/打断和取消；
- 诊断面板（`/health/ready` + `/diagnostics`）；
- PDF 上传进度和 ingest 任务状态；
- 取消前台运行；
- 断线重连状态提示。

## 约定

- REST 请求通过 `X-User-Id` 识别用户；
- SSE 通过 `?user_id=` 识别用户（EventSource 不能自定义 header）；
- `NEXT_PUBLIC_API_BASE_URL` 默认 `http://127.0.0.1:8000`。
