# 项目文档

本目录记录 PDF 入库链路的结构、数据约定、元数据、切块质量、运行手册和后续扩展计划。

## 当前状态（2026-11-09）

- 正式数据集：`data/paper_cache/`，10 篇论文，178 页，547 个 chunk。
- 10/10 解析器为 Docling；3 篇扫描件 OCR 成功。
- `chunker_version=6`，chunkId 全部唯一，每篇都有 `paper` 书目块和 `section_path`。
- 7 篇的元数据通过 sidecar 修正：
  PentestGPT、基于AI、多智能体系统、大语言模型驱动、王闪闪、自动化综述、人工智能大模型。
- RAG 索引/查询/答案生成代码已实现：`rag/`；Qwen3-Embedding-0.6B 已接入，
  生成模型通过 `echo` / `openai` / `local` provider 配置（生成模型待填写）。
- 后端 API 已实现：`server/`，POST 命令 + SSE 事件 + 快照 + SQLite/内存队列；
  分层为 domain/adapters/services/api，测试用 FakeAnswerUnit。
- 结论：**可以开始 RAG 索引**；剩余少量非阻塞噪声见 [chunking_and_quality.md](chunking_and_quality.md)。

## 文档索引

| 文档 | 内容 |
|---|---|
| [项目状态.md](项目状态.md) | **活文档**：已完成/未完成、当前数据、下一步、更新记录 |
| [项目产物清单.md](项目产物清单.md) | 产物清单与位置（原始手写版） |
| [architecture.md](architecture.md) | 模块划分、两步管线、解析回退、缓存策略 |
| [data_and_metadata.md](data_and_metadata.md) | 目录约定、产物字段、metadata 优先级、sidecar |
| [chunking_and_quality.md](chunking_and_quality.md) | chunker v6、chunk.json 结构、质量审计、已知噪声 |
| [scalability.md](scalability.md) | 数据量增长后的自动化/吞吐/质量方案 |
| [rag.md](rag.md) | RAG 索引/检索/答案生成：模型占位、建索引、查询、LLM provider |
| [backend.md](backend.md) | 前后端分离后端：API、SSE、快照、分层与测试 |
| [项目优化清单.md](项目优化清单.md) | 检索质量噪声、分块优化与后续 backlog（当前暂不实施） |
| [runbook.md](runbook.md) | 环境、全量重建、sidecar 更新、验证、RAG 准备、git |

## 一句话流程

```text
data/*.pdf
  → python -m utils.read_utils --dir data --cache data/paper_cache --prefer auto
  → data/paper_cache/<paperId>/{original.pdf, paper.md, chunk.json, metadata.json, result.json}
  → RAG 索引只读 chunk.json
```

`eval/run_eval.py` 是评测工具，产物在 `eval/work/`；不要和正式数据集混用。
