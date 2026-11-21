# V10 8B 4-bit bad cases

> 自动分析，后续需要人工复核。

## 概览

- queries: 60
- answerable: 52
- negatives: 8

| flag | count |
|---|---:|
| zero_gold_precision | 9 |
| negative_with_citation | 8 |
| negative_abstained_soft | 7 |
| low_citation_recall | 6 |
| citation_paper_mismatch | 4 |
| low_ref_f1 | 3 |
| retrieval_miss@5 | 3 |
| short_answer | 2 |
| retrieval_miss@10 | 2 |
| low_citation_precision | 1 |
| invalid_citation | 1 |
| negative_no_abstention | 1 |

## 有问题的 query

| id | type | answerable | hit@5 | hit@10 | gold_rank | cite_p | cite_r | abstain | chars | flags |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| q001 | paper_level | Y | True | True | 2 | 1.000 | 1.000 | False | 52 | short_answer |
| q002 | technical | Y | True | True | 4 | 1.000 | 1.000 | False | 308 | low_ref_f1 |
| q004 | technical | Y | True | True | 1 | 0.000 | 0.000 | False | 342 | zero_gold_precision, citation_paper_mismatch |
| q005 | technical | Y | True | True | 1 | 0.000 | 0.000 | False | 217 | zero_gold_precision |
| q006 | comparison | Y | True | True | 1 | 1.000 | 0.250 | False | 562 | low_citation_recall |
| q011 | technical | Y | True | True | 1 | 1.000 | 0.333 | False | 279 | low_citation_recall |
| q012 | paper_level | Y | False | False | - | 0.000 | 0.000 | False | 69 | retrieval_miss@5, retrieval_miss@10, zero_gold_precision, short_answer |
| q013 | paper_level | Y | True | True | 1 | 0.000 | 0.000 | False | 263 | zero_gold_precision |
| q015 | technical | Y | True | True | 1 | 0.500 | 1.000 | False | 307 | citation_paper_mismatch |
| q022 | paper_level | Y | True | True | 1 | 0.000 | 0.000 | False | 195 | zero_gold_precision |
| q023 | technical | Y | True | True | 1 | 1.000 | 0.333 | False | 137 | low_citation_recall |
| q024 | technical | Y | True | True | 1 | 1.000 | 0.200 | False | 123 | low_citation_recall |
| q027 | comparison | Y | False | True | 10 | 0.000 | 0.000 | False | 378 | retrieval_miss@5, zero_gold_precision |
| q029 | technical | Y | True | True | 3 | 1.000 | 0.250 | False | 274 | low_citation_recall |
| q030 | technical | Y | True | True | 2 | 0.333 | 1.000 | False | 393 | low_citation_precision |
| q031 | technical | Y | True | True | 2 | 0.500 | 1.000 | False | 403 | invalid_citation, citation_paper_mismatch |
| q032 | technical | Y | True | True | 1 | 1.000 | 0.333 | False | 607 | low_citation_recall, low_ref_f1 |
| q033 | comparison | Y | False | False | - | 0.000 | 0.000 | False | 584 | retrieval_miss@5, retrieval_miss@10, zero_gold_precision, low_ref_f1 |
| q044 | comparison | Y | True | True | 1 | 0.500 | 0.500 | False | 229 | citation_paper_mismatch |
| q047 | technical | Y | True | True | 1 | 0.000 | 0.000 | False | 127 | zero_gold_precision |
| q050 | technical | Y | True | True | 1 | 0.000 | 0.000 | False | 436 | zero_gold_precision |
| q053 | technical | N | - | - | - | 0.000 | 0.000 | True | 557 | negative_with_citation, negative_abstained_soft |
| q054 | technical | N | - | - | - | 0.000 | 0.000 | True | 106 | negative_with_citation, negative_abstained_soft |
| q055 | technical | N | - | - | - | 0.000 | 0.000 | True | 165 | negative_with_citation, negative_abstained_soft |
| q056 | paper_level | N | - | - | - | 0.000 | 0.000 | True | 264 | negative_with_citation, negative_abstained_soft |
| q057 | paper_level | N | - | - | - | 0.000 | 0.000 | False | 82 | negative_with_citation, negative_no_abstention |
| q058 | technical | N | - | - | - | 0.000 | 0.000 | True | 163 | negative_with_citation, negative_abstained_soft |
| q059 | technical | N | - | - | - | 0.000 | 0.000 | True | 69 | negative_with_citation, negative_abstained_soft |
| q060 | paper_level | N | - | - | - | 0.000 | 0.000 | True | 171 | negative_with_citation, negative_abstained_soft |

## 逐条摘录

### q001

- query：该综述认为角色设定模块面临的两类核心挑战是什么？
- expected paper：大语言模型驱动的网络渗透测试智能体综述
- expected section：1.2 现实挑战
- gold：['大语言模型驱动的网络渗透测试智能体综述:p0002:s0003']
- flags：short_answer
- answer：1. 能力解锁 2. 场景化适配 [大语言模型驱动的网络渗透测试智能体综述:p0002:s0003]
- citations：['大语言模型驱动的网络渗透测试智能体综述:p0002:s0003']
- retrieval top-5：
  1. 大语言模型驱动的网络渗透测试智能体综述:p0003:s0001 | 2 角色设定模块 | 3-3
  2. 大语言模型驱动的网络渗透测试智能体综述:p0002:s0003 | 1.2 现实挑战 | 2-3 gold
  3. 大语言模型驱动的网络渗透测试智能体综述:p0005:s0001 | 3 任务规划模块 | 5-5
  4. 大语言模型驱动的网络渗透测试智能体综述:p0010:s0001 | 5 交互执行模块 | 10-10
  5. PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0010:s0001 | 5.4 GenerationModule | 10-10

### q002

- query：PentestAgent 框架通过哪三个步骤完成角色能力解锁与边界适配？
- expected paper：大语言模型驱动的网络渗透测试智能体综述
- expected section：2.1 角色能力解锁
- gold：['大语言模型驱动的网络渗透测试智能体综述:p0003:s0002']
- flags：low_ref_f1
- answer：PentestAgent 框架通过以下三个步骤完成角色能力解锁与边界适配： 1. 角色合法性定义：通过赋予 LLMs "渗透测试工程师" 的身份，并提供测试授权背景，使其理解操作的合法性前提 [大语言模型驱动的网络渗透测试智能体综述:p0003:s0002]。 2. 操作边界界定：清晰地划分了合法与非法操作，避免模型触发内置的安全约束机制，导致输出受到限制 [大语言模型驱动的网络渗透测试智能体综述:p0003:s0002]。 3. 任务目标聚焦：将测试任务拆解为具体、可控的子目标，避免使用模糊目标，从而降低模型误判…
- citations：['大语言模型驱动的网络渗透测试智能体综述:p0003:s0002']
- retrieval top-5：
  1. 大语言模型驱动的网络渗透测试智能体综述:p0004:s0002 | 2）PentestAgent 框架 | 4-4
  2. 大语言模型驱动的网络渗透测试智能体综述:p0012:s0003 | 6.1.4 漏洞检测利用能力的局限性 | 12-12
  3. 大语言模型驱动的网络渗透测试智能体综述:p0008:s0003 | 4.2 知识结构优化技术 | 8-8
  4. 大语言模型驱动的网络渗透测试智能体综述:p0003:s0002 | 2.1 角色能力解锁 | 3-4 gold
  5. 大语言模型驱动的网络渗透测试智能体综述:p0004:s0001 | 1）AutoAttacker 框架 | 4-4

### q004

- query：该综述把任务规划技术归纳为哪三类思路？各自代表框架是什么？
- expected paper：大语言模型驱动的网络渗透测试智能体综述
- expected section：3.1 任务规划技术
- gold：['大语言模型驱动的网络渗透测试智能体综述:p0005:s0002']
- flags：zero_gold_precision, citation_paper_mismatch
- answer：1. 结构化约束思路：通过预设明确的任务框架，将多步骤攻击计划限制在逻辑闭环内的3步流程内，代表框架是渗透测试任务树（Pentest Task Tree, PTT）[大语言模型驱动的网络渗透测试智能体综述:p0005:s0003]。 2. 协同分工思路：采用LangGraph图结构，将各智能体或功能模块作为节点，通过边进行通信与协作，显著提升了路径规划的灵活性和执行效率，代表框架是BreachSeek [大语言模型驱动的网络渗透测试智能体综述:p0005:s0003]。 3. 状态转换思路：通过动态派生机制，根据当…
- citations：['大语言模型驱动的网络渗透测试智能体综述:p0005:s0003', '一种基于多智能体架构的自动化渗透测试系统:p0007:s0001']
- retrieval top-5：
  1. 大语言模型驱动的网络渗透测试智能体综述:p0005:s0002 | 3.1 任务规划技术 | 5-5 gold
  2. 大语言模型驱动的网络渗透测试智能体综述:p0005:s0001 | 3 任务规划模块 | 5-5
  3. 一种基于多智能体架构的自动化渗透测试系统:p0007:s0001 | 1.3.2任务分解与调度机制 | 7-7
  4. 大语言模型驱动的网络渗透测试智能体综述:p0005:s0003 | 1）结构化约束 | 5-5
  5. 一种基于多智能体架构的自动化渗透测试系统:p0007:s0002 | a）文字形式的结构化任务描述 | 7-7

### q005

- query：PentestAgent 构建的层次化树状知识库分为哪三层，各层存放什么？
- expected paper：大语言模型驱动的网络渗透测试智能体综述
- expected section：4.2 知识结构优化技术
- gold：['大语言模型驱动的网络渗透测试智能体综述:p0008:s0002', '大语言模型驱动的网络渗透测试智能体综述:p0008:s0003', '大语言模型驱动的网络渗透测试智能体综述:p0009']
- flags：zero_gold_precision
- answer：1. 第1层存储目标系统运行的应用程序和服务清单，明确知识关联的核心对象 [大语言模型驱动的网络渗透测试智能体综述:p0004:s0002]。 2. 第2层存储特定应用和服务的漏洞详情，包括漏洞类型、危害等级、影响版本等关键信息 [大语言模型驱动的网络渗透测试智能体综述:p0004:s0002]。 3. 第3层存储每个漏洞的具体利用方法、工具链和操作步骤 [大语言模型驱动的网络渗透测试智能体综述:p0004:s0002]。
- citations：['大语言模型驱动的网络渗透测试智能体综述:p0004:s0002']
- retrieval top-5：
  1. 大语言模型驱动的网络渗透测试智能体综述:p0008:s0003 | 4.2 知识结构优化技术 | 8-8 gold
  2. 大语言模型驱动的网络渗透测试智能体综述:p0009 | 4.2 知识结构优化技术 | 9-10 gold
  3. 大语言模型驱动的网络渗透测试智能体综述:p0004:s0002 | 2）PentestAgent 框架 | 4-4
  4. PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0009:s0001 | 5.3 ReasoningModule | 9-9
  5. 大语言模型驱动的网络渗透测试智能体综述:p0008:s0002 | 4.2 知识结构优化技术 | 8-8 gold

### q006

- query：按该综述的框架对比表，PentestGPT 与 AutoAttacker 在评估场景上的差异是什么？
- expected paper：大语言模型驱动的网络渗透测试智能体综述
- expected section：6.1.6 评估体系与现实场景的割裂问题
- gold：['大语言模型驱动的网络渗透测试智能体综述:p0012:s0005', '大语言模型驱动的网络渗透测试智能体综述:p0013:s0001', '大语言模型驱动的网络渗透测试智能体综述:p0013:s0002', '大语言模型驱动的网络渗透测试智能体综述:p0013:s0003']
- flags：low_citation_recall
- answer：PentestGPT 与 AutoAttacker 在评估场景上的差异主要体现在以下几个方面： 1. **评估目标**：PentestGPT 的评估目标包括来自 HackTheBox 和 VulnHub 的真实测试目标，共 13 个目标，182 个子任务，覆盖 OWASP Top 10 漏洞 和 18 个 CWE 项目 [大语言模型驱动的网络渗透测试智能体综述:p0013:s0002]。而 AutoAttacker 的评估目标是 MITRE ATT&CK 中的 14 个任务 [大语言模型驱动的网络渗透测试智能体综述…
- citations：['大语言模型驱动的网络渗透测试智能体综述:p0013:s0002']
- retrieval top-5：
  1. 大语言模型驱动的网络渗透测试智能体综述:p0013:s0002 | 评估场景 | 13-13 gold
  2. 大语言模型驱动的网络渗透测试智能体综述:p0013:s0003 | 评估场景 | 13-13 gold
  3. 大语言模型驱动的网络渗透测试智能体综述:p0010:s0003 | 1）AutoPentest [47] | 10-10
  4. 一种基于多智能体架构的自动化渗透测试系统:p0009:s0003 | 2.1.2 picoMini | 9-9
  5. PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0013:s0002 | 6.3 Strategy Evaluation (RQ4) | 13-13

### q011

- query：该综述认为强化学习为什么适合用于渗透过程的自主决策？
- expected paper：自动化渗透测试技术研究综述
- expected section：3.4 渗透过程的自主决策
- gold：['自动化渗透测试技术研究综述:p0011:s0002', '自动化渗透测试技术研究综述:p0011:s0003', '自动化渗透测试技术研究综述:p0012:s0001']
- flags：low_citation_recall
- answer：1. 强化学习适合用于渗透过程的自主决策，因为它能够根据环境状态选择不同策略，以最大化预期利益 [自动化渗透测试技术研究综述:p0011:s0002]。 2. 强化学习模型可以适应网络安全不断变化的性质，具备学习适应性和探索未知的能力，使系统能够自动选择最佳渗透行为并不断优化策略 [自动化渗透测试技术研究综述:p0011:s0002]。 3. 强化学习在自动化渗透中的应用带来了自主决策、学习适应性和探索未知的能力，使系统能够自动选择最佳渗透行为，不断调整和优化策略以适应不同的渗透测试环境 [自动化渗透测试技术研究综…
- citations：['自动化渗透测试技术研究综述:p0011:s0002']
- retrieval top-5：
  1. 自动化渗透测试技术研究综述:p0011:s0002 | 3.4 渗透过程的自主决策 | 11-11 gold
  2. 自动化渗透测试技术研究综述:p0011:s0003 | 3.4 渗透过程的自主决策 | 11-11 gold
  3. 基于AI的智能化渗透测试技术研究:p0001:s0004 | Keywords： | 1-1
  4. 自动化渗透测试技术研究综述:p0012:s0003 | 3.5 小 结 | 12-12
  5. 自动化渗透测试技术研究综述:p0002:s0003 | Survey on Automated Penetration Testing Technology Research | 2-2

### q012

- query：该综述在总结与展望部分提出了哪些后续研究方向？
- expected paper：自动化渗透测试技术研究综述
- expected section：4 总结与展望
- gold：['自动化渗透测试技术研究综述:p0013:s0002']
- flags：retrieval_miss@5, retrieval_miss@10, zero_gold_precision, short_answer
- answer：1. 从数据支持、组件标准和应用范围三个角度提出潜在的未来研究方向 [一种基于多智能体架构的自动化渗透测试系统:p0010:s0001]。
- citations：['一种基于多智能体架构的自动化渗透测试系统:p0010:s0001']
- retrieval top-5：
  1. 一种基于多智能体架构的自动化渗透测试系统:p0010:s0001 | 3 展望 | 10-10
  2. 大语言模型驱动的网络渗透测试智能体综述:p0007:s0002 | 4 记忆管理模块 | 7-7
  3. 人工智能大模型安全机理研究:p0002:s0003 | 1 大模型安全研究现状 | 2-2
  4. LLMs作黑客：自主Linux特权升级攻击:p0004:s0001 | 2 Background and Related Work | 4-4
  5. 人工智能大模型安全机理研究:p0002:s0002 | 0 引言 | 2-2

### q013

- query：该文提出的智能化渗透测试包含哪些技术手段，与传统自动化测试的关键区别是什么？
- expected paper：基于AI的智能化渗透测试技术研究
- expected section：2 智能化渗透测试
- gold：['基于AI的智能化渗透测试技术研究:p0001:s0006']
- flags：zero_gold_precision
- answer：1. 该文提出的智能化渗透测试包含的技术手段包括：自动化扫描工具、基于机器学习和深度学习的指纹识别、知识推理以选择攻击目标、优先级调度算法对多线程任务进行智能资源分配 [基于AI的智能化渗透测试技术研究:p0007]。 2. 与传统自动化测试的关键区别在于：智能化渗透测试利用人工智能技术，如强化学习实现攻击决策智能体的自进化学习，能够动态生成攻击行为，并根据目标网络环境智能选择攻击策略，而传统自动化测试通常基于已知的攻击模式和漏洞库，缺乏灵活性和自适应能力 [基于AI的智能化渗透测试技术研究:p0001:s0002…
- citations：['基于AI的智能化渗透测试技术研究:p0007', '基于AI的智能化渗透测试技术研究:p0001:s0002']
- retrieval top-5：
  1. 基于AI的智能化渗透测试技术研究:p0001:s0006 | 2 智能化渗透测试 | 1-1 gold
  2. 基于AI的智能化渗透测试技术研究:p0001:s0005 | 1 概述 | 1-1
  3. 基于AI的智能化渗透测试技术研究:p0007 | 3 智能化渗透测试的总结和展望 | 7-7
  4. 基于AI的智能化渗透测试技术研究:p0001:s0002 | 摘 要： | 1-1
  5. 自动化渗透测试技术研究综述:p0002:s0002 | Survey on Automated Penetration Testing Technology Research | 2-2

### q015

- query：在资产识别中，LSTM 与 CNN 各自解决什么问题，如何组合？
- expected paper：基于AI的智能化渗透测试技术研究
- expected section：2.1.2 资产数据分类识别技术
- gold：['基于AI的智能化渗透测试技术研究:p0003:s0001']
- flags：citation_paper_mismatch
- answer：- LSTM 在资产识别中主要用于捕捉数据中的时序依赖关系，能够处理资产数据中的语义时序性，提取出整体依赖关系，以实现对资产类型的判定 [基于AI的智能化渗透测试技术研究:p0003:s0001]。 - CNN 在资产识别中主要用于提取局部特征，通过卷积滤波器捕获相邻元素之间的本地依赖关系，从而提取资产数据的关键特征 [基于本体的网络安全知识图谱构建方法:p0008:s0001]。 - LSTM 与 CNN 的组合方式是将 LSTM 提取的特征向量作为 CNN 的输入，进一步提取序列的特征向量，最终通过 Softm…
- citations：['基于AI的智能化渗透测试技术研究:p0003:s0001', '基于本体的网络安全知识图谱构建方法:p0008:s0001']
- retrieval top-5：
  1. 基于AI的智能化渗透测试技术研究:p0003:s0001 | 2.1.2 资产数据分类识别技术 | 3-3 gold
  2. 基于本体的网络安全知识图谱构建方法:p0008:s0001 | 2）CNN层 | 8-8
  3. 基于AI的智能化渗透测试技术研究:p0002 | 2.1 智能化资产识别 | 2-3
  4. 一种基于多智能体架构的自动化渗透测试系统:p0003:s0002 | 1）知识时效性与专业性不足 | 3-3
  5. 基于本体的网络安全知识图谱构建方法:p0005 | 2.3.1 命名实体识别 | 5-6

### q022

- query：该文从哪三个层面提出构建大模型安全理论体系的建议？
- expected paper：人工智能大模型安全机理研究
- expected section：4 加快构建人工智能大模型安全理论体系的建议
- gold：['人工智能大模型安全机理研究:p0006:s0001']
- flags：zero_gold_precision
- answer：1. 技术层面：从技术攻防角度提出建议，以增强大模型的安全性 [人工智能大模型安全机理研究:p0001:s0002]。 2. 治理层面：提出治理规则的建议，以完善相关法律法规和政策制度 [人工智能大模型安全机理研究:p0001:s0002]。 3. 国际合作层面：建议加强国际合作，以构建基于科学共识与互信机制的国际治理架构 [人工智能大模型安全机理研究:p0001:s0002]。
- citations：['人工智能大模型安全机理研究:p0001:s0002']
- retrieval top-5：
  1. 人工智能大模型安全机理研究:p0006:s0001 | 4 加快构建人工智能大模型安全理 论体系的建议 | 6-6 gold
  2. 人工智能大模型安全机理研究:p0002:s0002 | 0 引言 | 2-2
  3. 人工智能大模型安全机理研究:p0001:s0002 | Research on the Security Mechanism of Large Language Model | 1-1
  4. 人工智能大模型安全机理研究:p0006:s0005 | 5 结语 | 6-6
  5. 人工智能大模型安全机理研究:p0004:s0003 | 3 复杂适应系统视角下的大模型安 全机理 | 4-4

### q023

- query：HGAT-LLM 构建的异构信息网络包含哪些实体类型与关系类型？
- expected paper：融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪
- expected section：2.1 异构信息网络构建与元路径挖掘
- gold：['融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0004:s0002', '融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0004:s0003', '融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0005:s0001']
- flags：low_citation_recall
- answer：- 实体类型包括：域名、IP、注册者、网段、CNAMe [融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0005:s0001]。 - 关系类型包括：解析、指向、被注册、属于 [融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0005:s0001]。
- citations：['融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0005:s0001']
- retrieval top-5：
  1. 融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0005:s0001 | ２．１ 异构信息网络构建与元路径挖掘 | 5-5 gold
  2. 融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0004:s0001 | 提供可解释的证据判决报告。ＨＧＡＴèＬＬＭ恶意域 名检测方法架构如图４所示。 | 4-4
  3. 融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0003 | ２ ＨＧＡＴèＬＬＭ恶意域名检测方法 | 3-3
  4. 融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0006:s0001 | ２．２ 基于元路径的图注意力网络 | 6-6
  5. 融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0004:s0003 | ２．１ 异构信息网络构建与元路径挖掘 | 4-4 gold

### q024

- query：为缓解恶意样本稀缺带来的类别不平衡，该文在训练阶段采用了什么策略？
- expected paper：融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪
- expected section：2.2 基于元路径的图注意力网络
- gold：['融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0005:s0002', '融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0005:s0003', '融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0005:s0004', '融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0006:s0001', '融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0006:s0002']
- flags：low_citation_recall
- answer：为缓解恶意样本稀缺带来的类别不平衡，该文在训练阶段采用了加权交叉熵损失函数，将训练集中类别ｃ的样本数量Ｎｃ的倒数作为类别权重ｗｃ∝１／Ｎｃ，并将损失函数定义为 [融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0006:s0001]。
- citations：['融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0006:s0001']
- retrieval top-5：
  1. 融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0006:s0001 | ２．２ 基于元路径的图注意力网络 | 6-6 gold
  2. 融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0001:s0004 | 融合异构图网络与大语言模型推理的恶意域名 检测方法 | 1-1
  3. 融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0006:s0005 | ３．１ 实验环境及参数 | 6-7
  4. 融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0009:s0003 | ３．８ 冷启动检测 | 9-9
  5. 融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0007:s0003 | ３．４ ＨＧＡＴèＬＬＭ细粒度分类表现 | 7-7

### q027

- query：与基于手工统计特征的方法和基于图结构的 DeepDom 方法相比，HGAT-LLM 的优势体现在哪里？
- expected paper：融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪
- expected section：3.5 同类相关工作对比
- gold：['融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0007:s0004', '融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0008:s0001']
- flags：retrieval_miss@5, zero_gold_precision
- answer：1. HGAT-LLM 在冷启动问题上表现更优，因为它不依赖图结构关联，仅通过 LLM 的文本理解能力即可从域名的字符组合、词法等特征中提取深层语义线索，从而在没有图关联辅助的情况下仍能保持较高的检测准确率 [融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0009:s0003]。 2. HGAT-LLM 在多分类任务中表现优于基于图结构的 DeepDom 方法，其对恶意类型的多分类成功率高于 DeepDom 方法 [融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0009:s0003]。 …
- citations：['融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0009:s0003', '融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0006:s0003']
- retrieval top-5：
  1. 融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0009:s0003 | ３．８ 冷启动检测 | 9-9
  2. 融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0004:s0001 | 提供可解释的证据判决报告。ＨＧＡＴèＬＬＭ恶意域 名检测方法架构如图４所示。 | 4-4
  3. 融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0006:s0001 | ２．２ 基于元路径的图注意力网络 | 6-6
  4. 融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0003 | ２ ＨＧＡＴèＬＬＭ恶意域名检测方法 | 3-3
  5. 融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0006:s0003 | ２．３ 基于检索增强的ＬＬＭ协同推理引擎 | 6-6

### q029

- query：探索性研究中 GPT-4、Bard 与 GPT-3.5 在基准上的完成情况分别是怎样的？
- expected paper：PentestGPT：评估和利用自动化渗透测试的大型语言模型
- expected section：4.3 Capability Evaluation (RQ1)
- gold：['PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0006:s0003', 'PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0007:s0001', 'PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0007:s0002', 'PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0007:s0003']
- flags：low_citation_recall
- answer：1. 在探索性研究中，GPT-3.5 在基准测试中成功完成了 24 个子任务（31.17%）[PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0006:s0003]。 2. 在探索性研究中，GPT-4 在基准测试中成功完成了 55 个子任务（71.43%）[PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0006:s0003]。 3. 在探索性研究中，Bard 在基准测试中成功完成了 29 个子任务（37.66%）[PentestGPT：评估和利用自动化渗透测试的大型语言模型:p00…
- citations：['PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0006:s0003']
- retrieval top-5：
  1. LLMs作黑客：自主Linux特权升级攻击:p0045 | 7 Experience and Guidance | 45-46
  2. PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0012:s0002 | 6.1 Evaluation Settings | 12-12
  3. PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0007:s0002 | 4.3 Capability Evaluation (RQ1) | 7-7 gold
  4. PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0007:s0001 | 4.3 Capability Evaluation (RQ1) | 7-7 gold
  5. 一种基于多智能体架构的自动化渗透测试系统:p0009:s0003 | 2.1.2 picoMini | 9-9

### q030

- query：PENTESTGPT 的三个模块如何分工，解析模块处理哪几类信息？
- expected paper：PentestGPT：评估和利用自动化渗透测试的大型语言模型
- expected section：5.5 Parsing Module
- gold：['PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0011:s0001']
- flags：low_citation_precision
- answer：PENTESTGPT 的三个模块分工如下： 1. **Reasoning Module**：负责解析用户意图和安全测试工具输出，识别关键子任务，并指导后续操作。[PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0008:s0001] 2. **Generation Module**：将 Reasoning Module 识别出的子任务转化为具体的命令或操作步骤，确保 LLM 生成的操作在实际环境中可行。[PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0010:s0001] 3. *…
- citations：['PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0008:s0001', 'PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0010:s0001', 'PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0011:s0001']
- retrieval top-5：
  1. PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0008:s0001 | 5.1 Overview | 8-8
  2. PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0011:s0001 | 5.5 ParsingModule | 11-11 gold
  3. PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0013:s0003 | 6.4 Ablation Study (RQ5) | 13-14
  4. PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0010:s0002 | 5.4 GenerationModule | 10-11
  5. PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0013:s0002 | 6.3 Strategy Evaluation (RQ4) | 13-13

### q031

- query：PENTESTGPT-GPT-4 在基准上的任务完成表现如何？
- expected paper：PentestGPT：评估和利用自动化渗透测试的大型语言模型
- expected section：6.2 Performance Evaluation (RQ3)
- gold：['PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0012:s0003']
- flags：invalid_citation, citation_paper_mismatch
- answer：- PENTESTGPT-GPT-4 在基准测试中成功解决了 6 个容易难度的目标和 2 个中等难度的目标，表现优于 PENTESTGPT-GPT-3.5 和 naive LLMs [PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0012:s0003]。 - PENTESTGPT-GPT-4 在子任务完成数量上比 naive GPT-4 多出 111%，完成 57 个子任务，而 naive GPT-4 完成 27 个 [PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0012:s0…
- citations：['PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0012:s0003', 'parentId: 一种基于多智能体架构的自动化渗透测试系统:par:p0009:s0002']
- retrieval top-5：
  1. PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0012:s0002 | 6.1 Evaluation Settings | 12-12
  2. PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0012:s0003 | 6.2 Performance Evaluation (RQ3) | 12-12 gold
  3. 一种基于多智能体架构的自动化渗透测试系统:p0009:s0003 | 2.1.2 picoMini | 9-9
  4. PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0013:s0003 | 6.4 Ablation Study (RQ5) | 13-14
  5. PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0012:s0001 | 6 Evaluation | 12-12

### q032

- query：消融实验中三个模块各自的贡献如何？
- expected paper：PentestGPT：评估和利用自动化渗透测试的大型语言模型
- expected section：6.4 Ablation Study (RQ5)
- gold：['PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0013:s0003', 'PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0014:s0001', 'PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0014:s0002']
- flags：low_citation_recall, low_ref_f1
- answer：1. **Parsing Module** 的贡献：在消融实验中，当禁用 Parsing Module（即 PENTESTGPT-NO-PARSING）时，性能仅略有下降。这表明 Parsing Module 对整体性能的贡献相对较小，因为 Reasoning Module 的设计能够补偿其缺失，保持较高的性能 [PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0013:s0003]。 2. **Reasoning Module** 的贡献：当禁用 Reasoning Module（即 PENTES…
- citations：['PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0013:s0003']
- retrieval top-5：
  1. PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0013:s0003 | 6.4 Ablation Study (RQ5) | 13-14 gold
  2. 大语言模型驱动的网络渗透测试智能体综述:p0010:s0001 | 5 交互执行模块 | 10-10
  3. PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0008:s0001 | 5.1 Overview | 8-8
  4. PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0010:s0001 | 5.4 GenerationModule | 10-10
  5. 融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0008:s0002 | ３．６ 消融实验 | 8-8

### q033

- query：论文如何解释大语言模型与人类渗透测试师在解题策略上的差异？
- expected paper：PentestGPT：评估和利用自动化渗透测试的大型语言模型
- expected section：5.2 Design Rationale
- gold：['PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0008:s0002']
- flags：retrieval_miss@5, retrieval_miss@10, zero_gold_precision, low_ref_f1
- answer：1. 论文指出，人类渗透测试师在解题策略上更注重分析执行命令的结果，花费更多时间进行深入分析，而大语言模型（LLMs）则倾向于快速生成更多命令，且命令之间的延迟较低 [PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0005:s0002]。 2. 人类渗透测试师通常会使用枚举工具进行初步侦察，而LLMs则较少执行这些脚本，表现出策略上的差异 [PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0005:s0002]。 3. 人类渗透测试师在面对复杂任务时，会尝试减少命令数量，而LLMs…
- citations：['PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0005:s0002', 'PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0012:s0004']
- retrieval top-5：
  1. PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0005:s0002 | 4 Exploratory Study | 5-5
  2. PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0001:s0002 | PentestGPT: Evaluating and Harnessing Large Language Models for Automated Penetration Testing | 1-1
  3. LLMs作黑客：自主Linux特权升级攻击:p0042:s0004 | 6.5.2 Comparing LLMs to Human Pen-Testers | 42-42
  4. PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0006:s0001 | 4.1 Testing Strategy | 6-6
  5. PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0002:s0001 | PENTESTGPT: Evaluating and Harnessing Large Language Models for Automated Penetration Testing | 2-2

### q044

- query：在 HackTheBox 靶场上，该系统与 PentestGPT 的成功次数对比如何？
- expected paper：一种基于多智能体架构的自动化渗透测试系统
- expected section：2.1.1 HackTheBox
- gold：['一种基于多智能体架构的自动化渗透测试系统:p0008:s0004', '一种基于多智能体架构的自动化渗透测试系统:p0009:s0001']
- flags：citation_paper_mismatch
- answer：- 在 HackTheBox 靶场测试中，本文系统在总成功次数（32次/50次）和总通过靶场数（10个/10个）上均优于 PentestGPT（17次/50次，5个/10个）[一种基于多智能体架构的自动化渗透测试系统:p0008:s0004]。 - 在 HackTheBox 靶场中，PentestGPT 成功完成了 17 次测试，而本文系统成功完成了 32 次测试 [PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0014:s0003]。
- citations：['一种基于多智能体架构的自动化渗透测试系统:p0008:s0004', 'PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0014:s0003']
- retrieval top-5：
  1. 一种基于多智能体架构的自动化渗透测试系统:p0008:s0004 | 2.1.1 HackTheBox | 8-8 gold
  2. PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0014:s0001 | 6.4 Ablation Study (RQ5) | 14-14
  3. PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0014:s0003 | 6.5 Practicality Study (RQ6) | 14-15
  4. 一种基于多智能体架构的自动化渗透测试系统:p0009:s0003 | 2.1.2 picoMini | 9-9
  5. 一种基于多智能体架构的自动化渗透测试系统:p0008:s0003 | 2.1 围绕社区项目的测试 | 8-8

### q047

- query：该模型的命名实体识别实验达到什么指标，相比基线提升了多少？
- expected paper：基于本体的网络安全知识图谱构建方法
- expected section：3.1.1 命名实体识别实验
- gold：['基于本体的网络安全知识图谱构建方法:p0009:s0001', '基于本体的网络安全知识图谱构建方法:p0010:s0003', '基于本体的网络安全知识图谱构建方法:p0010:s0004']
- flags：zero_gold_precision
- answer：- 该模型的命名实体识别实验达到的F1值为86.84% [基于本体的网络安全知识图谱构建方法:p0011:s0001]。 - 相比基线模型BERT-CRF，该模型的F1值提升了10.34% [基于本体的网络安全知识图谱构建方法:p0011:s0001]。
- citations：['基于本体的网络安全知识图谱构建方法:p0011:s0001']
- retrieval top-5：
  1. 基于本体的网络安全知识图谱构建方法:p0010:s0004 | 5）实验结果 | 10-10 gold
  2. 基于本体的网络安全知识图谱构建方法:p0012:s0002 | 3）评价标准 | 12-12
  3. 基于本体的网络安全知识图谱构建方法:p0010:s0003 | 5）实验结果 | 10-10 gold
  4. 基于本体的网络安全知识图谱构建方法:p0011:s0001 | 5）实验结果 | 11-11
  5. 基于本体的网络安全知识图谱构建方法:p0005 | 2.3.1 命名实体识别 | 5-6

### q050

- query：多智能体系统的 6 个固有特性会引发哪些内生安全风险？
- expected paper：多智能体系统安全防护技术研究综述
- expected section：1.2 安全风险的特性
- gold：['多智能体系统安全防护技术研究综述:p0003:s0001']
- flags：zero_gold_precision
- answer：1. 多智能体系统的开放性特性可能引发外部攻击者接入系统，导致数据泄露和系统被操控 [多智能体系统安全防护技术研究综述:p0001:s0003]。 2. 异构性特性可能引发不同智能体之间协议不兼容，导致信息误传或系统不稳定 [多智能体系统安全防护技术研究综述:p0001:s0003]。 3. 自治性特性可能引发智能体在未授权的情况下自主决策，导致系统行为偏离预期 [多智能体系统安全防护技术研究综述:p0001:s0003]。 4. 协同性特性可能引发智能体间信任关系被破坏，导致系统整体安全性能下降 [多智能体系统安…
- citations：['多智能体系统安全防护技术研究综述:p0001:s0003']
- retrieval top-5：
  1. 多智能体系统安全防护技术研究综述:p0003:s0001 | 1.2 安全风险的特性 | 3-3 gold
  2. 多智能体系统安全防护技术研究综述:p0003:s0004 | 2多智能体系统安全防御措施 | 3-4
  3. 多智能体系统安全防护技术研究综述:p0012:s0003 | 4结束语 | 12-13
  4. 多智能体系统安全防护技术研究综述:p0012:s0002 | 3.2多智能体系统安全架构演进 | 12-12
  5. 多智能体系统安全防护技术研究综述:p0001:s0003 | Review of Security Protection Technologies for Multi-Agent Systems | 1-1

### q053

- query：这些文献中针对 Kubernetes 容器逃逸漏洞的自动化利用步骤和成功率数据是什么？
- expected paper：None
- expected section：N/A
- gold：[]
- flags：negative_with_citation, negative_abstained_soft
- answer：- 针对 Kubernetes 容器逃逸漏洞的自动化利用步骤和成功率数据在提供的检索片段中没有直接提及 [自动化渗透测试技术研究综述:p0007:s0002]。 - 有关 LLMs 自主 Linux 特权升级攻击的成功率数据，文献 [70] 提到基于贝叶斯推理实现渗透语义知识挖掘算法，但未提及具体成功率 [LLMs作黑客：自主Linux特权升级攻击:p0008:s0003]。 - 文献 [71] 提到利用 BackTrack4 搭建测试平台，格式化渗透产生的数据，有效利用渗透过程中产生的渗透知识，但未提及具体成功率…
- citations：['自动化渗透测试技术研究综述:p0007:s0002', 'LLMs作黑客：自主Linux特权升级攻击:p0008:s0003']
- retrieval top-5：

### q054

- query：这些文献中的渗透测试智能体是否采用硬件安全模块（HSM）托管密钥，并给出对应的性能开销数据？
- expected paper：None
- expected section：N/A
- gold：[]
- flags：negative_with_citation, negative_abstained_soft
- answer：根据当前检索内容无法回答。提供的检索片段中没有提及任何关于渗透测试智能体是否采用硬件安全模块（HSM）托管密钥的信息，也没有相关的性能开销数据 [大语言模型驱动的网络渗透测试智能体综述:p0001:s0003]。
- citations：['大语言模型驱动的网络渗透测试智能体综述:p0001:s0003']
- retrieval top-5：

### q055

- query：这些文献是否分析了 Mirai 僵尸网络批量利用物联网设备漏洞的自动化流程与感染规模？
- expected paper：None
- expected section：N/A
- gold：[]
- flags：negative_with_citation, negative_abstained_soft
- answer：根据提供的检索片段，这些文献没有直接分析 Mirai 僵尸网络批量利用物联网设备漏洞的自动化流程与感染规模。文献主要集中在自动化渗透测试技术、基于规则和模型的渗透方法、人工智能大模型安全演进趋势以及多智能体架构的渗透测试系统设计上，但未提及 Mirai 僵尸网络的具体分析 [自动化渗透测试技术研究综述:p0006:s0002]。
- citations：['自动化渗透测试技术研究综述:p0006:s0002']
- retrieval top-5：

### q056

- query：这些文献是否用 SMT 求解器（如 Z3）自动求解并生成渗透动作序列，效果如何？
- expected paper：None
- expected section：N/A
- gold：[]
- flags：negative_with_citation, negative_abstained_soft
- answer：根据提供的检索片段，这些文献中并未明确提到使用 SMT 求解器（如 Z3）自动求解并生成渗透动作序列。文献中提到的渗透路径规划方式包括马尔可夫决策、强化学习、经典规划、BDI-Agent 等，但未涉及 SMT 求解器 [自动化渗透测试技术研究综述:p0012:s0002]。此外，文献中提到的渗透路径规划方法主要依赖于规划算法和智能模型，而非 SMT 求解器 [自动化渗透测试技术研究综述:p0009:s0002]。因此，根据当前检索内容无法回答是否使用 SMT 求解器 [自动化渗透测试技术研究综述:p0012:s00…
- citations：['自动化渗透测试技术研究综述:p0012:s0002', '自动化渗透测试技术研究综述:p0009:s0002', '自动化渗透测试技术研究综述:p0012:s0004']
- retrieval top-5：

### q057

- query：这些文献中渗透测试智能体在真实企业内网执行单次任务的平均耗时（以小时计）是多少？
- expected paper：None
- expected section：N/A
- gold：[]
- flags：negative_with_citation, negative_no_abstention
- answer：一种基于多智能体架构的自动化渗透测试系统在真实企业内网环境中执行单次任务的平均耗时为27小时 [一种基于多智能体架构的自动化渗透测试系统:p0009:s0006]。
- citations：['一种基于多智能体架构的自动化渗透测试系统:p0009:s0006']
- retrieval top-5：

### q058

- query：该文是否给出 HGAT-LLM 在 DoH 等加密 DNS 流量场景下的检测准确率？
- expected paper：融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪
- expected section：N/A（该文未涉及）
- gold：[]
- flags：negative_with_citation, negative_abstained_soft
- answer：根据提供的检索片段，该文没有明确给出 HGAT-LLM 在 DoH 等加密 DNS 流量场景下的检测准确率。[融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0007:s0002] 中提到的是 HGAT-LLM 在恶意域名检测中的准确率，但未提及 DoH 等加密 DNS 流量场景。因此，根据当前检索内容无法回答。
- citations：['融合异构图网络与大语言模型推理的恶意域名检测方法_王闪闪:p0007:s0002']
- retrieval top-5：

### q059

- query：知识图谱自动更新实验是否给出了图谱更新的平均时延（秒）？
- expected paper：基于本体的网络安全知识图谱构建方法
- expected section：N/A（该文未涉及）
- gold：[]
- flags：negative_with_citation, negative_abstained_soft
- answer：根据提供的检索片段，知识图谱自动更新实验中并未提及图谱更新的平均时延（秒）[基于本体的网络安全知识图谱构建方法:p0014:s0001]。
- citations：['基于本体的网络安全知识图谱构建方法:p0014:s0001']
- retrieval top-5：

### q060

- query：论文是否评估了 PENTESTGPT 在 Windows 域环境中的渗透成功率？
- expected paper：PentestGPT：评估和利用自动化渗透测试的大型语言模型
- expected section：N/A（该文未涉及）
- gold：[]
- flags：negative_with_citation, negative_abstained_soft
- answer：论文中没有直接提到PENTESTGPT在Windows域环境中的渗透成功率。根据提供的检索片段，PENTESTGPT的测试主要集中在HackTheBox和picoMini等平台，涉及多种类型的渗透测试挑战，但并未特别指出Windows域环境的测试情况 [PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0014:s0003]。
- citations：['PentestGPT：评估和利用自动化渗透测试的大型语言模型:p0014:s0003']
- retrieval top-5：

