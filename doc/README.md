# 项目文档

本目录记录 PDF 入库、RAG 索引/检索/答案、评测和后端服务的设计与运行方式。

**当前进度、未完成项和下一步只看 [`项目状态.md`](项目状态.md)**；其它文档只负责设计细节，
不再重复状态表和 baseline 数字。

## 文档索引

| 文档 | 内容 |
|---|---|
| [项目状态.md](项目状态.md) | **活文档**：当前数据、已完成/未完成、下一步、更新记录 |
| [项目收尾.md](项目收尾.md) | 最终交付物、指标、启动演示、已知限制、后续 backlog |
| [architecture.md](architecture.md) | 模块划分、数据流、解析回退、缓存策略 |
| [data_and_metadata.md](data_and_metadata.md) | 目录约定、产物清单、metadata 优先级、sidecar |
| [chunking_and_quality.md](chunking_and_quality.md) | chunker v10、token 切分、表格分组、父子块、关键词、质量审计 |
| [scalability.md](scalability.md) | 数据量增长后的自动化/吞吐/质量方案 |
| [rag.md](rag.md) | RAG 索引/检索/答案生成：模型配置、建索引、查询、LLM provider |
| [rag_eval.md](rag_eval.md) | RAG 评测集、别名映射、指标定义与运行方式 |
| [rag_eval_baseline.md](rag_eval_baseline.md) | 当前检索/生成 baseline 报告（由评测脚本生成） |
| [bad_cases_analysis_v10_8b_4bit.md](bad_cases_analysis_v10_8b_4bit.md) | 8B 4-bit baseline 的人工 bad-case 根因分析 |
| [backend.md](backend.md) | 前后端分离后端：API、SSE、快照、分层与测试 |
| [contracts.md](contracts.md) | Phase 0 契约：run 状态机、事件/seq、命令幂等、snapshot、双车道 |
| [configuration.md](configuration.md) | Phase 1A：YAML 配置、profiles、模型 registry、提示词 registry |
| [upload.md](upload.md) | 上传 staging、ingest 任务、索引快照与热加载 |
| [../web/README.md](../web/README.md) | TypeScript / Next.js 前端：启动、SSE、sources、数据本地化 |
| [项目优化清单.md](项目优化清单.md) | 检索质量、分块、答案质量 backlog（P0–P5） |
| [runbook.md](runbook.md) | 环境、全量重建、sidecar 更新、验证、评测、git |

## 一句话流程

```text
data/*.pdf
  → python -m utils.read_utils --dir data --cache data/paper_cache --prefer auto
  → data/paper_cache/<paperId>/{original.pdf, paper.md, chunk.json, metadata.json, result.json}
  → python -m rag.build_index
  → data/index/{embeddings.npy, chunks.jsonl, manifest.json}
  → python -m rag.query / rag.answer / uvicorn server.main:app
```

评测工具与正式数据分开：`eval/run_eval.py`（解析质量）和 `eval/run_rag_eval.py`（RAG）
的产物都在 `eval/` 下，不要和 `data/paper_cache` 混用。
