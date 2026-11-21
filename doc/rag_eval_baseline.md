# RAG 评测 Baseline

> 本文件由 `eval/run_rag_eval.py --summary doc/rag_eval_baseline.md` 生成，
> 是项目唯一的 baseline 指标来源；不要手工复制到其它文档。
> 当前为 **P0 第二步后**（2026-11-18）：索引 v3、538 chunks、chunker v8。
> 本次评测在 CPU 上运行（GPU 被其他进程占用）；命中类指标与 GPU 运行可比，
> 相似度分数可能有 < 0.002 的数值差异。
>
> **2026-11-19 v9 更新**：子块边界和 embedding 未变，v9 检索指标与下表一致
> （section_hit@5 0.923、MRR@10 0.763、noise@5 0.123）；索引升级为
> `index_version=4`、chunker v9、新增 132 个父块。新增 `parent_hit@5=0.923`、
> `parent_hit@10=0.942`、`parent_recall@5=0.891`。下表 manifest 仍是 P0 快照。
>
> **2026-11-20 P1 在线检索实验**（v9 索引，52 条 answerable）：
>
> | 配置 | section_hit@5 | MRR@10 | noise@5 | section_hit@10 |
> |---|---:|---:|---:|---:|
> | vector（默认） | 0.923 | 0.763 | 0.123 | 0.942 |
> | hybrid, ck=20, bm25=0.05 | 0.942 | 0.768 | 0.115 | 0.962 |
> | hybrid + rerank top-10 | 0.942 | 0.771 | 0.096 | 0.962 |
> | hybrid + rerank + 学术 instruction | 0.923 | 0.755 | 0.100 | 0.942 |
>
> hybrid 修复 q029@5，rerank 修复 q027@5；q012/q033 仍未命中。
> 默认仍为 vector，以上配置通过 CLI 参数显式开启。
>
> **2026-11-20 V10 切块实验**（v10 索引，52 条 answerable）：
>
> | 配置 | section_hit@5 | MRR@10 | noise@5 | section_hit@10 |
> |---|---:|---:|---:|---:|
> | v9 vector | 0.923 | 0.763 | 0.123 | 0.942 |
> | v10 vector（默认） | 0.942 | 0.830 | 0.115 | 0.962 |
> | v10 hybrid | 0.942 | 0.836 | 0.119 | 0.962 |
> | v10 hybrid + rerank | 0.923 | 0.782 | 0.100 | 0.962 |
>
> V10 修复 q029@5、q027@10，q039 保持命中；q012/q033 仍未命中。
> V10 子块 300–600 token，bge-reranker-base 的 512 上限会截断，重排使 MRR 下降，
> 因此 V10 默认关闭 rerank。别名已迁移到 v10 的 `rag/eval_aliases.json`。
>
> **2026-11-21 Qwen3-8B 4-bit 完整生成 baseline**（v10 vector，60 条）：
>
> | 指标 | 值 |
> |---|---:|
> | coverage / errors | 1.000 / 0 |
> | citation_precision_gold | 0.747 |
> | citation_recall_gold | 0.642 |
> | citation_hit_gold_rate | 0.827 |
> | citation_precision_paper | 0.942 |
> | invalid_citation_rate | 0.0096 |
> | negative_abstention_soft / exact | 0.875 / 0.375 |
> | answerable_abstention_soft | 0.000 |
> | negative_spurious_citation | 1.000 |
> | answer_chars / context_chars | 282 / 6505 |
> | latency_ms | 3474 |
>
> 4-bit 权重约 5.7GB，16GB 卡可同时容纳 embedding + 8B + KV cache。
> 负例即使拒答也会引用片段，后续需要调整 prompt/引用策略。
>
> **2026-11-21 prompt A/B**（同一 v10 检索、Qwen3-8B 4-bit）：
>
> | prompt | precision_gold | recall_gold | hit_gold | paper_precision | invalid | neg_soft | neg_spurious |
> |---|---:|---:|---:|---:|---:|---:|---:|
> | v1 | 0.747 | 0.642 | 0.827 | 0.942 | 0.0096 | 0.875 | 1.000 |
> | v2 | 0.771 | 0.656 | 0.827 | 0.923 | 0.0192 | 0.750 | 1.000 |
> | v3 | 0.772 | 0.671 | 0.846 | 0.917 | 0.0096 | 1.000 | 1.000 |
> | v4（采用） | 0.768 | 0.671 | 0.846 | 0.923 | 0.0096 | 1.000 | 0.875 |
>
> v4 增加：具体正文优先、拒答/证据引用约束、跨论文约束、
> parentId 禁引、禁止猜测相邻 chunkId。  
> 当前剩余：q005 碎块引用、q033 猜测不存在 chunkId、citation support 未独立度量。
>
> **2026-11-21 V11 碎块合并**（chunker v11，index v6，60 条）：
>
> - 源 428→427 chunks，索引 419→418，父块仍 84；
> - 只合并 1 处：`p0004:s0002` 53→421 字；
> - 检索：section_hit@5 0.942、MRR 0.830→**0.845**、noise@5 0.115、@10 0.962；
> - 生成（prompt v4）：precision 0.768→**0.787**、recall 0.671→**0.677**、
>   hit 0.846→**0.865**、negative_spurious 0.875；
> - q005 从引用 `p0004` 改为引用 gold `p0008:s0003`；
> - q002 gold 修正为 `p0004:s0002`（reference 对应 PentestAgent 三步，不是 2.1 节）。

## 0. P0 前后对比（52 条 answerable）

| 指标 | P0 前 @5 | P0 后 @5 | P0 前 @10 | P0 后 @10 |
|---|---:|---:|---:|---:|
| paper_hit | 0.981 | 0.981 | 0.981 | 0.981 |
| section_hit | 0.923 | 0.923 | 0.942 | 0.942 |
| chunk_recall | 0.744 | 0.744 | 0.810 | 0.803 |
| full_section_recall | 0.615 | 0.615 | 0.712 | 0.712 |
| noise | 0.158 | **0.123** | 0.187 | **0.142** |
| noise_raw | 0.181 | **0.146** | 0.200 | **0.156** |
| MRR@10 | 0.764 | 0.763 | — | — |
| top1_score | 0.732 | 0.733 | — | — |

结论：前置元数据/图片/文末内容不再进入索引，噪声明显下降；
`section_hit` 和 `paper_hit` 保持不变；`chunk_recall@10` 和 MRR 有极小波动，属于内容清理后的排序变化。

## 评测来源

- 创建时间：2026-11-18T20:13:51+08:00
- Git：{'commit': 'f0ae6f0', 'dirty': True}
- Eval SHA256：`a51e8abd5e6fe0cbf2cefc18c7ebf613ddbcd82049d1f8434d32cb32911d6431`
- Alias SHA256：`c7ac242bf16438bc9d7e67a7be297070bc5395fdc29f0cc8fc5306498bfb5786`
- Index manifest：`{"index_version": 3, "created_at": "2026-11-18T20:12:04+08:00", "backend": "qwen3", "model": "/home/user/data/2025/wen/Pre_Models/Qwen3-Embedding-0.6B", "model_path": "/home/user/data/2025/wen/Pre_Models/Qwen3-Embedding-0.6B", "dim": 1024, "normalized": true, "max_length": 2048, "batch_size": 16, "query_instruction": "Given a web search query, retrieve relevant passages that answer the query", "chunk_count": 538, "source_chunk_count": 547, "paper_count": 10, "chunker_versions": [8], "chunk_type_counts": {"abstract": 3, "body": 432, "figure_caption": 6, "table": 79, "title": 18}, "source_chunk_type_counts": {"abstract": 3, "back_matter": 1, "body": 432, "figure_caption": 6, "front_matter": 7, "image": 1, "table": 79, "title": 18}, "excluded_types": ["back_matter", "front_matter", "image"], "excluded_counts": {"back_matter": 1, "front_matter": 7, "image": 1}, "reused_embeddings_count": 441, "embedded_count": 97, "source_dir": "/home/user/data/2025/wen/rag_assistant/rag_pdf_cloud/data/paper_cache", "embeddings_file": "embeddings.npy", "chunks_file": "chunks.jsonl"}`

## 1. 校验

- queries=60 answerable=52 negatives=8
- paper mapped=55/55
- section={'exact': 39, 'normalized': 9, 'alias': 4, 'unresolved': 0, 'mapped': 52}
- gold histogram={1: 23, 2: 13, 3: 9, 4: 4, 5: 2, 6: 1} multi_chunk=29 max=6
- page mismatches=['q006', 'q013', 'q034']
- negatives with real paper=3 sentinels={'N/A': 5, 'N/A（该文未涉及）': 3}
- index={'chunk_count': 538, 'paper_count': 10, 'index_version': 3, 'chunker_versions': [8], 'dim': 1024, 'backend': 'qwen3', 'model': '/home/user/data/2025/wen/Pre_Models/Qwen3-Embedding-0.6B'}

## 2. 检索

| 指标 | @5 | @10 |
|---|---|---|
| paper_hit | 0.981 | 0.981 |
| section_hit | 0.923 | 0.942 |
| chunk_recall | 0.744 | 0.803 |
| full_section_recall | 0.615 | 0.712 |
| noise | 0.123 | 0.142 |
| noise_raw | 0.146 | 0.156 |

- MRR@10=0.7630036630036631
- top1_score=0.733271327156287
- negatives={"count": 8, "avg_top1_score": 0.610278494656086, "avg_score": 0.5530934944748879, "named_paper_in_topk_rate": 0.375, "noise_raw": {"5": 0.25, "10": 0.2125}}

### by_type

| type | n | section_hit@5 | mrr@10 |
|---|---:|---:|---:|
| comparison | 7 | 0.7142857142857143 | 0.6 |
| paper_level | 7 | 0.8571428571428571 | 0.7142857142857143 |
| technical | 38 | 0.9736842105263158 | 0.8020050125313283 |

### by_difficulty

| difficulty | n | section_hit@5 | mrr@10 |
|---|---:|---:|---:|
| easy | 9 | 1.0 | 0.8055555555555556 |
| hard | 13 | 0.9230769230769231 | 0.8846153846153846 |
| medium | 30 | 0.9 | 0.6975396825396826 |
### section_hit@5 未命中（4）

- q012 该综述在总结与展望部分提出了哪些后续研究方向？ | gold=['自动化渗透测试技术研究综述:p0013:s0002'] | top=一种基于多智能体架构的自动化渗透测试系统:p0010:s0001(0.640,body)；人工智能大模型安全机理研究:p0002:s0002(0.411,body)；大语言模型驱动的网络渗透测试智能体综述:p0007:s0002(0.409,body)；LLMs作黑客：自主Linux特权升级攻击:p0004:s0001(0.402,body)；多智能体系统安全防护技术研究综述:p0002:s0002(0.399,body)
- q027 与基于手工统计特征的方法和基于图结构的 DeepDom 方法相比，HGAT-LLM 的优势体现在哪里？ | gold=['融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0007:s0004', '融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0008:s0001', '融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0008:s0002'] | top=融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0006:s0001(0.652,body)；融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0009:s0002(0.649,table)；融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0004:s0001(0.641,body)；融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0006:s0002(0.631,body)；融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0003:s0002(0.629,body)
- q029 探索性研究中 GPT-4、Bard 与 GPT-3.5 在基准上的完成情况分别是怎样的？ | gold=['PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0006:s0003', 'PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0006:s0004', 'PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0006:s0005', 'PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0007:s0001', 'PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0007:s0002', 'PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0007:s0003'] | top=LLMs作黑客：自主Linux特权升级攻击:p0026:s0004(0.652,body)；LLMs作黑客：自主Linux特权升级攻击:p0045:s0002(0.644,body)；LLMs作黑客：自主Linux特权升级攻击:p0008:s0003(0.637,body)；PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0014:s0002(0.622,table)；LLMs作黑客：自主Linux特权升级攻击:p0028:s0003(0.621,table)
- q033 论文如何解释大语言模型与人类渗透测试师在解题策略上的差异？ | gold=['PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0008:s0004', 'PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0008:s0005', 'PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0008:s0006'] | top=PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0005:s0004(0.701,body)；PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0001:s0002(0.695,title)；PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0005:s0005(0.679,body)；LLMs作黑客：自主Linux特权升级攻击:p0042:s0005(0.679,body)；PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0002:s0001(0.671,body)

## 3. 生成

未运行。

## 4. 说明

- `noise@k` 是启发式标签，不是强事实判定；当前索引默认排除 front_matter/back_matter/image。
- `citation_*` 只验证引用是否命中 gold / 预期论文，不等同于事实忠实度。
- `ref_*_f1` 只是与 reference_answer 的字符/token 粗略重叠，不是正确率。
- 本次已完成 chunk_type 标注与前置元数据过滤；未做 reranker、混合检索或 prompt 优化。

