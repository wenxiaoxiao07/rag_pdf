# archive

这里保存**当前主链路未使用**、但以后可能恢复的代码。归档模块不参与
`utils.read_utils` 的 CLI、RAG 索引/检索或后端服务，也不在测试覆盖范围内。

## read_utils_extraction

原 `utils/read_utils/` 下的结构化抽取与事实核查模块：

- `extraction.py`：把 `chunk.json` 交给 LLM，产出六字段 `extraction.json`；
- `verify_extraction.py`：用 LLM 对照原文核查抽取结果；
- `prompts.py`：核查提示词（原 `Prompts.py`）。

归档原因：这三个模块依赖外部 LLM provider，从未接入 CLI/后端，属于上一版
“论文精读”链路的遗留代码。现在 PDF 入库只做到 `chunk.json`，RAG 直接消费
`chunk.json`。

如需恢复，请从项目根目录运行（依赖 `utils.read_utils` 的模型与分块代码）：

```bash
python -c "from archive.read_utils_extraction.extraction import async_extract_paper_from_chunks"
```

恢复时需要同步考虑：`utils.read_utils.models.LLMResponse` 仍保留给这些模块使用。
