# 上传与入库

## 流程

```text
POST /api/v1/uploads (multipart)
  → staging + PDF 基础校验
  → sha256 / 同用户查重
  → uploads 表
  → 自动创建 ingest run
  → worker: validate → parse → index → activate
  → data/index 原子切换
  → 下一次 chat 自动加载新快照
```

## 目录

```text
data/
  uploads/<safe_user>/<upload_id>/original.pdf   # staging
  paper_cache/<paper_id>/                        # 正式论文产物
  index_versions/<snapshot_id>/                  # 不可变索引快照
  index -> index_versions/<snapshot_id>          # 当前激活快照
  quarantine/<upload_id>/                        # 失败文件
  tmp/upload-<upload_id>.part                    # 流式上传临时文件
```

原始文件名只进 `uploads.original_name`，不作为路径。上传成功后
`process_pdf` 会把文件复制到 `paper_cache`，staging 可以在后续清理。

## uploads 表

```text
upload_id, user_id, session_id, original_name,
bytes, sha256, status, paper_id, run_id,
error_code, error_message, created_at, updated_at
```

状态：

```text
stored → queued → indexed
                 ↘ failed
duplicate
```

## API

```http
POST /api/v1/uploads
  file=<PDF>
  session_id=<sid>
  title=<optional>
```

返回：

```json
{
  "upload_id": "...",
  "run_id": "...",
  "status": "queued",
  "sha256": "...",
  "bytes": 12345
}
```

```http
GET /api/v1/uploads/{upload_id}
```

返回 upload 状态、paper_id、run_id、error。

## 索引快照

- 新索引先构建到 `index_versions/<snapshot_id>.tmp`
- 校验 manifest / chunks / embeddings / dim
- 通过后 `os.replace` 原子切换 `data/index` 符号链接
- 旧 snapshot 保留，失败的构建不会影响当前索引

## 热加载

`RagAnswerUnit` 每次执行前读取 `data/index` 当前 snapshot id。
如果 snapshot 变化，会重建 `Retriever`；旧 run 已加载的索引仍在内存中，
新 run 使用新索引。因此上传后不需要重启 worker。

## 当前边界

- 全局论文库，所有 session 共享。
- 上传必须是当前 session 的请求，便于 SSE 进度和任务归属。
- 全量重建索引，但复用旧索引中未变化 chunk 的 embeddings。
- 暂不支持删除、OCR、断点续传、多用户论文权限。
