# rag_pdf_cloud

面向论文知识库的 PDF 入库链路：**PDF → paper.md → chunk.json**，为后续 RAG 索引提供统一、可引用的正文片段。

- 解析：**Docling 优先，pypdf 自动兜底**（导入失败、解析异常、抽不到正文时回退）。
- 清洗：页眉页脚、摘要、参考文献、文末声明、版权/伦理段落。
- 切块：按 PDF 页码 + Markdown 标题层级，小块合并，句子边界断开。
- 元数据：标题、作者、年份、期刊/会议、DOI；支持手工 sidecar 覆盖。
- 运行时缓存/模型下载固定在项目目录内，不写 `~/.cache` 或共享 `/tmp`。

## 当前状态（2026-11-09）

| 项 | 值 |
|---|---|
| 正式数据集 | `data/paper_cache/` |
| 论文数 | 10 |
| 总页数 | 178 |
| 总 chunk 数 | 547 |
| 解析器 | 10/10 Docling |
| chunker 版本 | 6 |
| 扫描件 OCR | 3 篇成功 |

详细审计见 [`doc/chunking_and_quality.md`](doc/chunking_and_quality.md)。

## 快速开始

```bash
source .venv/bin/activate

# 单篇：解析 + 切块 + 元数据
python -m utils.read_utils "data/某论文.pdf" --cache data/paper_cache --prefer auto

# 批量：data/ 下所有 PDF
python -m utils.read_utils --dir data --cache data/paper_cache --prefer auto
```

每篇产物固定在 `data/paper_cache/<paperId>/`：

```text
original.pdf  paper.md  chunk.json  metadata.json  result.json
```

## 目录

```text
data/                 PDF、sidecar、正式缓存
  paper_cache/        正式数据集（每篇一个目录）
doc/                  项目文档
deploy/               安装/运行脚本与部署说明
eval/                 批量评测脚本（产物在 eval/work，不是正式数据）
utils/read_utils/     解析、元数据、切块核心代码
```

## 文档

- [`doc/README.md`](doc/README.md)：文档索引与当前状态
- [`doc/architecture.md`](doc/architecture.md)：模块、两步管线、回退与缓存
- [`doc/data_and_metadata.md`](doc/data_and_metadata.md)：目录约定、metadata、sidecar
- [`doc/chunking_and_quality.md`](doc/chunking_and_quality.md)：切块规则、质量审计、已知噪声
- [`doc/scalability.md`](doc/scalability.md)：数据量增长后的自动化方案
- [`doc/runbook.md`](doc/runbook.md)：重建、验证、评测、RAG 准备、git

## 注意

- `eval/run_eval.py` 的产物在 `eval/work/` 和 `eval/results/`，用于质量评测；后续建索引只读 `data/paper_cache/*/chunk.json`。
- `data/*.pdf` 和 `data/paper_cache/*/original.pdf` 默认被 `.gitignore` 忽略（避免大二进制）；解析后的 `paper.md`/`chunk.json`/`metadata.json`/`result.json` 默认纳入版本控制。
- 手工元数据放在 `data/<文件名>.meta.json`；修改后重跑该篇 CLI 即可（会命中 `paper.md` 缓存，不重跑 Docling）。
