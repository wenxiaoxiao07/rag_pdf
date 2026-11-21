# eval

这里有两代评测脚本。产物都在 `eval/` 下且已 gitignore，**都不是正式数据集**；
正式入库请用 `python -m utils.read_utils`。

## RAG 评测（当前主用）

| 文件 | 用途 |
|---|---|
| `run_rag_eval.py` | 校验评测集、跑检索指标、跑生成 baseline |
| `test_rag_eval.py` | 评测核心单测（18 项，不加载 embedding/LLM） |
| `test_chunk_types.py` | chunk 类型/清理/表格分组/token 切分/碎块合并单测（20 项，不加载 PDF/模型） |
| `test_parent_child.py` | 父子块、关键词、父块引用/上下文格式单测（11 项，不加载 PDF/模型） |
| `test_retrieval.py` | BM25 tokenizer/排序、RRF、rerank 重排单测（9 项） |
| `analyze_bad_cases.py` | 读取一次 run，生成 bad-case Markdown 报告 |
| `rag_results/` | 生成物：`<run>/{queries,retrieval,answers,summary}` |

评测集：`rag/eval_queries.jsonl`；别名：`rag/eval_aliases.json`。
方法见 [../doc/rag_eval.md](../doc/rag_eval.md)，当前指标见
[../doc/rag_eval_baseline.md](../doc/rag_eval_baseline.md)。

## 解析质量评测（历史流程，仍可用）

| 文件 | 用途 |
|---|---|
| `run_eval.py` | 批量解析并记录页数/字符/分块/噪声/耗时 |
| `smoke_test.py` | 单篇解析冒烟 |
| `summarize.py` | 把 `results/results.json` 汇总成表 |
| `collect_results.py` | 打包 `eval/results/` + `eval/work/` 为回传 zip |
| `test_parser_fallback.py` | Docling/pypdf 回退链路测试（19 项） |
| `work/`、`results/` | 生成物 |

注意：`run_eval.py` 每次重新解析并 `rmtree` 对应 `eval/work/<slug>`，不适合大规模重复评测；
它的产物不要用于建 RAG 索引。
