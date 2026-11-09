# 云端 GPU 节点运行说明

把 PDF 解析从本地搬到有 GPU 的节点上跑，跑完把结果打包传回本地分析。

## 0. 包里有什么

```
utils/                     文档处理链路本体（Docling 优先 + pypdf 回退）
  read_utils/
    pdf_parsers.py         第 1 步：PDF → 逐页文字（Docling / pypdf / 自动回退）
    read_fulltext.py       第 1 步：逐页文字 → paper.md（带 <!-- page: N --> 标记）
    metadata.py            书目信息提取（title/authors/year/doi）+ sidecar + metadata.json
    chunkers.py            第 2 步：清洗（页眉页脚/摘要/参考文献/文末声明）+ 按标题层级切块 → chunk.json
    runtime_env.py         把 HF/torch/临时缓存固定在项目目录内
    paths.py               每篇论文一个缓存目录的约定
    process.py             线性管线：解析 → 书目信息 → 切块，产出 result.json
    cli.py / __main__.py   `python -m utils.read_utils` 入口
    extraction.py          6 字段结构化抽取（需要 LLM，本次不用）
    verify_extraction.py   事实核查（需要 LLM，本次不用）
    models.py              PaperDocument / LLMResponse
    Prompts.py             核查提示词
eval/
  run_eval.py              批量解析并记录指标（出对比表用）
  smoke_test.py            单篇冒烟测试
  collect_results.py       结果打包回传
deploy/
  setup.sh                 环境安装
  run.sh                   批量运行
  requirements-lock.txt    105 个包的精确版本
```

PDF 不在包里，自己放进 `data/` 即可（脚本自动扫描 `data/*.pdf`）。

每篇论文的产物固定落在 `data/paper_cache/<paperId>/`：

```
original.pdf    paper.md    chunk.json    metadata.json    result.json
```

- `metadata.json` 只记录书目信息（title/authors/year/doi）、来源文件名和 sha256；
  本地文档不再写 url / source_url / content_type，缺失字段直接省略而不是写 null。
- `chunk.json` 顶层带 `paper` 书目块、`chunker_version` 和 `markdown_sha256`；
  每个 chunk 的 `metadata.section_path` 是 Docling 标题层级路径，`section` 是最近的标题。
  切分规则或清洗规则变化时 `chunker_version` 会递增，旧缓存自动重建。

## 1. 上传

```bash
# 本地（Windows PowerShell）
scp -r deploy user@节点:/data/work/rag_pdf_cloud
scp -r utils  user@节点:/data/work/rag_pdf_cloud/
scp -r eval   user@节点:/data/work/rag_pdf_cloud/   # 只留 .py，可有可无
scp data/*.pdf user@节点:/data/work/rag_pdf_cloud/data/
```

## 2. 安装（约 5–10 分钟）

```bash
cd /data/work/rag_pdf_cloud
# 先确认节点 CUDA 版本，选对应索引：cu126 / cu124 / cu121
TORCH_INDEX=https://download.pytorch.org/whl/cu126 bash deploy/setup.sh
```

脚本会：建 venv → 装 uv → 装 105 个锁定包 → **替换成 CUDA 版 torch** → 打印
`CUDA 可用 True` 和 GPU 型号。

> 为什么用 uv 而不是 pip：pip 在 docling 的依赖树上会长时间回溯（本地实测 15 分钟
> 零网络活动、纯 CPU 空转）。uv 约 3 分钟装完。

## 3. 冒烟测试（1 分钟）

```bash
source .venv/bin/activate
export HF_HOME=$PWD/.hf HF_HUB_CACHE=$PWD/.hf/hub
export DOCLING_DEVICE=auto   # 也可设 cpu 做速度对比
python eval/smoke_test.py
```

预期看到：`docling 可用 = True`、`torch ... CUDA True`、`解析器：docling`、
`第 1 页标题行数` 大于 0。

**第一次运行会下载版面模型（164 MB）和表格模型（342 MB）**，国内网络慢就加：

```bash
export HF_ENDPOINT=https://hf-mirror.com
```

## 4. 跑全部

```bash
bash deploy/run.sh                 # data/ 下所有 PDF
bash deploy/run.sh --limit 3       # 只跑前 3 篇
bash deploy/run.sh --prefer pypdf  # 强制 pypdf，做对照（很快，但没结构）
```

> 直接执行 `python eval/run_eval.py` 前请确认已经 `source .venv/bin/activate`
> （或使用 `.venv/bin/python`）。系统 Python 通常没有 docling，`--prefer auto`
> 会回退 pypdf。脚本现在会在开头打印 `python=... venv=... docling=...`，
> 并把回退原因写进每篇的 `notes`。

### 只想看「每一步做了什么、结果是什么」

用两步管线的命令行入口，每篇会打印解析与切块两步的结果：

```bash
source .venv/bin/activate
export HF_HOME=$PWD/.hf DOCLING_DEVICE=auto

python -m utils.read_utils --dir data --limit 3
python -m utils.read_utils data/xxx.pdf --paper-id usenix2024
```

输出形如：

```
✓ usenixsecurity24-deng
  第1步 解析  paper.md   页=19  解析器=docling  用时=52.3s
  第2步 切块  chunk.json 块=66  平均=1080字  最大=1200字  标题行=26  用时=0.1s
  产物目录：data/paper_cache/usenixsecurity24-deng
```

环境开关（`deploy/run.sh` 里已有默认值）：

| 变量 | 默认 | 说明 |
|---|---|---|
| `DOCLING_DEVICE` | `auto` | 有 GPU 自动选；共用机器用 `CUDA_VISIBLE_DEVICES` 指定卡，或设 `cpu` |
| `DOCLING_OCR` | `1` | 扫描件必须开；纯文本 PDF 设 `0` 省显存 |
| `DOCLING_TABLE` | `1` | 不要表格时设 `0`，少加载一个模型 |
| `HF_ENDPOINT` | 空 | 国内镜像 `https://hf-mirror.com` |

CPU 上约 8 秒/页；GPU（T4/A10 级别）预计 0.3–1 秒/页，50 页的论文约 30 秒。

## 5. 打包回传

```bash
python eval/collect_results.py
# 产物：eval/results/results_bundle.zip（通常几百 KB）
```

回传这个 zip 即可，里面是：

| 文件 | 用途 |
|---|---|
| `results.json` | 逐篇指标：解析器、页数、字符、标题行、分块、噪声、耗时 |
| `summary.md` | 人看的汇总表 |
| `run.log` | 控制台输出 |
| `docs/<文档>/paper.md` | **解析出的 Markdown，判断质量的关键证据** |
| `docs/<文档>/chunk.json` | 分块结果，看切块是否合理 |

## 6. 我要看什么

拿到回传包后我会重点核对：

1. **4 篇扫描件**（`#2/#3/#4/#5`）是否从「0 字」变成有正文（OCR 是否生效）；
2. **标题行数**：Docling 应该每篇几十行，pypdf 是 0；
3. **双栏论文**（`usenixsecurity24-deng`）的图表标签是否不再混进正文；
4. **CNKI 版式那篇**（`_王闪闪`）的逐字换行是否消失；
5. **页数是否与 PDF 真实页数一致**（Docling 走 `page_break_placeholder`，不应再出现页码错位）；
6. 速度对比，评估批量处理 1000 篇需要多久。

## 7. 已知限制

- `extraction.py` / `verify_extraction.py` 需要 LLM 端点，本次不跑；
- 表格默认档位（`TableFormerMode` 未显式设 ACCURATE），如果表格质量不理想，下一步再调；
- 分块仍按 `<!-- page: N -->` 切页，Docling 的标题层级还没被分块器利用——这是下一步改造点；
- 云端没有 `data/docs.txt` 时，脚本自动按 `data/*.pdf` 文件名排序处理。
