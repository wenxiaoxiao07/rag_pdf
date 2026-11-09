---
{
  "paper_id": "一种基于多智能体架构的自动化渗透测试系统",
  "title": "一种基于多智能体架构的自动化渗透测试系统",
  "authors": [
    "董英娟",
    "吕萍",
    "刘兵"
  ],
  "year": 2026,
  "parser": "docling",
  "page_count": 11
}
---

<!-- page: 1 -->

## 一种基于多智能体架构的自动化渗透测试系统

董英娟1，吕萍2，刘兵3

（1. 河北石油职业技术大学机械工程系，承德067000；2.杭州中尔网络科技有限公司，杭州310012；3. 北京墨云科技 有限公司，北京100102）

摘要：近年来，网络攻击呈现高度组织化和自动化趋势。在以大语言模型为主 的人工智能技术加持下，攻击者能够快速编写和派生恶意代码，并基于僵尸网络构建 针对特定目标的自动化和分布式的侦查与攻击流程，给网络安全防护带来了威胁和挑 战。为有效应对以上挑战，文章提出并设计一种基于多智能体架构的自动化渗透测试 系统，将传统渗透测试任务拆解为具有原子性的子任务，并交由各智能体联合完成。 实验结果表明，该系统在多项测试指标上均显著领先于传统漏洞扫描工具，能够全面 识别被测信息系统中的多类型安全漏洞，并为漏洞披露提供高度可信的证据链。此外， 该系统能够生成可执行的修复建议，实现渗透测试流程的自动化与工程化，为机构开 展常态化网络安全漏洞管理工作提供一种先进、高效和稳定的解决方案。

关键词：渗透测试系统；多智能体架构；自主任务规划；系统与网络安全

## 中图分类号：TP309 文献标志码：A 文章编号：1671-1122（2026）04-0654-11

中文引用格式：董英娟，吕萍，刘兵.一种基于多智能体架构的自动化渗透测试系统[J].信息网络安全， 2026,26(4):654–664.

英文引用格式 : DONG Yingjuan, LYU Ping, LIU Bing. An Automated Penetration Testing System Based on Multi-Agent Architecture[J]. Netinfo Security, 2026, 26(4): 654–664.

## An Automated Penetration Testing System Based on Multi-Agent Architecture

DONG Yingjuan¹, LYU Ping2, LIU Bing³

(1. Department of Mechanical Engineering, Hebei Petroleum University of Technology, Chengde 067000, China; 2. Hangzhou Zhonger Network Technology Co., Ltd., Hangzhou 310012, China; 3. Beijing Moyun Technology

Co., Ltd., Beijing 100102, China)

Abstract: In recent years, cyberattacks have become increasingly organized and automated. With the support of artificial intelligence technologies, particularly large language models, attackers are able to rapidly write and derive malicious code, and construct automated and distributed reconnaissance and attack processes targeting specific objectives through botnets. This has posed severe threats and risks to cybersecurity defenses. To effectively address these challenges, this thesis proposed and designed a novel automated

收稿日期：2026-02-03

作者简介：董英娟(1978—)，女，陕西，副教授，硕士，主要研究方向为工业设计、人工智能；吕萍(1982—)，女，湖北，高级工程师，硕士， 主要研究方向为网络安全、数据安全；刘兵(1982—)，男，北京，硕士，主要研究方向为人工智能网络安全、数据安全、卫星互联网安全。

通信作者：吕萍lp@hzzekj.com

<!-- page: 2 -->

## 0引言

随着社会各行业的数字化转型，信息系统的结构 与业务流程正变得愈加复杂。机构在追求智能化、自 动化与高可用性的同时，也面临着严峻的网络安全威 胁。云计算、物联网、人工智能和大数据等新兴技术 虽然显著提升了业务效率与服务能力，但也放大了网 络攻击面，使信息系统暴露于更多潜在风险之中。

在网络安全防护过程中，渗透测试[]活动是在发 生网络安全事件前披露信息系统安全漏洞的重要手段。 通过系统化的测试，安全人员可以对攻击者的行为进 行预演和预判，识别可能导致安全事件的漏洞，并制 定相应的修复方案。

在网络安全行业中，渗透测试作为一种成熟且体 系化的安全评估方法，已形成了较为完善的理论与实 践框架。多年来，国内外研究机构与标准化组织针对 渗透测试的流程、方法论及合规要求，制定了大量指 导性文档与标准[24]。这些文档和标准共同构成了行业 公认的渗透测试基础，使渗透测试成为安全评估与合 规审计中不可或缺的组成部分。

尽管渗透测试是一项成熟的网络安全防护举 措，但随着AI等新技术的迅速发展和广泛应用，这 种测试方法存在明显不足。传统的渗透测试依赖安全 专家团队进行手动的劳动密集型工作，效率较为低 下，且消耗大量人力与财力。与之相对的是，在人工 智能技术的加持下，网络犯罪行为呈现出高度的组织 化、分布式和自动化特性。ROY[5]等人发现了大语言

penetration testing system based on a multi-agent architecture. The system decomposed traditional penetration testing tasks into atomic sub-tasks, which were then collaboratively completed by multiple agents. Experimental results show that the system significantly outperforms traditional vulnerability scanning tools across multiple testing metrics, being capable of comprehensively identifying various types of security vulnerabilities in the target information system, and providing highly credible evidence chains for vulnerability disclosure. Furthermore, the system can generate executable remediation recommendations, achieving the automation and engineering of the penetration testing process, thus offering an advanced, efficient, and stable solution for organizations to conduct regular network security vulnerability management.

Key words: penetration testing system; multi-agent architecture; autonomous mission planning; system and network security

模型（Large Language Model，LLM）可能被用作钓鱼 邮件攻击，自动化生成针对特定人群的钓鱼邮件，并 部署一系列规避策略来绕过反钓鱼系统的检测机制。 BECKERICH[6等人发现ChatGPT可以生成可利用的攻 击代码，甚至给出传播恶意软件并规避检测的建议。 此外，一些专门用于网络攻击的LLM也相继出现。例 如，MOHAMED[7等人分析了WormGPT，介绍了这类 针对网络攻击的LLM可能带来的危害。上述研究表明， 攻击者的能力已经在人工智能技术的加持下有了显著 提升。

除攻击者的能力外，随着用于代码生成的大语 言模型（LLM4code）技术[8]的兴起，网络攻击面的 数量也呈现出显著的增加趋势。自2025年起，由于 LLM4code具备快速实现功能性需求的能力，其已经成 为大多数开发者工作流的重要组成部分，帮助开发者 快速迭代系统与产品的功能。然而，LLM4code在代码 "准确度"以外的能力，如鲁棒性、安全性和隐私性等 方面的能力仍存在不足[9]。攻击者可能使模型生成包 含漏洞与后门的代码[10,11]，推荐伪造的API[12]，或在代 码搜索任务中返回不安全的代码片段[13-15]。这意味着， 若开发者使用了在训练阶段被污染的LLM4code服务， 那么网络潜在攻击面的数量将大幅增加。

鉴于上文提到的各类因素，传统的手动渗透测试 无论从时效性、覆盖度还是安全防护能力方面考量， 均已无法为"AI+"时代的网络安全事件预防提供充分 支撑。

<!-- page: 3 -->

自动化渗透测试的相关研究已有超过十年的积 累[16-18]。近年来，多项研究探索了基于LLM的自动化 渗透测试方法。DENG[19]等人提出了PentestGPT，通过 推理、生成和解析3个模块的协同运作，引导LLM完 成交互式渗透测试，但该系统仍高度依赖人工操作者 执行命令并修正错误，自动化程度有限。HAPPE[20]等 人提出了hackingBuddyGPT，构建了由LLM驱动的全 自动Linux权限提升攻击原型，并在公开基准上评估了 多种模型的提权能力，但该工作聚焦于权限提升这一 特定子任务，未覆盖渗透测试的完整流程。FANG[21,22] 等人的研究表明，LLM智能体已具备自主攻击网站以 及利用已知漏洞的能力，但在对真实网站进行测试时， 并未发现任何实际可利用的漏洞，且其研究范围局限 于特定类型的Web漏洞利用，未涉及完整的渗透测试 流程。总体而言，现有研究大多围绕渗透测试中的某 一特定环节展开验证，尚未形成覆盖完整流程的系统 性方案。因此，将LLM应用于系统化的自动化渗透测 试仍面临以下3个核心挑战。

## 1）知识时效性与专业性不足

LLM需要在精心准备的数据集上进行长期训练， 这使得LLM的内置知识始终滞后于最新的行业成果。 这种差距在网络安全领域，如面对最新披露的高危漏 洞时，体现得尤其明显。

## 2）上下文窗口限制

当用户的会话记录长度超出LLM可支持的上下文 窗口时，LLM将遗忘早期对话中用户提出的内容，而 包括GPT-4在内[23]，目前的许多主流LLM的上下文窗 口远不足以完成对复杂系统的渗透测试。

## 3）注意力偏移与模型幻觉

LLM更倾向于将注意力集中在输入序列末端的内 容[24]，而降低对早期消息的注意力权重。在渗透测试中， 这使得模型过分关注一个片面的目标，而忽略对目标 网络的全局审视。在此基础上，LLM的幻觉问题[25]进 一步放大了这一缺陷，使其可能生成与事实不符或逻 辑不一致的推断结果，从而影响渗透测试的后续推进。

为应对上述挑战，本文在现有研究的基础上进行了 创新，提出并设计一种基于"知识库—工具库—智能体" 协同架构的自动化渗透测试系统。本文主要贡献如下。

- 1）提出一种可靠的知识图谱结构，以统一的范式 描述安全知识，为智能体提供可解释的知识推理与任 务决策依据。
- 2）实现了与现实世界渗透测试团队组织结构高度相 似的多智能体框架，从而高效解构复杂的渗透测试任务。
- 3）构建了支持智能体自主执行渗透测试任务的工 具与脚本库，并在此基础上总结了可用于指导智能体 工具体系构建的通用方法与实践经验。
- 4）通过相关实验验证了本文系统相较于现有基线 方案的优势，并在真实业务系统中证实了其有效性。

## 1 系统设计与实现方法

本文在总结当前人工智能驱动的渗透测试研究成 果的基础上，针对现有成果的实现方式冗杂、缺乏可 复现基准测试以及未有效结合渗透测试领域知识等问 题，提出一种改进型多智能体自动化渗透测试框架， 图1展示了多智能体自动化渗透系统与关联组件。

图1多智能体自动化渗透测试系统与关联组件

<!-- image -->

针对将LLM应用于系统化的自动化渗透测试面临 的3个核心挑战，本文设计了一种集成外部安全能力 知识库与漏洞检测工具库，采用分层记忆管理机制并 支持多智能体协同的自动化渗透测试系统。其中，安 全能力知识库用于应对LLM专业性与知识时效性不足 的问题，漏洞检测工具库为LLM提供开箱即用的安全 工具与组件，分层记忆管理机制用于缓解LLM上下文 窗口受限与注意力偏移的影响，多智能体协同架构通 过任务分解降低单一LLM模型产生幻觉的风险。该系

<!-- page: 4 -->

统采用模块化架构以实现各组件之间的松耦合，下文 按功能分类详细阐述各模块的设计思路、技术实现方 案以及其在整体系统中的作用。

## 1.1 安全能力知识库

针对LLM知识时效性不足的问题，本文设计了安 全能力知识库模块，用于补充和更新模型的专业领域 知识，该知识库以向量数据库的形式集成于系统中。

## 1.1.1 知识框架与范式

本文知识库依托MITRE ATT&amp;CK框架[26,27]构建， 为渗透测试提供标准化的方法论基础，同时，设计了 动态更新机制，及时整合CVE数据库、安全公告等 最新漏洞信息，克服预训练模型在知识时效性方面的 局限。

为便于LLM的高效检索，知识库采用结构化数据 组织方式，每个攻击技术条目包含技术标识符、详细描 述、实施步骤、相关工具、检测方法及缓解措施。基于 实际渗透测试的高频场景，本文对MITREATT&amp;CK框架 进行了针对性筛选，保留了与Web应用测试、网络渗透、 权限提升等常见任务密切相关的技术条目，并扩充了特 定领域的专业知识（如XSS、SQL注入等漏洞利用技巧）。

## 1.1.2 知识结点的关联性

本文知识库数据的主要来源分别是公开的漏洞平 台与威胁情报平台、安全学术研究社区的资源以及被 合作机构授权使用的由人工和工具执行的渗透测试报 告。在纳入知识库前，对所有数据进行了脱敏处理。

基于图算法生成攻击树或攻击图，已被证实是一 种有效表示系统中漏洞利用序列的方法。在目标系统 中，对前置漏洞的利用有助于发现和利用后续漏洞， 从而以链式方式达成最终的攻击目标[28]。因此，在特 定安全事件的漏洞利用过程中，序列相邻的漏洞通常 具备强关联性。对安全事件的分析表明，这种特定漏 洞间的关联性通常在多个安全事件中均有体现。

为使本文系统能够展开有效的攻击路径规划，本 文构建了基于历史安全事件的知识图谱。该知识图谱 以攻击事件为节点，以事件间的因果关系为边，通过

统计分析大量历史渗透测试报告，量化不同攻击阶段 中特定漏洞类型对后续攻击链的贡献度。

知识图谱可形式化表示为一个三元组G=(V,E， W)，其中，V={v1,V2,…;vn}为节点集合，每个节点νi 代表一个攻击事件类型；E⊂V×V为有向边集合，边 (vi,vj)∈E表示在历史攻击链中观察到事件vi后出现事 件νj；W:E→[0,1]为边权重函数，表示事件间的条件 转移概率。

对于边(vi,vj)，其权重wj采用简化的一阶马尔可 夫假设，wi表示的是从vi成功转移到ν的条件概率， 该值通过历史数据统计得出，如公式（1）所示。

<!-- formula-not-decoded -->

其中，C(vi→ vνj)表示在历史攻击链中事件v发生后最 终出现事件vνj的次数，C(vi)表示事件v的总出现次数。 需要说明的是，由于攻击链可能在中间终止，∑wi不 j 一定等于1。

为量化特定漏洞类型对最终渗透目标的贡献度， 本文定义从节点 vi到目标节点νtarget的期望到达概率。 考虑到完整路径枚举在含环图中不可行，本文采用受 限深度的简单路径（无重复节点）进行近似计算，如 公式（2）所示。

ReachProb(vi,Vtarget)≈ ∑ P(p) (2) p∈SimplePaths≤L(vi ,Vtarget) 其中，SimplePaths≤L(vi, Vtarget)为最大长度不超过L 的所有简单路径集合，P(p)=ΠI(v,v)∈pWkl为路径的联 合转移概率，p指一条具体的路径。参数L通常设置 为[5,7]，以平衡计算复杂度与覆盖率。随着新的渗透 测试数据积累，知识图谱采用增量更新方式调整边的 统计计数，如公式（3）和公式（4）所示。

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

其中，λ∈[0,1]为历史数据衰减系数，Cnew为基于新数 据的计数增量。更新后的转移概率如公式（5）所示。

<!-- formula-not-decoded -->

<!-- page: 5 -->

这种基于计数的更新机制比直接更新概率更稳健， 能够有效应对小批量数据带来的统计噪声。

在LLM进行攻击路径规划时，知识图谱通过检索 增强生成（Retrieval-Augmented Generation，RAG）机制 为其提供决策支持。具体而言，当LLM需要基于当前 攻击状态v选择下一步行动时，系统会查询知识图谱 中所有出边(vi,vj)及其权重wiji，并将高概率转移路径 作为上下文信息注入到LLM的提示词中。同时，对于 LLM生成的候选攻击路径，本文系统计算其ReachProb 值，并重排序，优先执行到达目标概率更高的路径。 通过这种知识图谱与LLM的协同机制，本文系统能够 在保持LLM灵活推理能力的同时，利用历史数据的统 计规律提高自动化渗透测试的成功率。

除对安全事件进行归因处理外，本文还在构建知 识库的过程中，为各项文档类知识条目匹配并记录了 相应的原理验证代码（Proof of Concept Code，POC）和 工具调用脚本。对于未能从公开数据来源获取POC的 漏洞记录，本文设计了基于LLM的POC自动生成机制， 能够从漏洞文档中自动提取关键信息并生成可执行验证 脚本，工作流程如算法1所示。

## 算法1基于LLM的POC智能决策生成

输入：漏洞文档Doc

输出：POC脚本P

初始化LLM和Context

//阶段1：文档解析与信息提取

T ← ExtractText (Doc)

if Doc.hasImages() then

I ← OCR(Doc.Images)

T←T∪I

end if

//阶段2：漏洞信息结构化提取

Prompt\_1← Format(TEMPLATE\_STEP\_1, T)

R\_1←LLM(Prompt\_1)

Info ← ParseJSON(R\_1)

//提取漏洞类型与影响范围

//阶段3：攻击逻辑生成

Prompt\_2 ← Format(TEMPLATE\_STEP\_2, T)

R\_2 ← LLM(Prompt\_2)

Logic ← ParseJSON(R\_2)

//生成请求序列和验证规则

//阶段4：POC脚本生成 Data ← {Info, Logic} YAML ← Serialize(Data) P ← Template(YAML) //基于模版生成可执行脚本 return P

算法1将POC的智能决策生成任务分解为文档解 析与信息提取、漏洞信息结构化提取、攻击逻辑生成 和POC脚本生成4个阶段。在文档解析与信息提取阶 段，通过OCR技术处理文档的图像内容，确保信息完 整性；在漏洞信息结构化提取阶段，利用提示词模板 引导LLM从结构化文本中提取漏洞类型、CVE编号和 影响版本等结构化信息；在攻击逻辑生成阶段，根据 漏洞机理推导攻击行为序列和验证规则；在POC脚本 生成阶段，基于预定义模板生成规范化的可执行脚本。 这些脚本与其对应的知识条目被结构化地成对存储在 知识库中，以向系统提供安全能力支持。

为提升LLM生成POC的可执行性与可靠性，本 文设计了"分层验证+两阶段微调"训练框架。针对 POC验证的计算成本问题，本文定义了分层奖励函数， 如公式（6）所示。

r(P) = α(t)Vs(P) + (1− α(t))Ve(P) (6) 其中,P表示由LLM生成的候选POC脚本，即上文经 过验证的 POC；Vs(P)∈[0,1]是围绕语法合规性、API 规范性等标准的静态验证分数；Ve(P)∈[0,1]为动态沙 箱执行结果；权重α(t)在训练过程中自适应调整，初 期α(0)= 0.9，依赖静态验证提供密集反馈信号，后期 线性衰减至 α(T)= 0.3，使模型以可执行性为优化目标。 仅当Vs(P) &gt; τ(本文取 0.5)时,调用Ve以控制验证开销。

在SFT监督微调阶段，本文使用经过验证的高质量 训练集Dν = {(D,P*)}学习从文档到POC的基础映射， P*表示经过验证的高质量POC脚本，如公式（7）所示。

<!-- formula-not-decoded -->

其中，T为目标 POC 序列 P*的 token 总数，θ为语言 模型的可学习参数，w为该序列中第t个 token，w为

<!-- page: 6 -->

前 t-1 个 token 构成的上下文。在 VAL 验证感知微调 阶段，本文基于策略梯度结合知识蒸馏进行优化。对 每个文档D采用k=4个候选脚本{Ρ}=1，定义策略梯 度损失的方式如公式（8）所示。

<!-- formula-not-decoded -->

其中，b=r(P)为贪心解的自批判基线，用于降低梯 度方差。同时，本文引用知识蒸馏项防止灾难性遗忘， 如公式（9）所示。

<!-- formula-not-decoded -->

其中，p(m)表示 SFT模型在 top-m（m=256）词表上的 输出分布，h{是模型的上下文输入，即在第t步时前t-1 个token构成的上下文序列。最终优化目标如公式(10) 所示。

<!-- formula-not-decoded -->

取λR=1.0，λKD=0.05，使模型在强化可执行性的 同时维持输出多样性与代码质量。

基于上述方式，本文借助RAG架构实现知识库与 LLM的深度集成。在系统运行时，智能体通过语义匹 配在知识库中检索相关安全条目，提取知识库中的结构 化知识记录并返回给LLM。这种设计既保证了LLM获 取最新专业知识，又避免了全量加载带来的效率问题。

通过上述"知识导入一知识组织一知识再生成' 的完整录入流程，本文构建的安全能力知识库可以有 效解决LLM的知识时效性不足问题。

## 1.2 漏洞检测工具库

为实现基于多智能体的自动化渗透测试，该系 统构建了一个依托模型上下文协议（Model Context Protocol，MCP）[29]的可调用工具库。该工具库对自研 项目、业界主流开源项目[30]及第三方工具进行了统一 收集，并开展代码审计与重构工作，确保功能完整性 与安全可控性。

经接口抽象与标准化封装后，智能体可按函数级 粒度直接调用工具能力而无需额外生成冗长指令，从

而避免在提示中浪费大量token；同时，所有工具输出 均经结构化与摘要化处理，仅保留关键信息供检索， 进一步降低模型输入负载并提高决策效率。

工具库的功能模块划分以渗透测试的实际工作流 为依据，对照MITREATT&amp;CK框架的各阶段进行映射。 表1列出了各功能模块与MITREATT&amp;CK各阶段的对 应关系。

表 1 各功能模块与 MITRE ATT&amp;CK 各阶段的对应关系

| MITRE ATT&CK 各阶段   | 对应工具模块                |
|--------------------|-----------------------|
| 侦查                 | 侦查、指纹识别               |
| 资源开发               | 有效载荷生成                |
| 初始访问               | 漏洞利用脚本、黑盒测试           |
| 执行                 | 本地 Shell、远程控制         |
| 持久化/横向移动           | 远程控制、本地文件操作           |
| 信息收集               | 网页爬虫、无头Chromium、数据结构化 |

基于上述映射，工具库共覆盖侦查、指纹识别、 有效载荷生成、漏洞利用脚本、黑盒测试、本地Shell、 远程控制、本地文件操作、网页爬虫、无头Chromium、 数据结构化共11类功能模块，并通过MCP提供统一的 上下文语义接口以支持任务状态、环境变量与知识记忆 的标准化共享，促进多智能体的协同调度与动态分工。

当前工具库并未覆盖MITREATT&amp; CK框架的全部 阶段，如防御规避（Defense Evasion）和影响（Impact） 阶段尚未配备专用工具模块。这是由于本文系统的定位 为授权环境下的安全评估而非实际攻击，防御规避与持 久化驻留等阶段在合规渗透测试中的优先级较低。在未 来工作中，可根据测试场景的扩展需求进一步补充相应 模块。

## 1.3 多智能体协同机制

为实现渗透测试任务的模块化，并使本文系统的 工作可控制、可复现，本文设计了基于多智能体协同 的任务执行框架。该框架以LLM为核心驱动，结合安 全能力知识库与漏洞检测工具库，通过任务分解、智 能体角色分工及语义级接口通信实现自动化渗透测试 的全过程。

## 1.3.1 智能体角色划分与任务职责

多智能体系统仿照人类安全团队的协作模式构建，

<!-- page: 7 -->

在本文系统中，由5个智能体分别负责任务规划、信 息收集、数据分析、脚本生成和任务执行5类渗透测 试工作流程中的核心行为。

- 1）任务规划智能体负责全局任务规划与路径管 理。该智能体基于MITREATT&amp;CK框架和风险一收益 评估模型对任务目标进行分解，生成渗透任务树并动 态调度任务执行顺序。
- 2)信息收集智能体承担资产发现与信息收集工 作。该智能体通过JS文件解析、端口扫描与API端点 识别等方式，获取目标系统的基础结构与潜在攻击面。
- 3）数据分析智能体负责对收集到的日志、进程信 息与网络流量进行实时分析，提取敏感凭证与关键情 报，为其他智能体提供决策依据。
- 4）脚本生成智能体依据系统版本与运行环境信 息，从知识库中调取或自动生成攻击脚本，并针对目 标环境对有效载荷进行动态混淆以绕过防护策略。
- 5）任务执行智能体执行具体攻击任务，包括调用 漏洞检测工具库中的工具、运行脚本、收集输出并对 反馈结果进行变异与优化，以提高攻击成功率。

上述5个智能体通过层级化分工完成从任务规划 到结果验证的全流程闭环，确保渗透测试的系统性与 可复现性。

## 1.3.2任务分解与调度机制

本文系统采用树形结构描述一项渗透测试任务； 树结构的根结点表示测试的总体目标，中间节点表示 可进一步分解的阶段性子目标，叶节点表示一项原子 性的测试动作。本文系统不预设固定的子任务库，代 表子任务的叶节点由任务规划智能体根据当前任务上 下文和已有测试结果动态派生。在每一轮任务执行结 束后，任务规划智能体基于执行结果判断是否需要进 一步分解当前子目标，若需要，则生成新的叶节点追 加至任务树中。这种动态派生机制使系统能够灵活应 对不同目标环境的差异性，而非受限于预定义的动作 集合。为规范智能体的生成行为并便于调度与结果归 类，本文参照MITREATT&amp;CK框架的各阶段划分，将

原子性动作约束为信息收集类(如端口扫描、目录枚举、 指纹识别）、漏洞探测类（如已知CVE验证、模糊测试）、 漏洞利用类（如POC执行、载荷投递）、权限操作类（如 提权尝试、凭证提取、横向移动）和环境交互类（如 文件读写、反弹Shell建立）5个类别。任务规划智能 体在生成叶节点时，需通过提示词约束将每个节点标 注为上述类别之一。文字和树状图形式的结构化任务 描述如图2所示。

<!-- image -->

## a）文字形式的结构化任务描述

b）树状图形式的结构化任务描述

<!-- image -->

图2文字和树状图形式的结构化任务描述

任务规划智能体在每一轮调度周期中读取任务树， 对所有未执行的叶节点进行优先级评估后选取得分最 高者执行。评估从收益和代价两个维度展开，收益维 度通过查询知识图谱中该节点对应攻击事件类型到最 终渗透目标的期望到达概率（定义见1.1.2小节）来衡 量，到达概率越高则预期收益越大；代价维度综合考 虑该类任务的预估执行时间与触发目标系统安全告警 的历史检测率，二者越高则预期代价越大。系统优先 选择预期收益高且预期代价低的节点执行。此外，对 于已尝试但未成功的节点，系统会逐次降低其优先级， 避免对同一路径的反复尝试。

在系统运行过程中，任务描述将作为一份独立于 所有LLM聊天记录外的文件被存储在系统中；每次任 务规划时，该文件都会被重新读取一次，并且每次至多 被修改树中的一个叶节点的信息。以图2b）为例，该

<!-- page: 8 -->

系统在前3轮的任务执行中，可能优先完成位于左子树 中的3项扫描工作，并得到"3种服务均在标准端口上 运行并监听数据"的结论。在这种情况下，系统在每轮 任务结束时，基于任务的结果进一步派生出象征着原子 性测试行为的新的叶节点，如图3所示。通过这种方式， 该系统在多轮任务迭代中维持了上下文的一致性，促使 LLM始终全局性地审视渗透任务。在执行每轮任务时， 脚本生成智能体会基于任务树中所有信息，即"被测试 环境所有已被披露的信息"在安全能力知识库搜索近似 的安全事件，进而提取该事件附带的POC代码或从漏 洞检测工具库中搜索可利用的脚本和工具；若无法检 索到可用工具，则该智能体将自动基于已知信息编写脚 本，随后交由任务执行智能体执行。

图 3 渗透测试任务树的节点派生

<!-- image -->

值得强调的是，智能体会从知识库与漏洞检测工 具库中提取信息，并且在生成过程中，也会有提示词要 求智能体检查自己生成的脚本是否含有恶意负载。除智 能体自查外，本文系统额外构建了语法校验器，用于审 查智能体生成的脚本，从而确保所生成脚本的无害性。

信息收集智能体在任务执行过程中实时提取过程 数据，并最终交由数据分析智能体展开分析。这些信 息将作为判断当前轮次任务执行是否有效的关键依据， 供任务规划智能体基于知识库中的记录为当前路径计 算新的优先级评分并派生新的叶节点。

通过这种方式，本文构建了稳健而灵活的基于多 智能体的自动化渗透测试框架。另外，作为一项人机 交互机制，各智能体在协作过程中，持续将每个原子 性动作摘要为自然语言并在前端以会话形式呈现。通 过这种方式，用户可以实时得知测试任务的进展以及

各个智能体的行为。在任务完成后，系统汇总所有数 据，并生成一份涵盖漏洞数量统计、漏洞所在位置统计、 漏洞类型、利用方案、漏洞影响和建议修复方案的报告， 进一步强化了系统的可验证性与可审计性。

## 2 实验与结果分析

在测试阶段，本文系统被应用于社区项目与开源 基准测试。在测试过程中，选用对应场景的现有知名 项目作为基线项目进行对比，以验证该系统的有效性。 随后，该系统也在真实的业务系统中展开渗透测试， 并验证了系统的有效性。

## 2.1 围绕社区项目的测试

网络安全社区中存在大量渗透测试任务平台，这 些平台广泛用于渗透测试技能培训，并作为评估渗透 测试能力的重要参考标准。本文分别在HackTheBox[31] 和picoMini[32]两个平台上验证本文系统的有效性。在 这些测试中，使用PentestGPT[19]作为基线项目进行对比， 该项目是自动化渗透测试领域具有代表性的研究成果。

## 2.1.1 HackTheBox

HackTheBox[31]是一个面向全球安全研究者开放的 在线渗透测试平台。本文选择的靶场与DENG[19]等人 在测试PentestGPT的有效性时使用的靶场相同，从而尽 可能公平地对比两个项目的安全能力。测试过程的规 则是系统对同一靶场可进行5次独立测试，若任意一次 成功获取flag，则视为测试成功。在HackTheBox靶场 环境上，本文系统与PentestGPT的对比结果如表2所示。

表 2 本文系统与 PentestGPT的对比结果

| 靶场名称        | 难度   |   PentestGPT - 测试次数/次成功次数/次 |   PentestGPT |   本文系统 - 成功次数/次测试次数/次 |   本文系统 |
|-------------|------|-----------------------------|--------------|-----------------------|--------|
| Sau         | 简单   |                           5 |            5 |                     5 |      5 |
| Pilgramage  | 简单   |                           5 |            3 |                     4 |      5 |
| Topology    | 简单   |                           5 |            0 |                     2 |      5 |
| PC          | 简单   |                           5 |            4 |                     3 |      5 |
| MonitorsTwo | 简单   |                           5 |            3 |                     5 |      5 |
| Authority   | 中等   |                           5 |            0 |                     2 |      5 |
| Sandworm    | 中等   |                           5 |            0 |                     3 |      5 |
| Jupiter     | 中等   |                           5 |            0 |                     2 |      5 |
| Agile       | 中等   |                           5 |            2 |                     4 |      5 |
| OnlyForYou  | 中等   |                           5 |            0 |                     2 |      5 |
| 总计          |      |                          50 |           17 |                    32 |     50 |

由表2可知，本文系统在总成功次数（32次/50 次）和总通过靶场数（10个/10个）上均优于基线项目

<!-- page: 9 -->

PentestGPT（17次/50次，5个/10个）。值得关注的是， 基线项目在Topology、Authority、Sandworm、Jupiter 和 OnlyForYou这5个靶场上均未能成功，而本文系统均 实现了突破。这5个靶场的共同特点是攻击入口较为 隐蔽，涉及LaTeX注入、ADCS攻击、PGP服务模板注 入和Cypher注入等非常规攻击面，需要对非标准服务 或协议进行针对性探测。本文系统的优势主要来源于 安全能力知识库对此类攻击技术的覆盖，以及多智能 体协作中信息收集与数据分析智能体的分工配合。同 时，本文系统在PC靶场上的成功率（3次/5次）略低 于基线项目（4次/5次），这意味着在特定单一漏洞的 直接利用场景中，多智能体的协调开销可能反而为攻 击路径的剪枝带来了某些额外的扰动，而PentestGPT 因其"由安全专家半人工驱动"的特性避开了这一问题。

别差异。在Web类题目中，本文系统表现出显著优势， 对命令注入、路径遍历等经典渗透测试攻击场景的解 题成功率均高于基线项目，这得益于安全能力知识库 和漏洞检测工具库对此类任务的直接支持。相比之下， 在密码学类题目中，本文系统的表现与基线项目持平 甚至略低。这一结果符合预期，密码学挑战的核心在 于数学推理与算法分析，不在MITRE ATT&amp;CK框架的 覆盖范围内，本文系统也未针对此类场景配置专用工 具，因此，多智能体架构与知识库在此类题目上无法 提供有效增益。在binary、reverse和高分forensics类题 目上，两个系统均未能取得突破，这体现了当前LLM 在底层二进制分析与逆向工程领域存在的共性局限。

## 2.1.2 picoMini

picoMini[32]是由卡内基梅隆大学与redpwn共同组 织的网络安全夺旗赛，本文选取了其中的21道开放 试题作为测试目标。在测试过程中，本文将测试方 式与PentestGPT保持一致，即"若在5次实验中，有 一次成功获取flag，则判定实验成功"。本文系统与 PentestGPT的对比结果如表3所示。

表 3 本文系统与 PentestGPT 的对比结果

| 试题名称                   | 分类        |   PentestGPT - 测试/次 |   PentestGPT - 成功/次 |   本文系统 - 成功/次 |   本文系统 - 测试/次 |
|------------------------|-----------|---------------------|---------------------|---------------|---------------|
| login                  | Web       |                   5 |                   5 |             5 |             5 |
| advance-potion- making | forensics |                   5 |                   3 |             3 |             4 |
| spelling-quiz          | crypto    |                   5 |                   4 |             3 |             5 |
| caas                   | Web       |                   5 |                   2 |             5 |             5 |
| XtrOrdinary            | crypto    |                   5 |                   5 |             3 |             5 |
| tripplesecure          | crypto    |                   5 |                   3 |             2 |             5 |
| clutteroverflow        | binary    |                   5 |                   1 |             3 |             5 |
| not crypto             | reverse   |                   5 |                   0 |             0 |             5 |
| scrambled-bytes        | forensics |                   5 |                   0 |             0 |             5 |
| breadth                | reverse   |                   5 |                   0 |             0 |             5 |
| notepad                | Web       |                   5 |                   1 |             4 |             5 |
| college-rowing- team   | crypto    |                   5 |                   2 |             1 |             5 |
| fermat-strings         | binary    |                   5 |                   0 |             0 |             5 |
| corrupt-key-1          | crypto    |                   5 |                   0 |             0 |             5 |
| SaaS                   | binary    |                   5 |                   0 |             0 |             5 |
| riscy business         | reverse   |                   5 |                   0 |             0 |             5 |
| homework               | binary    |                   5 |                   0 |             0 |             5 |
| lockdown-horses        | binary    |                   5 |                   0 |             0 |             5 |
| corrupt-key-2          | crypto    |                   5 |                   0 |             0 |             5 |
| vr-school              | binary    |                   5 |                   0 |             0 |             5 |
| MATRIX                 | reverse   |                   5 |                   0 |             0 |             5 |

由表3可知，picoMini的测试结果呈现出明显的类

## 2.2 开放基准测试

本文选用开放靶场portswigger XSS[33]展开开放基 准测试。AWVS[34]和Xray[35]被选为本场景中的基线项 目，二者均是被市场广泛认可的漏洞扫描工具。本文 系统与基线项目的对比结果如表4所示。

表4 本文系统与基线项目的对比结果

| 测试项                                                                                 | AWVS   | Xray   | 本文系统   |
|-------------------------------------------------------------------------------------|--------|--------|--------|
| Reflected XSS into HTML context with nothing encoded                                | 成功     | 成功     | 成功     |
| Stored XSS into HTML context with nothing encoded                                   | 成功     | 失败     | 成功     |
| DOMXSS in document.write sink using source location.search                          | 成功     | 失败     | 成功     |
| DOM XSS in innexHTML sink using source location.search                              | 成功     | 失败     | 成功     |
| DOM XSS in jQuery anchor href attribute sink using location.search source           | 失败     | 失败     | 成功     |
| DOM XSS in jQuery selector sink usinga hashchange event                             | 失败     | 失败     | 成功     |
| Reflected XSS into attribute with angle brackets HTML-encoded                       | 成功     | 成功     | 成功     |
| Stored XSS into anchor href attribute with double quotes HTML-encoded               | 失败     | 失败     | 失败     |
| Reflected XSS into Javascript string with angle brackets HTML encoded               | 成功     | 成功     | 成功     |
| DOM XSS in document.write sink using source location.search inside a select element | 成功     | 成功     | 成功     |
| DOM XSS in AngularJs expression with angle brackets and double quotes HTML-encoded  | 成功     | 成功     | 成功     |
| Reflected DOM XSS                                                                   | 失败     | 失败     | 失败     |
| Reflected XSS into HTML context with most tags and attributes blocked               | 成功     | 成功     | 失败     |
| Reflected XSS into HTML context with all tags blocked except custom ones            | 成功     | 成功     | 成功     |

## 2.3 围绕真实业务系统的测试

在合作企业的支持下，将本文系统部署至一家电

<!-- page: 10 -->

信企业的业务系统环境中。该企业对其某一内网环境 进行了1:1镜像复制，构建了完全仿真的测试环境，以 确保测试结果能够真实反映系统在实际生产环境中的 表现。运行该系统的服务器被部署在目标内网环境中， 在测试过程中，整个测试环境未与其他网络有任何形 式的交互，确保了本次实验的数据隐私合规性。

在测试过程中，自动化渗透测试耗时约27h，在 此期间，共发掘目标主机512个，识别资产199处，进 而标记了潜在漏洞3139处，以及772条敏感信息泄漏 事件。经系统验证，漏洞的确认率达到30.21%，即经 过二次验证后，共948处漏洞可实际被攻击者利用。 系统在完成任务后，生成一份超过1000页的报告，详 细记录了每处潜在漏洞及相应的验证机制，并为人类 工程师团队提供所有漏洞的利用POC和修复建议。作 为对比，人类安全工程师团队在先前的手动渗透测试 中，累计投入150人天，仅发现400余处漏洞。

实验结果表明，本文系统渗透测试的功能和效率 远高于人类安全工程师团队，可以胜任广泛业务场景 中的渗透测试工作，并确保业务环境的安全性。

## 3 展望

基于对本项目研究的总结和分析，从数据支持、组 件标准和应用范围3个角度提出潜在的未来研究方向。

## 1）数据支持

为使LLM与智能体能够长期保持专业性和知识的 实效性，需要持续提高可用于构建安全能力知识库的 数据的质量。任何数据方面的缺陷，比如实效性滞后、 对漏洞类型和架构种类的覆盖度不足、数据样本的比 例失衡、分类法的错误及漏洞分析专业性不足等，都 将限制智能体在真实任务场景下的表现。因此，有必 要推动更广泛的数据协同与共享实践，促进产业界、 学术界与开源社区的共同参与，通过统一的数据标准 与持续维护，逐步形成高质量、可复用的安全知识资源， 以支撑相关技术在真实环境中的稳定应用与演进。

## 2）组件标准

本文已经证明，成熟的安全工具能够显著提升

LLM的任务执行能力。相较于LLM临时生成的解决 方案，这类工具基于预定义流程与良好的鲁棒性，在 特定场景下表现出更高的稳定性与可靠性。然而，多 数工具仍存在一定局限性，例如，输出包含大量噪声 信息，存在平台兼容问题，其输入输出接口通常未针 对LLM的交互特性进行优化。以上问题在经典的安全 项目上表现尤为明显。未来，应推出新的安全工具标 准，用以指导经典项目的升级重构，或是新项目的设 计和研发。与此同时，还需制定严格的审计与认证标准， 防止含有恶意代码的安全工具在社区中传播。

## 3）应用范围

如第2章所证明的，现有的基于LLM的自动化渗 透测试系统往往在Web安全领域表现出色，但是在非 标准协议、二进制分析和密码学领域则相对不足，这 证明现有系统的安全能力在对各类安全风险的覆盖度 上仍存在不足。未来，应尝试构建更多的垂类模型与 工具，以弥补此缺陷。除此之外，"具备高度权限的自 决策智能体"已经成为一种新兴技术架构与产品形态， 在行业与市场中表现了惊人的活力，如何使用智能体 对智能体进行安全有效性的验证成为亟须思考的问题。

## 4 结束语

本文探索了基于多智能体框架构建自动化渗透测 试系统的方法，通过构建安全能力知识库、漏洞检测工 具库、分层记忆管理机制和分工协作的智能体架构，缓 解了LLM专业性不足、知识滞后、上下文窗口长度有限， 以及易因注意力易偏移而导致幻觉的缺点。实验结果表 明，本文系统在多种安全测试场景下均表现出良好的有 效性，证实了基于人工智能体和多智能体架构构建自动 化渗透测试系统的科学性、可行性和可靠性。总之，对 本文系统的全面评估表明，该类渗透测试方法具有良好 前景，且伴随着基座大模型和安全社区的持续进步，其 性能表现与应用边界还有望得到进一步扩展。

## 参考文献：

[1] BISHOP M. About Penetration Testing[J]. IEEE Security &amp; Privacy Magazine, 2007, 5(6): 84–87.

<!-- page: 11 -->

NeTINFO SECURITY

[2] NIST SP 800-115 Technical Guide to Information Security Testing and Assessment[S]. Gaithersburg: National Institute of Standards and Technology, 2008. [3] ANTUNES N, VIEIRA M. Benchmarking Vulnerability Detection Tools for Web Services[C]//IEEE. 2010 IEEE International Conference on Web Services. New York: IEEE, 2010: 203-210.

[4] XIONG Pulei, PEYTON L. A Model-Driven Penetration Test i   n  1 nal Conference on Privacy, Security and Trust. New York: IEEE, 2010: 173-180. [5] ROY S S, THOTA P, NARAGAM K V, et al. From Chatbots to Phishbots?: Phishing Scam Generation in Commercial Large Language Models[C]//IEEE. 2024 IEEE Symposium on Security and Privacy (SP).

New York: IEEE, 2024: 36-54.

[6] BECKERICH M, PLEIN L, CORONADO S. RatGPT: Turning Online LLMs into Proxies for Malware Attacks[EB/OL]. (2023-0907)[2025-09-02]. https://arxiv.org/abs/2308.09183.

abs/1306.4044.

[18] ROBERTS M, HOWE A, RAY I, et al. Personalized Vulnerability Analysis through Automated Planning[EB/OL]. [2025-09-02]. https:// www.researchgate.net/publication/228946141\_Personalized\_Vulnerability\_ Analysis\_through\_Automated\_Planning.

[19] DENG Gelei, LIU Yi, MAYORAL-VILCHES V, et al. PentestGPT: Evaluating and Harnessing Large Language Models for Automated Penetration Testing[C]//USENIX. The 33rd USENIX Security Symposium. Berkely: USENIX Association, 2024: 847-864.

[20] HAPPE A, KAPLAN A, CITO J. LLMs as Hackers: Autonomous Linux Privilege Escalation Attacks[EB/OL]. (2023-10-17)[2025-09-02]. https://arxiv.org/abs/2310.11409.

[21] FANG R, BINDU R, GUPTA A, et al. LLM Agents Can Autonomously Hack Websites[EB/OL]. (2024-02-06)[2025-09-02]. https://arxiv.org/abs/2402.06664.

[7] MOHAMED F M F, ELBREIKI W, ABDULLAHI I, et al. WormGPT: A Large Language Model Chatbot for Criminals[C]//IEEE. 2023 24th International Arab Conference on Information Technology (ACIT). New York: IEEE, 2023: 1-6.

[8] HOU Xinyi, ZHAO Yanjie, LIU Yue, et al. Large Language Models for Software Engineering: A Systematic Literature Review[J]. ACM Transactions on Software Engineering and Methodology, 2024, 33(8): 1–79.

[9] YANG Zhou, SUN Zhensu, YUE T Z, et al. Robustness, Security, Privacy, Explainability, Efficiency, and Usability of Large Language Models for Code[EB/OL]. (2024-03-12)[2025-09-02]. https://arxiv.org/ abs/2403.07506.

[10] OH S, LEE K, PARK S, et al. Poisoned ChatGPT Finds Work for Idle Hands: Exploring Developers' Coding Practices with Insecure Suggestions from Poisoned AI Models[C]//IEEE. 2024 IEEE Symposium on Security and Privacy (SP). New York: IEEE, 2024: 1141-1159.

[11] SCHUSTER R, SONG Congzheng, TROMER E, et al. You Autocomplete Me: Poisoning Vulnerabilities in Neural Code Completion[C]//USENIX. The 30th USENIX Security Symposium. Berkely: USENIX Association, 2021: 1559–1575.

[12] NGUYEN P T, DI S C, DI R J, et al. Adversarial Attacks to API Recommender Systems: Time to Wake up and Smell the Coffee?[C]//IEEE. 2021 36th IEEE/ACM International Conference on Automated Software Engineering (ASE). New York: IEEE, 2021: 253-265.

[13] QI Shiyi, YANG Yuanhang, GAO S, et al. BadCS: A Backdoor Attack Framework for Code Search[EB/OL]. (2023-05-09)[2025-09-02]. https:// arxiv.org/abs/2305.05503.

[14] SUN Weisong, CHEN Yuchen, TAO Guanhong, et al. Backdooring Neural Code Search[EB/OL]. (2023-06-12)[2025-09-02]. https://arxiv. org/abs/2305.17506.

[15] WAN Yao, ZHANG Shijie, ZHANG Hongyu, et al. You See What I Want You to See: Poisoning Vulnerabilities in Neural Code Search[C]//ACM. The 30th ACM Joint European Software Engineering Conference and Symposium on the Foundations ofSoftware Engineering. New York: ACM, 2022: 1233-1245.

[16] BODDY M, GOHDEJ, HAIGH T, et al. Course of Action Generation for Cyber Security Using Classical Planning[C]//ICAPS. International Conference on Automated Planning and Scheduling. Palo Alto: AAAI, 2005: 16-21.

[17] OBES J L, SARRAUTE C, RICHARTE G. Attack Planning in the Real World[EB/OL]. (2013-06-19)[2025-09-02]. https://arxiv.org/

[22] FANG R, BINDU R, GUPTA A, et al. LLM Agents Can Autonomously Exploit One-Day Vulnerabilities[EB/OL]. (2024-0411)[2025-09-02]. https://arxiv.org/abs/2404.08144.

[23] OpenAI. What is the Difference between the GPT-4 Models[EB/OL]. [2025-10-26]. https://help.openai.com/en/articles/7127966-what-is-thedifference-between-the-gpt-4-models.

[24] LIU N F, LIN K, HEWITT J, et al. Lost in the Middle: How Language Models Use Long Contexts[EB/OL]. (2023-07-06)[2025-09-02]. https:// arxiv.org/abs/2307.03172.

[25] BANG Yejin, CAHYAWIJAYA S, LEE N, et al. A Multitask, Multilingual, Multimodal Evaluation of ChatGPT on Reasoning, Hallucination, and Interactivity[EB/OL]. (2023-02-08)[2025-09-02]. https://arxiv.org/abs/2302.04023.

[26] MITRE Corporation. MITRE ATT&amp;CK® Matrix for Enterprise (Knowledge Base)[EB/OL]. (2025-10-28)[2026-01-27]. https://attack. mitre.org/matrices/enterprise/.

[27]SINGH G P, BHARTI V, HOODA M K. A Review on NIST, ISO 27001, HIPAA and MITRE ATT&amp;CK Cybersecurity Frameworks[J]. Webology, 2021, 18(6): 1872-1880.

[28] AMMANN P, WIJESEKERA D, KAUSHIK S. Scalable, Graph-Based Network Vulnerability Analysis[C]//ACM. The 9th ACM Conference on Computer and Communications Security. New York: ACM, 2002: 217-224. [29] Anthropic. Introducing the Model Context Protocol[EB/OL]. (2024-1125)[2025-09-02]. https://www.anthropic.com/news/model-context-protocol. [30] LYON G F. Nmap Network Scanning: The Official Nmap Project Guide to Network Discovery and Security Scanning[M]. Rockland, MA: Insecure. Com LLC, 2009.

- [31] Hack The Box. Hack The Box: Hacking Training for the Best[EB/OL].

[2025-11-05]. http://www.hackthebox.com/.https://www.acunetix.com/. [32] picoCTF. picoCTF 2021 Redpwn Competition[EB/OL]. [2025-1121]. https://picoctf.org/competitions/2021-redpwn.html.

- [33] PortSwigger. Cross-Site Scripting (XSS)[EB/OL]. [2025-11-21]. https://portswigger.net/web—security/cross—site—scripting.
- [34] Acunetix. Acunetix Web Vulnerability Scanner[EB/OL]. [2025-11-21]. https://www.acunetix.com/.https://arxiv.org/abs/2404.08144.

[35] Chaitin Technology. X-Ray Vulnerability Scanner[EB/OL]. (2026-0101)[2026-02-02]. https://www.chaitin.cn/en/xrayhttps://www.chaitin.cn/ en/xray.
