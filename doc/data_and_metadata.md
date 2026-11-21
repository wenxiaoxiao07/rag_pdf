# 数据目录与元数据

本文件同时承担原《项目产物清单》的职责：正式数据集、产物位置、metadata 优先级和
sidecar 约定都以这里为准；评测产物见文末“eval 与正式数据的区别”。

## data/ 目录

```text
data/
├── *.pdf                    源 PDF（默认被 .gitignore 忽略，见 runbook.md）
├── *.meta.json              手工元数据 sidecar（纳版本控制）
├── README.txt               数据目录说明
└── paper_cache/             正式数据集
    └── <paperId>/
        ├── original.pdf     原始 PDF 副本（默认被 .gitignore 忽略）
        ├── paper.md         解析后的 Markdown（带 <!-- page: N -->）
        ├── chunk.json       切块结果（RAG 主输入）
        ├── metadata.json    书目信息 + sha256
        └── result.json      本次处理统计
```

`paperId` 由源文件名清理而来（保留中文/字母/数字/`-_.`，其余替换为 `_`），决定缓存目录和 chunkId 前缀。

## metadata.json 结构

本地自上传文档只写有意义的字段，空字段直接省略，不再出现 `url` / `pdf_url` / `source_url` / `content_type`：

```json
{
  "paperId": "LLMs作黑客：自主Linux特权升级攻击",
  "title": "LLMs as Hackers: Autonomous Linux Privilege Escalation Attacks",
  "authors": ["Andreas Happe", "Aaron Kaplan", "Jürgen Cito"],
  "keywords": ["LLM", "Autonomous security-testing", "Privilege-escalation"],
  "year": 2026,
  "venue": "…",
  "doi": "10.1007/s10664-025-10758-3",
  "source": "local_upload",
  "originalFile": "LLMs作黑客：自主Linux特权升级攻击.pdf",
  "sha256": "…",
  "processedAt": "2026-11-09T…"
}
```

字段来源优先级（高 → 低）：

1. 命令行参数（单篇）：`--title/--authors/--year/--venue/--doi`
2. `data/<pdf_stem>.meta.json` sidecar（支持 `keywords` / `关键词`）
3. `paper.md` 首页规则（标题行、作者行、关键词行、`Published online`/`©`/`收稿日期`/引用格式、DOI）
4. PDF 内嵌元数据（`/Title`、`/Author`）
5. 文件名（仅 title 的最终兜底）

`chunk.json` 顶层还有一份 `paper` 书目块，内容与 metadata 的
title/authors/keywords/year/venue/doi 对齐，检索时不必再回查 metadata.json。

chunker v9–v11 起：

- 每个 chunk 的 `metadata` 包含 `chunk_type`、`is_front_matter`、`chunk_flags`；
- v10 子块按 300–600 token 切分，表格按行分组并重复表头；
- 同一章节内多个子块会生成 `parents` 父块，子块带 `parent_chunk_id`；
- `paper.keywords` 写入 `chunk.json`，建索引时提升到 `chunks.jsonl` 记录顶层；
- `rag/build_index.py` 默认排除 `front_matter` / `back_matter` / `image`，
  所以 v11 源 427 chunks → 索引 418，父块 84 个。
类型定义、父块和过滤规则见 [chunking_and_quality.md](chunking_and_quality.md)。

## 当前 10 篇的元数据

| paperId | 标题 | 作者 | 年份 | 期刊/会议 | DOI |
|---|---|---|---:|---|---|
| LLMs作黑客_自主Linux特权升级攻击 | LLMs as Hackers: Autonomous Linux Privilege Escalation Attacks | Andreas Happe、Aaron Kaplan、Jürgen Cito | 2026 | — | 10.1007/s10664-025-10758-3 |
| PentestGPT_评估和利用自动化渗透测试的大型语言模型 | PentestGPT: Evaluating and Harnessing Large Language Models for Automated Penetration Testing | Gelei Deng 等 10 人 | 2024 | 33rd USENIX Security Symposium | — |
| 一种基于多智能体架构的自动化渗透测试系统 | 一种基于多智能体架构的自动化渗透测试系统 | 董英娟、吕萍、刘兵 | 2026 | — | — |
| 人工智能大模型安全机理研究 | 人工智能大模型安全机理研究 | 孙启、李阳 | 2026 | 信息安全研究 | 10.12379/j.issn.2096-1057.2026.10.03 |
| 基于AI的智能化渗透测试技术研究 | 基于AI的智能化渗透测试技术研究 | 张小梅、郑涛、李长连、刘兵、熊琛、王昭顺 | 2024 | 邮电设计技术 | 10.12045/j.issn.1007-3043.2024.08.001 |
| 基于本体的网络安全知识图谱构建方法 | 基于本体的网络安全知识图谱构建方法 | 许智双、张昆、范俊超、常晓林 | 2024 | — | — |
| 多智能体系统安全防护技术研究综述 | 多智能体系统安全防护技术研究综述 | 汪正阳、刘晓露、沈卓炜、韦梦立 | 2025 | 信息网络安全 | — |
| 大语言模型驱动的网络渗透测试智能体综述 | 大语言模型驱动的网络渗透测试智能体综述 | 申晴、宋磊、周振吉、侯瑞博、战权海、王拓夫 | 2026 | 信息安全研究 | 10.12379/j.issn.2096-1057.2026.08.02 |
| 自动化渗透测试技术研究综述 | 自动化渗透测试技术研究综述 | 陈可、鲁辉、方滨兴、孙彦斌、苏申、田志宏 | 2024 | 软件学报 | 10.13328/j.cnki.jos.007038 |
| 融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪 | 融合异构图网络与大语言模型推理的恶意域名检测方法 | 王闪闪、马昊、李群、潘岳、陈贞翔 | 2026 | 西安邮电大学学报 | 10.13682/j.issn.2095-6533.2026.05.011 |

`—` 表示原文档未明确给出，或当前未补；不影响检索文本，但用于展示/过滤时可补 sidecar。

关键词：9/10 篇从首页 `关键词` / `Keywords` 行提取成功，写入 `metadata.json`；
PentestGPT 原文没有关键词行，保持为空。中英文关键词会合并去重，供 `--keyword` 过滤和
后续 BM25 使用。

## Sidecar 修正记录

以下 7 篇第一次自动抽取时元数据有误，已用 `data/<pdf_stem>.meta.json` 修正：

| 论文 | 原问题 |
|---|---|
| PentestGPT | 标题/作者被 USENIX 封面横幅抢占；年份缺失 |
| 基于AI的智能化渗透测试技术研究 | 把 Keywords 短语当成作者 |
| 多智能体系统安全防护技术研究综述 | 标题缺“多”；把中文引用格式当成作者 |
| 大语言模型驱动的网络渗透测试智能体综述 | 作者缺失；年份取到收稿日期 2025 而非出版年 2026 |
| 融合异构图网络…_王闪闪 | 标题取成期刊页眉；DOI 是全角字符未自动识别 |
| 自动化渗透测试技术研究综述 | 标题尾随 `*`；作者名带空格；年份误取正文中的 2016 |
| 人工智能大模型安全机理研究 | 作者是英文转写，补充中文姓名/期刊 |

修改 sidecar 后，只需对那一篇重跑 CLI：

```bash
python -m utils.read_utils "data/某论文.pdf" --cache data/paper_cache --prefer auto
```

会命中 `paper.md` 缓存，不重跑 Docling；更新 `metadata.json`、`paper.md` 头和 `chunk.json` 的 `paper` 块。

## eval 与正式数据的区别

| | `data/paper_cache` | `eval/work` |
|---|---|---|
| 用途 | 正式数据集 | 评测证据 |
| paperId | 源文件名 | `<序号>_<文件名>` slug |
| 文件 | original.pdf、paper.md、chunk.json、metadata.json、result.json | paper.pdf、paper.md、chunk.json |
| 是否复用缓存 | 是 | 否，每次重新解析 |

**不要从两边同时建索引**，否则同一篇会出现两套 paperId/chunkId。
