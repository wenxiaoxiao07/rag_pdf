# 切块规则与质量审计

> 当前 chunker 为 **v7**：在 v6 的清洗/切块规则上增加了 `chunk_type` /
> `is_front_matter` / `chunk_flags` 标注，切块边界和 chunk 数保持不变。
> **第一步只做标注**，索引仍包含所有块；下一步才会在索引/检索层过滤
> `front_matter` / `back_matter` / `image`。字段设计见
> [项目优化清单.md](项目优化清单.md) 第 6 节。

## chunker v7 规则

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
- `chunk_type` 目前**不影响检索**，所有块仍然进入索引；过滤策略在 P0 第二步实施；
- 表格（79 个）默认保留，不能一刀切当噪声；对比类问题经常需要表格证据。

## chunk.json 结构

```json
{
  "paperId": "…",
  "paper": {"title": "…", "authors": ["…"], "year": 2026, "venue": "…", "doi": "…"},
  "chunker": "page",
  "chunker_version": 7,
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
        "chunker_version": 7,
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

v7 类型分布（547 chunks）：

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

另有 17 个块带 `front_matter` 信号，但主类型是 `title` 或 `body`（例如“标题+作者+摘要”、
“正文+收稿日期”），需要看 `chunk_flags`；这类混合块不能在索引层整块丢弃，后续应按行清理。
`<!-- image -->` 出现在 75 个块中，其中只有 1 个是纯图片块，其余是“正文/图注 + 图片占位”。

- 10/10 使用 Docling；3 篇扫描件 OCR 成功。
- 参考文献标题在 10 篇里均已清除。
- chunkId 全部唯一；每篇都有 `paper` 书目块。
- 未发现明显乱码（仅“大语言模型驱动”有 1 个替换字符）。

## 已知非阻塞噪声

1. **大语言模型驱动的网络渗透测试智能体综述**
   - 有 1 个 14 字的纯图片块 `<!-- image -->`；
   - 21 个 <200 字的块，多数是章节导语/表格标题，内容有效但偏短。
2. **中文论文第一页脚注**
   - `一种基于多智能体…`、`基于本体…`、`多智能体系统…` 的 `作者简介`、`基金项目`、`收稿日期`
     段落仍在正文块里（这些在首页，不在后半篇，所以文末声明截断不会处理）。
3. **LLMs 作黑客**
   - `Author Contributions`、`Funding` 段落仍在（Declarations 标题前后顺序导致截断点在其后）。
4. **融合异构图…_王闪闪**
   - 第一个块包含期刊页眉（`西安邮电大学学报`），约 122 字。
5. **PyMuPDF 未安装**
   - `eval/run_eval.py` 的 `raw_pymupdf` 对照列为空；不影响正式数据集。

这些噪声不影响文本检索的可用性；可以在检索层按 `section_path`/内容过滤，或在后续 chunker 版本中增加：
- 纯图片/纯 HTML 注释块过滤；
- `作者简介`、`基金项目`、`Author Contributions`、`Funding` 等段落前缀过滤；
- 首页期刊页眉过滤。

修改清洗/切块规则时记得递增 `CHUNKER_VERSION`，旧缓存会自动重建。
