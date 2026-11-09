# 架构与处理链路

## 目标

把 PDF 变成可检索、可引用的正文片段：

```text
PDF → paper.md（带页码标记）→ chunk.json（按章节切块）→ 向量库/检索
```

当前项目负责入库链路；embedding、向量库、检索接口尚未实现。

## 目录

```text
utils/read_utils/
├── pdf_parsers.py        PDF → 逐页文字（Docling / pypdf / auto 回退）
├── read_fulltext.py      逐页文字 → paper.md（<!-- page: N -->），读取缓存
├── metadata.py           标题/作者/年份/DOI、sidecar、metadata.json、front matter
├── chunkers.py           清洗 + 按标题层级切块 + chunk.json 缓存
├── process.py            单篇管线：解析 → 元数据 → 切块 → result.json
├── paths.py              缓存目录与文件名约定
├── runtime_env.py        把 HF/torch/临时缓存固定在项目目录内
├── cli.py / __main__.py  `python -m utils.read_utils` 入口
├── models.py             PaperDocument / LLMResponse / TextChunk
├── extraction.py         结构化抽取（需要 LLM，尚未接入 CLI）
├── verify_extraction.py  事实核查（需要 LLM，尚未接入 CLI）
└── Prompts.py            核查提示词

eval/                     批量评测（eval/work、eval/results）
deploy/                   安装/运行脚本与部署说明
data/                     PDF、sidecar、正式缓存
doc/                      项目文档
```

## 两个入口

| 入口 | 产物位置 | 是否复用缓存 | 用途 |
|---|---|---|---|
| `python -m utils.read_utils` | `data/paper_cache/<paperId>/` | 是 | **正式数据集** |
| `eval/run_eval.py` | `eval/work/<slug>/` + `eval/results/*.json` | 否（每次重新解析） | 质量评测/对比 |

后续 RAG 只读 `data/paper_cache/*/chunk.json`；`eval/work` 只用于人工检查评测结果。

## 单篇管线（process.py）

```text
process_pdf(pdf)
  1. 复制原文到 <cache>/<paperId>/original.pdf
  2. build_metadata：sidecar / CLI > paper.md 首页规则 > PDF 内嵌元数据 > 文件名
     写 metadata.json（基础版）
  3. 第 1 步 parse：
     - 若 paper.md 存在且非空 → 直接复用
     - 否则 Docling 优先，pypdf 兜底
     - 写入 paper.md（YAML 头 + <!-- page: N --> + 每页正文）
  4. 再次 build_metadata（从 paper.md 首页补全）
     重写 paper.md 的 YAML 头；更新 metadata.json
  5. 第 2 步 chunk：
     - 清洗页眉页脚/摘要/参考文献/文末声明/版权段落
     - 按页码 + Markdown 标题层级切块
     - 合并小块，按句子边界断开超长块
     - 写 chunk.json（含 paper 书目块、chunker_version、markdown_sha256）
  6. 写 result.json（parse/chunk 统计与告警）
```

## 解析器回退（pdf_parsers.py）

`parse_pdf(prefer=...)`：

- `auto`（默认）：`docling_available()` 为真 → Docling；否则 pypdf，并在 `notes` 记录“未检测到 docling”。
- `docling`：强制 Docling；导入失败、解析异常、抽不到正文 → pypdf，`notes` 记录原因。
- `pypdf`：强制 pypdf。

Docling 的价值：双栏阅读顺序、标题层级、表格转 Markdown、扫描件 OCR；pypdf 保证任何环境都有一条可跑通的路径。

## 缓存与版本

- `paper.md`：存在且非空即复用。**已知限制：没有按源 PDF 内容 hash 失效**，同一 `paperId` 换了 PDF 仍会复用旧 `paper.md`。未来应加 `source_sha256`。
- `chunk.json`：只有 `chunker_version` 和 `markdown_sha256` 都匹配、且块长合法时才复用；清洗/切块规则变化时递增 `CHUNKER_VERSION`。
- `metadata.json`：每次运行都会从 sidecar/paper.md 重新生成；`paper.md` 头部同步重写。
- `result.json`：本次处理的统计；缓存命中时 `parse.seconds` 接近 0。

## 运行时目录

`runtime_env.py` 在包导入时把以下变量指向项目目录（默认强制，`RAG_KEEP_EXTERNAL_CACHES=1` 可放开）：

```text
TMPDIR=.tmp
HF_HOME=.hf
HF_HUB_CACHE=.hf/hub
HF_DATASETS_CACHE=.hf/datasets
TORCH_HOME=.cache/torch
XDG_CACHE_HOME=.cache
CUDA_CACHE_PATH=.cache/cuda
PIP_CACHE_DIR=.pipcache
UV_CACHE_DIR=.uvcache
```

`deploy/setup.sh`、`deploy/setup_user.sh`、`deploy/run.sh` 也设置了同样的路径。

## 当前设计限制

- `paper.md` 缓存不按源文件 hash 失效（见上）。
- `eval/run_eval.py` 每次都重新解析，且会 `rmtree` 对应 `eval/work/<slug>`；不适合大规模重复评测。
- Docling 转换器在每个文档解析时重新构造，模型会重复加载；千级数据需要按 worker 复用。
- 抽取/核查模块（`extraction.py`、`verify_extraction.py`）需要 LLM provider，目前没有接入 CLI。
- 尚无 embedding、向量库、检索接口。
