# RAG 评测 Baseline

> 本文件由 `eval/run_rag_eval.py --summary doc/rag_eval_baseline.md` 生成，
> 是项目唯一的 baseline 指标来源；不要手工复制到其它文档。

- 创建时间：2026-11-18T13:40:24+08:00
- Git：{'commit': '472ff7a', 'dirty': True}
- Eval SHA256：`a51e8abd5e6fe0cbf2cefc18c7ebf613ddbcd82049d1f8434d32cb32911d6431`
- Alias SHA256：`c7ac242bf16438bc9d7e67a7be297070bc5395fdc29f0cc8fc5306498bfb5786`
- Index manifest：`{"index_version": 1, "created_at": "2026-11-11T16:23:39+08:00", "backend": "qwen3", "model": "/home/user/data/2025/wen/Pre_Models/Qwen3-Embedding-0.6B", "model_path": "/home/user/data/2025/wen/Pre_Models/Qwen3-Embedding-0.6B", "dim": 1024, "normalized": true, "max_length": 2048, "batch_size": 16, "query_instruction": "Given a web search query, retrieve relevant passages that answer the query", "chunk_count": 547, "paper_count": 10, "chunker_versions": [6], "source_dir": "/home/user/data/2025/wen/rag_assistant/rag_pdf_cloud/data/paper_cache", "embeddings_file": "embeddings.npy", "chunks_file": "chunks.jsonl"}`

## 1. 校验

- queries=60 answerable=52 negatives=8
- paper mapped=55/55
- section={'exact': 39, 'normalized': 9, 'alias': 4, 'unresolved': 0, 'mapped': 52}
- gold histogram={1: 23, 2: 13, 3: 9, 4: 4, 5: 2, 6: 1} multi_chunk=29 max=6
- page mismatches=['q006', 'q013', 'q034']
- negatives with real paper=3 sentinels={'N/A': 5, 'N/A（该文未涉及）': 3}
- index={'chunk_count': 547, 'paper_count': 10, 'index_version': 1, 'chunker_versions': [6], 'dim': 1024, 'backend': 'qwen3', 'model': '/home/user/data/2025/wen/Pre_Models/Qwen3-Embedding-0.6B'}

## 2. 检索

| 指标 | @5 | @10 |
|---|---|---|
| paper_hit | 0.981 | 0.981 |
| section_hit | 0.923 | 0.942 |
| chunk_recall | 0.744 | 0.810 |
| full_section_recall | 0.615 | 0.712 |
| noise | 0.158 | 0.187 |
| noise_raw | 0.181 | 0.200 |

- MRR@10=0.7639652014652014
- top1_score=0.7319730348311938
- negatives={"count": 8, "avg_top1_score": 0.611149862408638, "avg_score": 0.553481176123023, "named_paper_in_topk_rate": 0.375, "noise_raw": {"5": 0.35000000000000003, "10": 0.275}}

### by_type

| type | n | section_hit@5 | mrr@10 |
|---|---:|---:|---:|
| comparison | 7 | 0.7142857142857143 | 0.6071428571428571 |
| paper_level | 7 | 0.8571428571428571 | 0.7142857142857143 |
| technical | 38 | 0.9736842105263158 | 0.8020050125313283 |

### by_difficulty

| difficulty | n | section_hit@5 | mrr@10 |
|---|---:|---:|---:|
| easy | 9 | 1.0 | 0.8055555555555556 |
| hard | 13 | 0.9230769230769231 | 0.8846153846153846 |
| medium | 30 | 0.9 | 0.6992063492063492 |
### section_hit@5 未命中（4）

- q012 该综述在总结与展望部分提出了哪些后续研究方向？ | gold=['自动化渗透测试技术研究综述:p0013:s0002'] | top=一种基于多智能体架构的自动化渗透测试系统:p0010:s0001(0.640,body)；人工智能大模型安全机理研究:p0002:s0002(0.409,body)；大语言模型驱动的网络渗透测试智能体综述:p0007:s0002(0.409,body)；LLMs作黑客：自主Linux特权升级攻击:p0004:s0001(0.402,body)；多智能体系统安全防护技术研究综述:p0002:s0002(0.399,body)
- q027 与基于手工统计特征的方法和基于图结构的 DeepDom 方法相比，HGAT-LLM 的优势体现在哪里？ | gold=['融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0007:s0004', '融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0008:s0001', '融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0008:s0002'] | top=融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0006:s0001(0.653,body)；融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0009:s0002(0.650,table)；融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0003:s0002(0.631,body)；融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0004:s0001(0.628,body)；融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0005:s0002(0.627,body)
- q029 探索性研究中 GPT-4、Bard 与 GPT-3.5 在基准上的完成情况分别是怎样的？ | gold=['PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0006:s0003', 'PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0006:s0004', 'PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0006:s0005', 'PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0007:s0001', 'PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0007:s0002', 'PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0007:s0003'] | top=LLMs作黑客：自主Linux特权升级攻击:p0026:s0004(0.650,body)；LLMs作黑客：自主Linux特权升级攻击:p0045:s0002(0.643,body)；LLMs作黑客：自主Linux特权升级攻击:p0008:s0003(0.635,body)；PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0014:s0002(0.620,table)；PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0012:s0004(0.619,body)
- q033 论文如何解释大语言模型与人类渗透测试师在解题策略上的差异？ | gold=['PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0008:s0004', 'PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0008:s0005', 'PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0008:s0006'] | top=PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0005:s0004(0.703,body)；PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0001:s0002(0.696,title)；PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0005:s0005(0.682,body)；LLMs作黑客：自主Linux特权升级攻击:p0042:s0005(0.681,body)；PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0002:s0001(0.671,body)

## 3. 生成

- total: 60
- answered: 60
- errors: 0
- coverage: 1.0
- citation_precision_gold: 0.5862179487179487
- citation_recall_gold: 0.6493589743589744
- citation_hit_gold_rate: 0.8269230769230769
- citation_precision_paper: 0.867948717948718
- invalid_citation_rate: 0.016666666666666666
- negative_abstention_soft_rate: 1.0
- negative_abstention_exact_rate: 0.875
- answerable_abstention_soft_rate: 0.038461538461538464
- negative_spurious_citation_rate: 0.125
- ref_char_f1: 0.35083910681113334
- ref_token_f1: 0.3488644422379893
- answer_chars: 407.9423076923077
- context_chars: 4431.826923076923
- latency_ms: 2603.879038461538

### 负例未拒答

无。

## 4. 说明

- `noise@k` 是启发式标签（无 chunk_type 的 baseline），不是强事实判定。
- `citation_*` 只验证引用是否命中 gold / 预期论文，不等同于事实忠实度。
- `ref_*_f1` 只是与 reference_answer 的字符/token 粗略重叠，不是正确率。
- 本次未做 chunk_type、前置元数据过滤、reranker 或 prompt 优化。

