# 切块规则与质量审计

> 当前 chunker 为 **v11**：v7 增加 `chunk_type` / `is_front_matter` / `chunk_flags`
> 标注；v8 清理图片占位、块首重复标题和混入的前置元数据行；v9 增加同章节
> **parent 父块**、`parent_chunk_id` 和论文 `keywords`；v10 把子块改为 token 感知切分
> （300–600 token，硬上限 800），表格按行分组；v11 保守合并“短碎块 + 被误判成标题的
> 句子续行”。
> 索引默认排除 `front_matter` / `back_matter` / `image`，源 427 chunks → 索引 418，
> 父块 84 个。字段设计见 [项目优化清单.md](项目优化清单.md) 第 6 节。

## chunker v11：碎块合并

- 只处理“短块 + 句尾未结束 + 下一页标题像句子 + 同页 + 非表格”的相邻块；
- 合并时保留前一块的 `section` / `section_path`，去掉被误判的标题行；
- 不丢弃任何碎块；
- 当前只触发 1 处：`大语言模型驱动的网络渗透测试智能体综述:p0004:s0002`
  从 53 字合并为 421 字；
- 源 428→427，索引 419→418，父块 84 不变。

## chunker v10：token 感知 + 表格分组

- 子块目标 300–600 token，硬上限 800；合并上限 600，避免小块并成超长块；
- 优先用 Qwen tokenizer 计数；tokenizer 不可用时退回字符近似；
- 普通文本用 `semchunk`，在段落/句子边界切分；
- 含 Markdown 表格的块：
  - 表格前的说明文字、表格、表格后的文字分别切分；
  - 表格按行分组，每组重复表头；
  - 避免 semchunk 对表格产生累积/重叠块；
- `overlap_tokens` 默认 0；父块回填已经覆盖大部分边界场景，需要时用
  `RAG_CHUNK_OVERLAP_TOKENS` 开启；
- 当前诊断：token p50=321、p90=554、max=600；无重复块。

## chunker v9：父子块与关键词

v9 的核心是“子块检索、父块回填”：

- 子块：沿用 v8 的 1200 字符上限和原有 chunkId，继续参与 embedding；
- 父块：同一 `section_path` 内相邻子块合并，上限 3200 字符，不参与 embedding；
- 单子块章节不生成父块，避免无意义的包装；
- 父块写入 `chunk.json.parents`，每个子块增加 `parent_chunk_id`；
- 索引额外生成 `parents.jsonl`，检索命中子块后由 `Retriever.parent()` 回填。

关键词：

- 从 `paper.md` 前两页的 `关键词` / `Keywords` / `Key words` 行提取；
- 中英文两行会合并去重，写入 `metadata.json.keywords` 和 `chunk.json.paper.keywords`；
- 索引把 `keywords` 提升到每个 chunk 记录顶层，支持 `rag.query --keyword` 过滤；
- 关键词目前只做元数据/过滤，尚未进入向量或 BM25 打分。

## chunker v8 规则

清洗阶段（`preprocess_markdown_body`）：

- 去掉多页重复的页眉页脚；纯数字/罗马数字页码也识别。
- 摘要：只有出现 `Introduction`/`引言` 时才删除摘要（保持原有策略，不把“概述/前言”算进来）。
- 参考文献：归一化标题后匹配 `References`、`参考文献`、`参 考 文 献`、`参考文献：` 等写法。
- 文末声明：从 `Declarations`、`Acknowledgements`、`Author Contributions`、`Funding`、
  `Data Availability`、`Conflict of Interest`、`Ethical Approval`、`Open Access`、`致谢`、
  `作者贡献`、`基金项目`、`利益冲突`、`数据可用性`、`伦理声明` 等标题处截断（只从后半篇开始找）。
- 去掉版权、许可证、会议说明、`Posted online` 等噪声段落。

切块阶段（`PageChunker`）：

- 按 `<!-- page: N -->` 保留页码；
- 按 Markdown 标题层级切块，跨页维护标题栈；
- `section` = 最近的标题，`metadata.section_path` = 完整路径，`metadata.section_level` = 逻辑层级；
- 章节层级优先用编号推断（`3.1.1` → 3），兼容 Docling 把所有标题都输出成 `##` 的情况；
- 标题后直接跟子标题、页尾只有标题时，会并入下一块，避免产生“只有一行标题”的碎片；
- 同章节内小于 200 字的块会合并；
- 超长块优先在空行断开，没有空行时按 `。！？. ；` 断句；
- 代码围栏里的 `# 注释` 不会被当成标题。

## chunk_type 标注（v7 新增）

每个 chunk 的 `metadata` 增加三个字段：

| 字段 | 含义 |
|---|---|
| `chunk_type` | 主类型：`front_matter / title / abstract / body / table / figure_caption / image / back_matter` |
| `is_front_matter` | 主类型为 `front_matter` 时为 `true`；混合块不会被整块误判 |
| `chunk_flags` | 检测到的全部信号，例如 `["title","abstract","front_matter"]` |

分类规则（保守启发式，首页为主）：

- `image`：去掉 `<!-- image -->` 后没有正文；
- `front_matter`：首页的期刊页眉、中图分类号、文献标志码、文章编号、中英文引用格式、
  收稿日期、基金项目、作者简介、通信作者、DOI 行；
- `title`：与 `metadata.title` 匹配，或“未编号标题行 + 作者/单位”的首页块；
- `abstract`：`摘要` / `Abstract` / `Keywords` 块；
- `back_matter`：参考文献、致谢、`Author Contributions`、`Funding`、`Data Availability` 等；
- `table`：≥3 行 Markdown 管道；
- `figure_caption`：`Fig.` / `图 N` 开头的图注；
- `body`：其余正文。

注意：

- 同一块可能同时命中多个信号（例如“标题+作者+摘要”或“摘要+收稿日期”），
  `chunk_flags` 会全部记录，`chunk_type` 只取主类型；
- 表格（v10 源 57 个）默认保留，不能一刀切当噪声；对比类问题经常需要表格证据。

v8 内容清理（只对 `title/abstract/body/table/figure_caption` 生效）：

- 删除 `<!-- image -->` 占位 token；纯图片块清空内容、保留 `image` 类型用于审计；
- 块首连续多级标题只保留最近的叶子标题（完整层级仍在 `section_path`）；
- 删除混入正文/标题块的 `收稿日期`、`基金项目`、`作者简介`、`通信作者`、`中图分类号`、
  引用格式、DOI 等行。

索引过滤（`rag/build_index.py`）：

- 默认排除 `front_matter` / `back_matter` / `image`；
- 保留 `title` / `abstract` / `table` / `body` / `figure_caption`；
- 可以用 `--exclude-types ""` 临时索引全部非空块（纯图片块内容为空，仍不会进入索引）。

## chunk.json 结构

```json
{
  "paperId": "…",
  "paper": {"title": "…", "authors": ["…"], "year": 2026, "venue": "…", "doi": "…"},
  "chunker": "page",
  "chunker_version": 11,
  "markdown_sha256": "…",
  "chunks": [
    {
      "chunkId": "…:p0005:s0003",
      "paperId": "…",
      "chunk_index": 12,
      "content": "…",
      "page_start": 5,
      "page_end": 5,
      "section": "2.2.1 …",
      "previous_chunk_id": "…",
      "next_chunk_id": "…",
      "parent_chunk_id": "…:par:p0005:s0003",
      "metadata": {
        "chunker": "page",
        "chunker_version": 11,
        "section_path": "2 背景 > 2.2 … > 2.2.1 …",
        "section_level": 3,
        "chunk_type": "body",
        "is_front_matter": false,
        "chunk_flags": [],
        "parent_chunk_id": "…:par:p0005:s0003"
      }
    }
  ],
  "parents": [
    {
      "parentId": "…:par:p0005:s0003",
      "paperId": "…",
      "parent_index": 0,
      "child_ids": ["…:p0005:s0003", "…:p0005:s0004"],
      "page_start": 5,
      "page_end": 6,
      "section": "2.2.1 …",
      "content": "…完整父块上下文…",
      "metadata": {
        "section_path": "2 背景 > 2.2 … > 2.2.1 …",
        "section_level": 3,
        "child_count": 2
      }
    }
  ]
}
```

缓存复用条件：`chunker_version` 一致、`markdown_sha256` 一致、`chunks` 和 `parents`
都存在、所有块长度合法。

## 当前数据集审计（v10）

| paperId | 页 | 源块 | 索引块 | 父块 | token min/max |
|---|---:|---:|---:|---:|---:|
| LLMs作黑客_自主Linux特权升级攻击 | 50 | 94 | 94 | 23 | 20/600 |
| PentestGPT_评估和利用自动化渗透测试的大型语言模型 | 19 | 44 | 41 | 10 | 15/597 |
| 一种基于多智能体架构的自动化渗透测试系统 | 11 | 37 | 36 | 6 | 14/590 |
| 人工智能大模型安全机理研究 | 7 | 25 | 25 | 1 | 41/600 |
| 基于AI的智能化渗透测试技术研究 | 7 | 16 | 15 | 1 | 28/544 |
| 基于本体的网络安全知识图谱构建方法 | 16 | 42 | 41 | 5 | 33/578 |
| 多智能体系统安全防护技术研究综述 | 15 | 37 | 36 | 12 | 63/554 |
| 大语言模型驱动的网络渗透测试智能体综述 | 21 | 62 | 61 | 4 | 27/570 |
| 自动化渗透测试技术研究综述 | 21 | 36 | 36 | 11 | 44/600 |
| 融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪 | 11 | 34 | 33 | 11 | 70/594 |

合计：178 页，源 427 个 chunk，索引 418 个子块（排除 9），84 个父块。

v11 类型分布：

源 `chunk.json`（427 chunks）：

| 类型 | 数量 |
|---|---:|
| body | 335 |
| table | 57 |
| title | 18 |
| front_matter | 7 |
| figure_caption | 5 |
| abstract | 3 |
| image | 1 |
| back_matter | 1 |

索引 `data/index`（418 子块，排除 9）：

| 类型 | 数量 |
|---|---:|
| body | 335 |
| table | 57 |
| title | 18 |
| figure_caption | 5 |
| abstract | 3 |

v11 父块：84 个（平均 2.2 个子块，最大 3 个；平均 876 token，最大 1187）；
父块只影响答案上下文，不参与 embedding。
关键词：10 篇中 9 篇提取到 keywords（PentestGPT 原文没有关键词行），
写入 `metadata.json`、`chunk.json.paper.keywords` 和索引记录顶层。

说明：

- token 分布：p50=321、p90=554、p95=575、max=600；
- 表格 57 个保留在索引里；对比类问题需要表格证据，不能默认当噪声；
- v11 诊断（418 索引子块）：`multiple heading lines=3`、`front-matter-like=0`、
  `no-text=0`、`duplicate groups=0`、`tiny <200 chars=51`；
- 父块回填仍可能放大 OCR/页序噪声，见“已知非阻塞噪声”。

- 10/10 使用 Docling；3 篇扫描件 OCR 成功。
- 参考文献标题在 10 篇里均已清除。
- chunkId 全部唯一；每篇都有 `paper` 书目块。
- 未发现明显乱码（仅“大语言模型驱动”有 1 个替换字符）。

## 已知非阻塞噪声（v10 后）

1. **大语言模型驱动的网络渗透测试智能体综述**
   - 纯图片块内容已清空，`image` 类型不进入索引；
   - 21 个 <200 字的短块仍在，多数是章节导语/表格标题，内容有效但偏短。
2. **中文论文第一页脚注**
   - `作者简介`、`基金项目`、`收稿日期`、`通信作者` 行已从 title/body 块中删除；
     纯前置元数据块整体不进入索引；
   - 若某些期刊使用非常规写法，仍可能有少量行残留。
3. **LLMs 作黑客**
   - `Author Contributions`/`Funding` 这类段落标题格式不固定，可能仍有残留；
     目前按 `back_matter` 标注/排除，未做逐段语义判断。
4. **融合异构图…_王闪闪**
   - 期刊页眉块已标为 `front_matter` 并排除，不再进入检索。
5. **PyMuPDF 未安装**
   - `eval/run_eval.py` 的 `raw_pymupdf` 对照列为空；不影响正式数据集。
6. **父块回填会放大既有 OCR/页序噪声**
   - 例如中英文摘要顺序错位时，父块会把英文摘要残段一起送入上下文；
   - 这不是父子块引入的新噪声，但会影响答案可读性，后续可在解析/清洗层处理。

后续仍可继续优化：

- 全角字符/OCR 错位的正文级 NFKC 归一化（当前只用于匹配，不改写正文）；
- `<200` 字的章节导语并入第一个子小节；
- 表格摘要/分组（P1）；
- 语义边界切分与 overlap（P1）。

修改清洗/切块规则时记得递增 `CHUNKER_VERSION`，旧缓存会自动重建。
