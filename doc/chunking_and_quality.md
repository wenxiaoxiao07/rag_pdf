# 切块规则与质量审计

> 当前 chunker 为 **v8**：v7 增加 `chunk_type` / `is_front_matter` / `chunk_flags`
> 标注；v8 在同一批边界上清理图片占位、块首重复标题和混入的前置元数据行。
> 索引默认排除 `front_matter` / `back_matter` / `image`，源 547 chunks → 索引 538。
> 字段设计见 [项目优化清单.md](项目优化清单.md) 第 6 节。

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
- 表格（79 个）默认保留，不能一刀切当噪声；对比类问题经常需要表格证据。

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
  "chunker_version": 8,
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
      "metadata": {
        "chunker": "page",
        "chunker_version": 8,
        "section_path": "2 背景 > 2.2 … > 2.2.1 …",
        "section_level": 3,
        "chunk_type": "body",
        "is_front_matter": false,
        "chunk_flags": []
      }
    }
  ]
}
```

缓存复用条件：`chunker_version` 一致、`markdown_sha256` 一致、所有块长度合法。

## 当前数据集审计

| paperId | 页 | 块 | 章节 | 最短/最长块 |
|---|---:|---:|---:|---|
| LLMs作黑客_自主Linux特权升级攻击 | 50 | 178 | 57 | 101/1199 |
| PentestGPT_评估和利用自动化渗透测试的大型语言模型 | 19 | 81 | 30 | 53/1198 |
| 一种基于多智能体架构的自动化渗透测试系统 | 11 | 38 | 28 | 56/1200 |
| 人工智能大模型安全机理研究 | 7 | 26 | 24 | 63/1183 |
| 基于AI的智能化渗透测试技术研究 | 7 | 18 | 15 | 126/892 |
| 基于本体的网络安全知识图谱构建方法 | 16 | 43 | 31 | 52/1200 |
| 多智能体系统安全防护技术研究综述 | 15 | 33 | 20 | 118/1200 |
| 大语言模型驱动的网络渗透测试智能体综述 | 21 | 70 | 58 | 14/1200 |
| 自动化渗透测试技术研究综述 | 21 | 33 | 19 | 232/1195 |
| 融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪 | 11 | 27 | 17 | 122/1198 |

合计：178 页，547 个 chunk。

v8 类型分布：

源 `chunk.json`（547 chunks）：

| 类型 | 数量 |
|---|---:|
| body | 432 |
| table | 79 |
| title | 18 |
| front_matter | 7 |
| abstract | 3 |
| figure_caption | 6 |
| image | 1 |
| back_matter | 1 |

索引 `data/index`（538 chunks，排除 9）：

| 类型 | 数量 |
|---|---:|
| body | 432 |
| table | 79 |
| title | 18 |
| abstract | 3 |
| figure_caption | 6 |

说明：

- 17 个块带 `front_matter` 信号但主类型是 `title`/`body`；v8 会删除这些块里的前置元数据行，
  纯 `front_matter` 块则整块不进入索引；
- `<!-- image -->` 出现在 75 个块中；v8 删除非图片块里的 token，纯图片块内容清空并排除；
- 表格 79 个保留在索引里；对比类问题需要表格证据，不能默认当噪声；
- v8 诊断（538 索引 chunks）：`multiple heading lines=2`（v7 是 18）、
  `front-matter-like=0`（v7 是 15）、`no-text=0`、`tiny <200 chars=53`。

- 10/10 使用 Docling；3 篇扫描件 OCR 成功。
- 参考文献标题在 10 篇里均已清除。
- chunkId 全部唯一；每篇都有 `paper` 书目块。
- 未发现明显乱码（仅“大语言模型驱动”有 1 个替换字符）。

## 已知非阻塞噪声（v8 后）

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

后续仍可继续优化：

- 全角字符/OCR 错位的正文级 NFKC 归一化（当前只用于匹配，不改写正文）；
- `<200` 字的章节导语并入第一个子小节；
- 表格摘要/分组（P1）；
- 语义边界切分与 overlap（P1）。

修改清洗/切块规则时记得递增 `CHUNKER_VERSION`，旧缓存会自动重建。
