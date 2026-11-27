# Phase 0 契约

本文固定会话、run、命令、事件和快照的边界。Phase 0 不实现模型配置、
提示词注册表、诊断、上下文或 Agent；这些能力必须建立在这些契约之上。

## 1. 不变量

1. 一个 run 只属于一个 session。
2. 一个 `(session_id, command_id)` 最多创建一个 run。
3. 一个 session 最多一个非终态 foreground run；background run 可以有多个。
4. 需要前端展示的状态变化必须写入 durable event。
5. 事件 `seq` 按 session 单调递增，不能有洞。
6. 终态写入幂等：assistant/task result 消息和终态事件各只能成功一次。
7. `run_id` 在重试中保持不变，重试只增加 `attempt`。
8. 后台任务就是 `kind=task, lane=background` 的 run，不使用 `thread_id`。

## 2. ID

```text
user_id       用户归属
session_id    会话容器
run_id        一次任务执行 ID（前后台统一）
command_id    客户端命令幂等 ID
message_id    消息 ID
event_id      事件 ID
seq           会话内事件序号
step_id       run 内部步骤
```

所有命令和查询都必须校验 `session.user_id == 当前 user_id`。`session_id`
不是权限凭证。

## 3. Run

```text
kind: chat | task
lane: foreground | background
type: answer | compare | summarize | ingest
status: queued | running | completed | failed | cancelled
```

状态机：

```text
queued  -> running -> completed
queued  -> cancelled
running -> completed
running -> failed
running -> cancelled
```

`cancelling` 不是数据库状态；使用 `cancel_requested=1` 和
`run.cancelling` 事件表示取消意图。

`active_run_id` 只表示 foreground run。background run 通过 snapshot 的
`active_background_runs` 查询。

## 4. 命令

命令 envelope 保持：

```json
{
  "command_id": "uuid",
  "type": "submit_query",
  "payload": {}
}
```

Phase 0 实现 `submit_query` 和 `cancel_run`；`submit_task`、`steer_run`、
`interrupt_run` 先保留类型，Phase 2 实现。

`payload_fingerprint` 是 `type + payload` 的规范化 JSON SHA-256。相同
`(session_id, command_id)`：

- 同 payload：返回原 run；
- 不同 payload：`409 command_id_conflict`。

命令、run、用户消息、`run.queued` 事件在同一个 SQLite 事务中写入；
`queue.put` 在事务提交之后。

## 5. 事件

事件 envelope：

```json
{
  "event_id": "uuid",
  "event_version": 1,
  "session_id": "...",
  "seq": 42,
  "run_id": "...",
  "type": "run.completed",
  "durable": true,
  "created_at": "...",
  "data": {}
}
```

Phase 0 durable 类型：

```text
run.queued
run.started
run.cancelling
run.completed
run.failed
run.cancelled
run.interrupting
message.injected
step.started
step.completed
step.failed
retrieval.completed
message.created
diagnostic.raised
diagnostic.cleared
```

兼容别名：chat run 目前额外发送一次 `answer.completed`，payload 与
`run.completed` 兼容；前端同时处理两者。后续可以移除别名。

`seq` 按 session 分配，所有状态变化和事件写入必须在同一个事务中。
ephemeral 事件（未来的 token delta、高频进度）不写 events 表，也不带
SSE `id:`，避免推进 `Last-Event-ID`。

## 6. 消息

```text
role: user | assistant | system
kind: chat | task_result
```

dedupe key：

```text
user:<command_id>
assistant:<run_id>
task_result:<run_id>
```

后台任务的最终结果写 `role=assistant, kind=task_result` 的消息；进度只写
event/run_progress，不写 messages。

## 7. Snapshot

```json
{
  "session": {},
  "messages": [],
  "runs": [],
  "active_run": null,
  "active_foreground_run": null,
  "active_background_runs": [],
  "last_seq": 0,
  "has_more_messages": false,
  "next_before": null
}
```

`active_run` 是兼容别名，等于 `active_foreground_run`。snapshot 必须在
一个只读事务中读取，保证 messages/runs/last_seq 属于同一时刻。前端从
`last_seq` 之后打开 SSE；只有 `snapshot.last_seq >= local_cursor` 时才应用
snapshot。

## 8. 双车道

```sql
CREATE UNIQUE INDEX ux_runs_one_foreground
ON runs(session_id)
WHERE lane = 'foreground'
  AND status IN ('queued', 'running');
```

background 数量由 `max_background_runs_per_session` 控制，Phase 2 实现。
foreground 终态清理 `sessions.active_run_id`；background 终态不能清理它。

## 9. 迁移

使用 `schema_migrations` 和 `PRAGMA user_version`。迁移只做 additive
`ALTER TABLE ADD COLUMN`，不重建表。迁移前备份 `server.sqlite3`；老
session/message/run/event 必须可读。部分唯一索引创建失败时，迁移报错，
不静默修复数据。

当前 schema 为 v7：

```text
tasks(run_id, session_id, type, input_json, state,
      attempts, available_at, lease_owner, lease_expires_at,
      last_error, created_at, updated_at)

run_inbox(id, run_id, session_id, mode, content, state,
          created_at, consumed_at)

uploads(upload_id, user_id, session_id, original_name, bytes, sha256,
        status, paper_id, run_id, error_code, error_message,
        created_at, updated_at)
```

`tasks.state = queued | leased | done | dead`；
`run_inbox.state = pending | consumed`。`steer_run` 写 inbox，agent 在安全点消费；
`interrupt_run` 写 cancel 意图，不直接杀进程。

上传文件先进入 `data/uploads` staging，解析产物进入 `paper_cache`，
索引写入 `index_versions`，通过原子符号链接切换。
