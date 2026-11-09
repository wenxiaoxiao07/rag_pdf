---
{
  "paper_id": "多智能体系统安全防护技术研究综述",
  "title": "多智能体系统安全防护技术研究综述",
  "authors": [
    "汪正阳",
    "刘晓露",
    "沈卓炜",
    "韦梦立"
  ],
  "year": 2025,
  "venue": "信息网络安全",
  "parser": "docling",
  "page_count": 15
}
---

<!-- page: 1 -->

## 智能体系统安全防护技术研究综述

汪正阳1，刘晓露1，沈卓炜2，韦梦立1 (1. 东南大学数学学院，南京211189；2. 东南大学网络空间安全学院，南京211189)

摘要：文章聚焦于多智能体系统的安全防护技术，从系统面临的威胁视角展开 全面且深入的探讨。首先，基于多智能体系统具备开放性、异构性、自治性、协同性、 动态适应性和涌现性6个主要特性，探讨其内生安全风险。从攻击目标、攻击方式和 攻击者属性3个维度，对系统的安全风险进行分类，给出相关攻击方式。其次，概述 安全威胁识别方法，指出威胁建模方法的局限性。在安全防御技术方面，梳理加密与 认证、入侵检测与响应、信誉管理、容错设计、安全策略与审计等领域面临的挑战和 研究进展。再次，探讨大模型直接调用智能体可能引发的跨域攻击威胁，分析视觉、 音频攻击手段被大模型利用后可能导致的损害，并从打断攻击链的角度分析可能的防 御措施。从次，阐述安全架构的演进方向，介绍弹性安全架构和内部工作逻辑。最后， 对国内外研究现状进行总结，并从理论、技术和学科融合创新方面给出后续研究建议。

关键词：多智能体系统；安全防护；加密算法；隐私防护；跨域攻击

## 中图分类号：TP309 文献标志码：A文章编号：1671-1122（2025）07-1138-15

中文引用格式：汪正阳，刘晓露，沈卓炜，等.多智能体系统安全防护技术研究综述[J].信息网络安全， 2025, 25(7) : 1138-1152.

英文引用格式 : WANG Zhengyang, LIU Xiaolu, SHEN Zhuowei, et al. Review of Security Protection Technologies for Multi-Agent Systems[J]. Netinfo Security, 2025, 25(7): 1138–1152.

## Review of Security Protection Technologies for Multi-Agent Systems

WANG Zhengyang1, LIU Xiaolu1 , SHEN Zhuowei2, WEI Mengli1

(1. School of Mathematics, Southeast University, Nanjing 211189, China; 2. School of Cyber Science and Engineering, Southeast University, Nanjing 211189, China)

Abstract: This study focused on security protection technologies for multi-agent systems, conducting a comprehensive and in-depth exploration from the perspective of threats faced by the system. Firstly, based on the six major characteristics of multi-agent systems ,including openness, heterogeneity, autonomy, collaboration, dynamic adaptability, and emergence, the intrinsic security risks were discussed. The security risks were categorized from three dimensions: attack targets, attack methods, and attacker attributes, with relevant attack methods provided. Secondly, A summary of threat identification methods was given, highlighting the

收稿日期：2025-05-19

基金项目：国家自然科学基金[622303210]

作者简介：汪正阳(2004—)，男，安徽，本科，主要研究方向为多智能体系统、数据安全；刘晓露(1992—)，女，四川，副教授，博 士，主要研究方向为多智能体协调控制；沈卓炜(1974—)，男，江苏，副教授，博士，CCF会员，主要研究方向为高可信分布式软件架 构、工业互联网、车联网及其安全；韦梦立（1993—)，男，江苏，博士研究生，主要研究方向为分布式学习与隐私保护。

通信作者：刘晓露101300566@seu.edu.cn

<!-- page: 2 -->

## 0引言

在信息技术迅猛发展的当下，多智能体系统 （Multi-Agent System，MAS）[1]的应用已渗透到各个领 域，并展现出强大的实用性和适应性。MAS由分布式 的多个独立的智能体（Agent）构成，智能体之间通过 协作和竞争来解决复杂问题[2]。目前已广泛应用于智 能交通[3]、工业自动化[4]、电力系统[5]以及智慧城市[6] 等各个领域。随着MAS应用的不断扩展和深化，其安 全性问题也日益受到重视。确保MAS的安全性不仅对 系统自身的稳定运行至关重要，而且对相关应用领域 的正常运作以及社会安全与稳定具有深远影响。

MAS的安全性由保密性、完整性、可用性、可控 性和不可否认性等核心属性组成[7]。保密性要求信息 不被未经授权的人访问；完整性要求消息自生成以来 不被篡改或破坏；可用性要求系统在遭受攻击时仍能 持续提供服务；可控性要求系统能对智能体的行为进 行监控和管理，防止恶意操作；不可否认性要求智能 体的操作行为可追溯且无法否认。为提高MAS的安全 性，研究人员围绕安全的核心属性做了大量工作，提 出了很多有效的方法。

本文旨在全面地总结和分析多智能体系统安全的 研究现状。首先，阐述MAS的特性与安全风险的相关性， 明确问题产生的根源。其次，聚焦MAS安全问题，梳 理并分析国内外在技术层面和系统层面防御措施的研 究成果，评价优缺点和各方向的研究趋势，为后续研 究提供参考。再次，初步探讨新型跨域攻击带来的安

limitations of threat modeling approaches. In terms of security defense technologies, challenges and research progress in areas such as encryption and authentication, intrusion detection and response, reputation management, fault tolerance design, and security policies and audits were reviewed. Thirdly, The potential cross-domain attack threats caused by large models directly invoking agents were explored, analyzing the damage that visual and audio attack methods could cause when exploited by large models, and proposing possible defensive measures from the perspective of disrupting the attack chain. Finally, The evolution direction of security architecture was elaborated, introducing elastic security architecture and its internal working logic. Finally, the current research status was summarized, and suggestions for future research are provided from theoretical, technological, and interdisciplinary innovation perspectives.

Key words: multi-agent system; security protection; encryption algorithm; privacy protection; cross-domain attack

全挑战，分析视觉攻击和音频攻击等新型攻击与身份 认证耦合导致权限提升的风险，从打断攻击链的角度 分析可能的防御措施。从次，综述多智能体系统安全 架构的发展历程，并给出融合多维安全措施的弹性安 全架构的工作逻辑。最后，对研究现状进行总结，给 出后续研究建议，为相关研究人员提供参考。

## 1相关工作

## 1.1 多智能体系统基础协议

自分布式人工智能技术萌芽开始，MAS的安全架 构设计便得到了学术界的持续关注。自2002年以来， FIPA(The Foundation for Intelligent Physical Agents)便 预见性地颁布了 ACL（Agent Communication Language） 消息结构规范[8]、抽象架构规范[9]与Agent管理规范[10] 3个核心规范，为构建可信交互环境奠定了制度基础。 ACL消息结构规范为异构智能体系统间的通信提供了 通用的消息结构框架，规定了必选参数，在其引文里 定义了22种标准通信行为，确保不同厂商开发的智能 体能够相互理解和交换信息。抽象架构规范为多代理 系统开发提供了概念性框架，将智能系统分为应用、 智能体、通信和传输4层，定义了消息传输服务的抽 象接口，提供了MAS开发的完整方法论。Agent管理 规范确定了标准管理接口，确立了联邦架构，规范了 生命周期控制和平台的互操作性，提出了智能体身份 验证和访问控制的基本机制，确定了基本的安全框架。 以上3个规范共同构成了多智能体技术的基础，其创

<!-- page: 3 -->

新之处在于将分布式计算、面向对象设计与人工智能 技术系统化地结合起来，为后来更复杂的自主系统发 展奠定了基础。

## 1.2 安全风险的特性

没有绝对的安全，也无法完全阻止或预测所有的 风险。除了因认识不足和管理不善引发的安全问题外， MAS的安全威胁主要源于其内在属性与运行特征的双 重矛盾。一是MAS具有开放性、异构性、自治性、协 同性、动态适应性和涌现性等固有特性，这些特性使 多智能体具备了很多优点，但因伴生效应也引起了一 系列内生安全风险[11]，成为无法完全避免的缺点，其 相互关系如图1所示。二是安全性需要在性能和消耗 之间权衡，复杂的防御机制往往难以推广。

图1多智能体系统特性、优点和缺点

<!-- image -->

文献[12-16]系统地研究了多智能体的安全风险 和可能的攻击方式，由于各文献的关注角度不同，导 致威胁和攻击方式的表述较为繁复。为避免研究者陷 入概念陷阱，本文从攻击目标、攻击方式和攻击者的 属性3个维度，对多智能体面临的安全风险进行了简 单分类，并列出了常见的攻击方式，具体分类如表1 所示。

## 1.3 安全威胁的识别方法

在多智能体系统设计前期，使用威胁建模方法可 以识别MAS各组件面临的主要威胁类型。当前流行的 威胁建模方法有很多，常用的有数据流图（DataFlow Diagram，DFD）、STRIDE、攻击树（ATACK TREE）等

表1 多智能体系统安全威胁分类

| 分类维度    | 威胁类型             | 典型示例                                               |
|---------|------------------|----------------------------------------------------|
| 攻击目标    | 针对智能体本 体的攻击[12]  | 节点劫持、恶意指令注入[17]、资源耗尽 攻击                            |
| 攻击目标    | 针对通信链路 的攻击[12]   | 窃听、中间人攻击（MITM）、拒绝服务 (DoS)攻击、破坏攻击、事件触发攻击、 复合攻击、用户攻击 |
| 攻击目标    | 针对系统协调 机制的攻击[12] | 共识攻击（拜占庭攻击、女巫攻击）、 信誉系统操纵、共谋攻击[18]                  |
| 攻击方式    | 主动攻击             | 伪造信息、拒绝服务、消息注入、知识 注入等                              |
| 攻击方式    | 被动攻击             | 流量分析、信息收集                                          |
| 攻击者的 属性 | 内部攻击             | 恶意智能体、叛变节点、滥用权限                                    |
| 攻击者的 属性 | 外部攻击             | 网络入侵、物理破坏                                          |

十余种。其中，微软公司发明的STRIDE威胁建模方法 是目前应用较广的方法，该方法以欺骗（Spoofing）、篡 改（Tampering）、否定（Repudiation）、信息披露（Info Disclosure）、拒绝服务（DoS）攻击和权限提升（Elevation） 6类威胁类型的首字母组合命名，使用该方法分析的具 体威胁映射如表2所示。

表 2 MAS 威胁映射

| 威胁类型                   | MAS 典型表现                | 应对措施                        |
|------------------------|-------------------------|-----------------------------|
| 欺骗（Spoofing）           | 身份伪造（如篡改 ACL sender 字段） | 强身份认证（去中心化身份 认证（DID）+零知识证明） |
| 篡改（Tampering）          | 消息内容/路由篡改               | 端到端加密+区块链存证                 |
| 否定（Repudiation）        | 否认已发送消息                 | 不可抵赖签名（如XMSS）               |
| 信息披露 (Info Disclosure) | 敏感数据泄露                  | 同态加密+ABE（属性基 加密）访问控制        |
| 拒绝服务（DoS）攻击            | 针对资源的泛洪攻击               | 速率限制+信誉机制                   |
| 权限提升（Elevation）        | 权限提升（如滥用 ontology 参数）   | 最小权限原则 + 动态 ABAC            |

文献[19,20]指出，目前的威胁建模方法高度依赖 人工，自动化程度低，且没有单一方法能覆盖所有漏洞、 资产、威胁和数据的组合。现有的方法多基于静态分析， 对高级持续性威胁适应性不足，即便混合使用多种威 胁建模方法，也难以识别各类风险。

在无法充分识别安全威胁时，满足MAS的安全性要 求的前提是设计者足够了解多智能体系统可以使用的安 全防御措施，并有效应用，以保证MAS的设计足够稳健。

## 2多智能体系统安全防御措施

面对复杂多样的安全威胁，多智能体系统需要采 取多层次、多维度的综合防御措施。在技术层面的防 御措施主要有引入加密与认证机制、建立入侵检测与

<!-- page: 4 -->

响应系统以及对智能体的行为进行信任与信誉管理。 在系统层面的防御措施主要有加强冗余与容错设计， 降低故障影响，提高可靠性；在安全策略上，可加强 权限管理，建立安全审计日志，支持事后分析和责任 追溯。

## 2.1技术层面的防御措施

## 2.1.1 加密和认证

加密和认证是保障信息安全的重要手段，加密技术 可以保护通信机密性和数据完整性，而认证系统可以为 系统构建可信的协作环境，抵御外部攻击和内部异常行 为，保障多智能体系统在动态复杂环境中的安全和稳定。

## 1）加密技术

在密码学技术体系中，对称加密与非对称加密算 法构成网络空间安全的核心基石。其中，对称加密算 法（如数据加密标准DES-56、高级加密标准AES-256 等）采用共享密钥机制实现加密解密双向运算，此类 算法的优点是运算复杂度低，在资源受限的分布式节 点（如边缘计算、物联网设备）中展现出显著的性能 优势。由于对称加密算法采用静态单一密钥，因此密 钥的安全管理显得异常重要。

针对密钥全生命周期中的三重威胁（泄露风险、 遗失风险、暴力破解风险)，KANYAMEE[21]等人提出 一种高可用性去中心化多智能体密钥恢复系统，构建 动态网络架构，将密钥的哈希值分片由一组动态智能 体分布式持有，并通过信誉评分机制动态筛选智能体。 结合门限密码学和冗余分片技术，允许密钥分片在智 能体间动态重组。为增强安全性，系统定期轮换密钥 分片并重新分发，防止长期暴露导致的攻击。

在密钥存储安全领域，传统静态哈希防护机制面 临严峻的彩虹表攻击威胁[22]，而动态盐法可以应对 此威胁。BACHTIAR[23]等人使用了线性同余生成器 (Linear Congruential Generator，LCG）结合系统时间动 态生成盐值插入明文，再使用一次性密码本（One-Time Pad，OTP）算法将动态明文与密钥异或混淆，随后使 用AES-256算法对动态明文进行加密。该方法显著提

升了加密结果的随机性和抗攻击能力，并通过实验验 证了动态加密的有效性。

非对称加密算法作为现代密码学的核心支柱，其 技术演进始终围绕数学难题的复杂性展开。常见的 RSA加密算法基于大整数分解难题，椭圆曲线密码学 （Elliptic Curve Cryptography，ECC）是基于椭圆曲线离 散对数问题，NTRU和Ring-LWE算法则基于格[24]理论 难题。非对称加密的安全核心在于公钥加密后的消息， 只能由具有数学关联性的私钥解密，而这种关联的逆 向推导极其困难。

HASAN[25]等人指出传统RSA算法在资源受限 的物联网环境中存在计算开销大、密钥长度过长的 问题，提出了一种基于ECC的广播安全移动Agent协 议（BROSMAP）。该协议包括身份认证、数据机密性、 完整性和抗否认机制，通过广播机制实现多代理系统的 安全通信。实验结果表明，ECC-BROSMAP在计算效率 和执行时间上显著优于RSA加密算法，在计算成本方面， ECC- BROSMAP 比 RSA-BROSMAP效率提高561 倍。该 协议在保持同等安全性的同时，显著降低了运算开销， 适用于资源受限的物联网场景。

传统研究假设智能体使用本地控制器，而网络化 控制多智能体系统（Network Control Model Multi-Agent System，NCMAS）中控制器部署在分散的远程计算单 元上（如无人机集群），由于地理分散性，部分智能体 或控制器可能遭受披露攻击引发信任问题。YAN[26]等 人提出内层采用支持加法同态的Paillier加密算法，外 层采用RSA加密算法，确保智能体之间的数据交换隐 私和密钥分离，通过双层加密函数实现了三方互不信 任环境下的安全计算。

在量子计算威胁日益迫近的背景下，传统公钥密 码体系（特别是RSA算法）的安全性受到根本性挑 战。尽管增加密钥长度（如RSA-4096）可暂时延缓 攻击，但其带来的计算开销与存储成本显著制约了其 在资源受限机器人系统中的实用性。针对这一矛盾， VARMA[27]等人采用基于格的密码学算法（如NTRU、

<!-- page: 5 -->

Ring-LWE）构建了抗量子攻击的密钥封装与数字签名 机制，替代传统RSA、ECC等易受量子攻击的算法。 研究证明，后量子加密方案可有效增强机器人系统的 安全韧性，在资源受限的移动设备上实现可接受的性 能损耗。

智能体认证系统多依赖于公钥基础设施（Public Key Infrastructure，PKI）、对称密钥或数字证书，这些方法 虽然有效，但常因计算与通信成本高、密钥管理复杂 以及缺乏灵活的多主体交互授权机制而受到限制，难 以适应物联网中资源受限设备的实时需求。

目前，多智能体的加密研究主要集中在分布式密 钥管理[21]、抗量子协同加密[27]和动态门限密码[21]体系 方面，目的是在安全和轻量级间取得平衡，提高扩展性， 未来随着多智能体系统能力的提升，量子增强协作、跨 模态联合加密、自演进密码体制都可能会得到应用。相 关文献使用的密码技术特性对比分析如表3所示。

表3 密码技术特性对比分析

| 文献         | 密码 类型           | 加密 类型   | 密钥机制            | 数学基础 /核心技术         | 优势                 | 局限性               | 适用 场景             |
|------------|-----------------|---------|-----------------|--------------------|--------------------|-------------------|-------------------|
| 文献 [21,22] | DES-56          | 对称 加密   | 共享密 钥（静 态单一 密钥） | Feistel 结 构，56位 密钥 | 运算复杂 度低，速 度快       | 密钥短易 被暴力破 解，安全 性弱 | 传统低 安全 需求 场景      |
| 文献 [23]    | AES- 256        | 对称 加密   | 共享密 钥（静 态单一 密钥） | SPN结构， 256 位密钥     | 抗暴力破 解能力 强，标准 化程度高 | 密钥管理 压力大          | 物联 网、边 缘计算        |
| 文献 [25,26] | RSA             | 非对称 加密  | 公钥/私 钥分离        | 大整数分解 难题           | 安全性 高，支持 数字签名      | 计算开销 大，密钥 长度长     | 传统互 联网、 数字 证书     |
| 文献 [25]    | ECC             | 非对称 加密  | 公钥/私 钥分离        | 椭圆曲线离 散对数问题        | 同等安全 下密钥更 短，效 率高   | 实现复杂， 量子攻击 威胁     | 物联 网、移 动设备        |
| 文献 [24,27] | NTRU/ Ring -LWE | 非对称 加密  | 公钥/私 钥分离        | 格理论难题              | 抗量子攻 击，轻 量化        | 性能损耗 需优化          | 量子威 胁场 景、机 器人 系统  |
| 文献 [26]    | Paillier        | 同态 加密   | 公钥/私 钥分离        | 复合剩余类 问题           | 支持加法 同态运算          | 计算密集， 适用场景 受限     | 隐私计 算、多 方协作       |
| 文献 [23]    | 动态盐 法+OTP       | 混合 加密   | 动态盐 值生成         | LCG算法+ 一次性密 码本     | 抗彩虹表 攻击，随 机性高      | 盐值同步 要求严格         | 高动态 安全需 求场景       |
| 文献 [21]    | 门限密 码学          | 加密      | 分布式分片密钥 管理      | 秘密共享 协议            | 防单点泄 露，容错 性高       | 分片重组 复杂度高         | 多智能 体系 统、去 中心化 网络 |
| 文献 [27]    | 抗量子 协同 加密       | 加密      | 后量子分层封装 机制      | 格理论+门 限分片          | 抗量子攻 击，支持 分布式 协作   | 实现复杂 度高           | 量子计 算环 境、多 智能体 集群 |

## 2）认证机制

认证机制对于增强系统信任度至关重要。传统多

ZHANG[28]等人针对车联网终端（如充电桩）计 算能力有限的问题，摒弃了传统公钥加密算法（如 RSA、ECC)，转而采用一次性签名算法。该算法通过 生成单向哈希链（One-Way Hash Chain，OWHC）实 现签名和验证，显著降低了计算开销。一次性签名算 法的工作机制是随机生成私钥集合，通过单向哈希链 生成公钥集合，签名由私钥子集构成，接收方使用公 钥和哈希函数验证签名。其认证方法的核心数学原理 是单向哈希函数的不可逆性，与传统公钥加密相比， 公式更简单、计算更高效、存储更优化。该方案结合 单向哈希链与密钥更新策略，旨在提高认证效率。通 过在电动汽车与充电桩间的操作实验验证，该算法不 仅满足了车联网互动技术的身份认证需求，还展现出 了轻量级和低能耗的特点。LAU[29]等人通过仿真实验 对预共享密钥（Pre-Shared Key，PSK）、PKI、区块链 认证等3种认证方案在不同物联网拓扑结构中的表现 进行了量化评估。随机攻击、核心节点导向攻击、漏 洞导向攻击等多种攻击试验结果表明，PKI-128几乎 在所有场景下表现最优，尤其在生存大小方面；而区 块链最稳定但性能居中；PSK则风险最高。对比不同 网络拓扑影响发现，NWS小世界模型在认证保护下表 现最佳（有韧性增长阶段），ER随机图模型和无标度 模型更脆弱。

加密技术保护数据安全和通讯安全，选择何种加 密算法，主要取决于系统对安全的要求和可以利用的 计算资源。身份认证系统负责构建可信的环境，选择 哪种认证方式需要考虑系统的网络拓扑结构。通过认 证的智能体就有了特定的权限，不同权限的智能体执 行同样工作的合法性不同，而共识机制[30]则负责解决 合法性验证的问题，相关内容在本文后续部分讨论。

<!-- page: 6 -->

## 2.1.2 入侵检测与响应

入侵检测与响应（Intrusion Detection and Response， IDR）系统通过分析系统内智能体的行为、流量，识 别入侵行为并做出降级、隔离、熔断和修复等响应， 提高系统的安全性。

## 1）入侵检测

将深度学习、强化学习等智能手段与入侵检测系 统结合是一个重要的研究方向。KAMALAKANTA[31] 等人提出一种融合注意力机制与多智能体强化学习的 入侵检测系统ATT-MARLIDS，该系统采用多代理深 度Q网络（Deep Q-Network，DQN）捕获网络流量中 的关键特征依赖关系，结合注意力机制和去噪自编码 器（Denoising Autoencoder，DAE）显著提升了检测性 能与系统稳定性。该研究在NSL-KDD和CICIDS2017 等基准数据集上的实验表明，Attention-MARL-ID系 统在检测精度、实时响应及泛化能力上显著优于传统 集中式与单智能体方法，推动了入侵检测技术向自 适应、协作式方向发展。与SETHI同一个课题组的 SREEKANTH[32]等人使用分布式联邦架构，在智能体 本地进行强化学习，在零原始数据共享基础上实现了 注意力驱动的增量学习，同时支持动态节点增删。该 方法具备更高的可扩展性和更好的隐私保护，为隐私 敏感型分布式系统（如智能电网、跨境安全联盟）提 供了新范式。

流量分析虽识别DoS攻击有效，但难以对抗伪装 成正常流量的中间人攻击、重放攻击和漏洞利用攻击。 为解决该问题，ZHANG[33]等人提出一种基于权限和可 信度的物联网网关入侵检测系统PCIDS，通过构建动 态系统模型与实时状态反馈机制，融合权限验证、流 量特征分析、设备实时状态三重维度，突破传统IDS 仅依赖网络流量的局限，建立了覆盖DoS攻击、重放 攻击、中间人攻击和漏洞利用等典型威胁的预测模型。 该系统采用改进型C4.5算法和物联网授权方案，创建 了三维可信度评估体系，结合双通道架构设计，在实 现资源优化的同时有效提升了物联网系统的安全性。

传统基于签名的入侵检测系统（Intrusion Detection System，IDS）无法识别未知攻击，USAMA[34]等人提 出融合机器学习（Machine Learning，ML）与深度学 习（DeepLearning，DL）的基于签名的入侵检测方法， 引入模糊聚类增强特征处理能力，融合多源数据通过 跨源关联分析来提升检测准确性，使用自适应安全框 架适应未知攻击。实验表明，ML模型（如SVM、RF） 凭借可解释性与灵活性，在数据分类与特征提取中表 现优异；而DL模型（如LSTM、ANN）通过捕捉时序 依赖与复杂模式，在应对高级持续性威胁时展现出更 高的精度。综合评估显示，混合模型能有效识别正常 与异常行为，降低误报率。

在智能电网系统中，任何局部异常或网络攻击（如 数据篡改攻击）都可能迅速传播，因此快速入侵检测非 常重要。文献[35]引入边缘计算（Edge Computing）和雾 计算（Fog Computing）来缓解数据延迟问题。将处理任 务从集中式云转移到边缘服务器（Edge Servers，ESs)， 以减少通信流量和延迟。使用梯度神经网络（Gradient NeuralNetwork）作为核心，基于传感器和智能电表数据， 先检查本地异常（如工厂产量变化），再结合邻居传感 器数据确认；采用决策树和特征挖掘处理隐性异常（如 夜间温度微妙波动)。该方法的优点是利用边缘计算减 少了延迟，机器学习模型提高了泛化能力，区块链技术 确保了数据完整性。其提供的实验数据验证了该方法在 低延迟、高精度和高安全性环境下表现优异。

## 2）响应

无论如何设计入侵检测系统，都不可能识别出 所有的攻击，要继续提高安全性，需要在系统中制定 适当的响应规则来控制风险。当智能体的行为触发相 关条件时，立即做出降低权限、降低访问速度、隔离 风险源等响应，及时响应控制可以有效提高系统的安 全性。

常见的DoS攻击可导致通信阻塞与带宽资源枯 竭，而传统的自触发控制难以动态平衡性能与资源。 CHENG[36]等人提出一种自适应神经自触发控制(Adaptive Self-triggered Control，ASTC）方法，该方法的触发间隔 可随系统性能自适应调整。为解决智能体间的竞争/合 作关系，采用了神经观测器的二分安全控制协议来避 免复杂性爆炸问题，实现了双通道DoS攻击下非线性 多智能体系统的包容控制与资源动态优化，确保在间 歇性攻击下的系统稳定性。LI[37]等人针对非线性多智 能体系统在遭受拒绝服务（DoS）攻击下的安全共识与 容错控制问题展开研究，提出一种自适应模糊输出反 馈控制框架，通过设计事件触发机制与攻击补偿策略， 解决系统存在执行器故障和网络攻击时的协同控制难 题，通过自适应控制和攻击补偿技术实现了"带攻击 运行"的目标。HU[38]等人提出融合事件触发策略与 传感器攻击的安全一致性跟踪控制方案。其所设计的 安全预选器有效补偿了传感器攻击对系统的影响，通 过引入指令滤波技术，解决了传统反步法中复杂性爆 炸问题。同时提出一种新型动态事件触发策略，使触 发条件能够根据自适应变量实时调整，从而节省系统 计算资源。这种基于安全预选器和事件触发机制的自 适应反步法，在保证系统一致性能的同时节约了通信 资源。

<!-- page: 7 -->

FAN[39]等人提出一种新型的多攻击识别与缓解机 制，将车辆、路边单元（Road Side Unit,RSU)和基站（Base Station，BS）作为智能体纳入模型，形成"节点感知区域协调-全局决策"的分层协作机制，兼顾实时性与 全局性，通过卷积神经网络-支持向量机（CNN-SVM） 模型对攻击类型进行分类，再基于图卷积网络（Graph Convolutional Network，GCN）隔离恶意节点，多攻击识 别与缓解机制通过多智能体协作与深度学习融合，显著 提升了复杂攻击场景下的系统安全性能，为车联网安全 领域提供了可扩展的解决方案。HUO[40]等人针对异构 多智能体系统在网络通道中的重放攻击（ReplayAttacks） 和物理执行器中的虚假数据注入攻击（FDIAttacks）的 混合攻击场景，提出采用分布式辅助系统处理重放攻 击导致的异构时变延迟和本地自适应补偿器消除注入 攻击影响的组合解决方案，该方法不依赖于攻击信号

模型，为异构系统提供了一种协同控制范式。

CAVALCANTE[41]等人系统性梳理现有多智能体 系统安全研究，涵盖威胁模型、攻击方式和防御机制。 对比分析不同安全架构（如信任模型、加密协议、访 问控制）的优缺点，强调需结合AI技术提升Agent的 恶意行为检测能力，提出在平衡安全性与性能开销的 前提下，将安全框架模块化，采用轻量级加密和分布 式信任管理架构，结合机器学习动态调整安全策略， 自动识别智能体的异常行为，实现安全事件的全局共 享与协同分析的建议。

当前，入侵检测方面的研究集中在平衡复杂算法 与响应时间的矛盾上，进展集中于设计出更轻量级的 强化学习算法和优化共识机制[42]上，多数研究局限于 DoS、篡改等典型攻击类型，存在覆盖攻击类型偏少 的问题。后续的发展方向可能会聚焦于提高推理能力 和可自我修复的检测架构上。

## 2.1.3 信任与信誉管理

智能体通过认证即可接入系统，此时信任系统 立即开始对智能体的行为、属性和环境进行持续的评 估[43]，量化其可信度，而信誉系统则对可信度进行记 录和持续评价，并依据评价结果动态调整其权限，防 止潜在风险造成实际的损失。抗操纵信誉算法（如基 于区块链或博弈论）能阻止恶意节点伪造评分，提高 评价公正性；动态信任评估（如时效权重衰减、多源 交叉验证）可减少对单一节点的依赖，避免因信息源 被劫持导致的误判；第三方验证（如可信机构背书或 零知识证明）则增强数据可信度，防止虚假身份渗透。 三者结合能显著提升系统对女巫攻击、数据投毒等攻 击的防御能力，维持多智能体系统的整体鲁棒性。

传统安全模型是在一次认证后授权，随后整个访 问过程不再对用户身份进行合规性检查。零信任安全 模型则是持续验证，永不信任，由信誉评分系统对智 能体行为进行持续评价和动态授权，且权限随安全需 要而调整。零信任模型带来了至少两个问题，一是大 量智能体反复认证造成时间开销增大，二是统一安全

<!-- page: 8 -->

策略无法适配设备的个性化安全需求。为解决以上问 题，文献[44]提出一种个性化设备认证方案，利用数 据分块与哈希标识确保智能体的唯一标识，使用动态 加、解密机制确保数据机密和完整，分析智能体的行 为开展动态画像，使用迁移模糊学习评估风险，由Q 学习优化认证决策，动态生成个性化认证策略，实现 "一次验证，持续信任"，减少合法设备的重复认证 负担。

WEI[45]等人提出一种基于零信任安全模型的实时 风险评估系统。该系统侧重于零信任模型的3个主要 功能：实时监控和分析、全面的风险评估以及详细的 审计跟踪和报告。通过对电力系统数据进行实时采集 和分析，当用户的风险等级分向量更新时，利用K维 树（K-Dimensional，KD-tree）快速定位接近新向量的 节点并计算相似度。如果实时监控模块检测到异常， 则用户的信任水平降低，发送警报，并记录该操作， 同时从用户的历史记录中删除该向量。

常见的信誉系统（如区块链或P2P网络中的方 案）通常假设网络中诚实节点占优，但在实际开放环 境（如物联网、众包平台）中，攻击者可能控制多数 节点，通过共谋攻击（Collusion）、女巫攻击（Sybil） 或信誉操纵（Reputation Spoofing）破坏系统可靠性。 MRABET[46]等人提出一种抗不诚实多数的动态信誉框 架，结合密码学原语与分布式共识机制，通过时间衰 减与上下文感知权重，优化信誉更新的实时性与准确 性。使用拜占庭容错（Byzantine Fault Tolerance，BFT） 共识，结合门限加密和非交互式零知识证明（NonInteractive Zero-Knowledge Proof Systems，NIZK）来实现 隐私保护与抗操纵的平衡。

传统中心化信誉系统难以适应物联网（Internet of Things，IoT）的分布式特性，且易受单点故障和数据 篡改威胁。AL-SHAMAILEH[47]等人将多智能体系统分 层设计与IoT设备资源约束结合，实现分布式-集中式 混合管理。通过多维指标与时间衰减优化信誉实时性， 实施动态信任评估，区块链仅存储关键哈希，实现了

轻量级安全增强。

多智能体系统去中心化特性导致难以采用第三方 验证来提高信誉数据的可靠性，KHANDAIT[48]等人 提出了一种基于零知识证明（Zero-Knowledge Proof, ZKP）的轻量级认证系统。该系统采用HMAC-MD5 哈希算法生成密码指纹，通过模数运算、Fiat-Shamir 协议的挑战-响应机制结合形成三重安全机制的融合， 通过生成基于ZKP的哈希证明替代原始密码传输，既 保护了认证信息完整性，又规避了密码被截取的风险。

AKRAM[49]等人在分布式无人机信誉管理框架 中，设计了以服务评审令牌（Service Rating Application Token，SRAT）确保评价权限的合法性，以无人机信誉 增强令牌（Drone Reputation Enhancement Token，DRET） 奖励持续提供可靠服务的无人机来激励诚信行为的双 令牌机制，再通过背书节点联盟（Endorser Consortium） 智能合约随机选择诚实评审者(R)升级为背书节点(E), 负责验证评价真实性，通过验证的评价被永久记录至 以太坊区块链，实现防篡改。该框架将区块链技术与 令牌经济模型结合，实现了无人机服务评价的可验证 性与抗欺诈性，解决了IoDT生态中信任缺失的核心 痛点。

KE[50]等人提出面向车群的边缘车辆自组织网 络（Vehicular Ad-hoc Networks，VANET）信誉框架，基 于边缘计算架构（云层-雾层-边缘层)，在雾层部署 信誉评估节点（Fog Servers)，定义了车辆间直接信 任（Vi→Vj）、推荐信任（RT）和全局信誉（Rep）的三 级信任子模型，通过雾层节点实现了低延迟（&lt;100ms） 信誉评估，解决传统云中心化架构的延迟与隐私问题。 在抗攻击能力上，通过信任阈值区间和历史信誉（HR） 加权降低恶意输入影响来抵抗坏嘴攻击，引入HR的时 序分析，检测车辆信任值突变（如周期性恶意行为）， 数学上采用滑动窗口更新HR实现了Zigzag攻击防御， 通过群组隔离手段实现隐私保护，解决了VANETs中实 时性、安全性与隐私保护的三角矛盾，为智能交通系统 提供了可落地的信任管理方案。

<!-- page: 9 -->

FORTINO[51]等人提出一种基于可靠性和声誉的信 任度量模型，用于评估自动引导车（Automated Guided Vehicle，AGV）的信任度。用可靠性衡量AGV正确执 行任务的能力，用声誉衡量其贡献被其他设备认可的 程度，两者结合形成综合信任值。信任值通过加权组 合效率和有效性，反映AGV在生产线上的整体信任度， 权重可根据工厂政策调整。在团队形成策略上，设计 了基于信任值的AGV团队形成机制，优先选择信任度 高且时间可用的AGV组成团队。策略通过时间可用性 加权信任值进行排序，选择排名靠前的AGV。团队形 成过程分布式执行，无需中央管理系统，利用MAS动 态更新信任信息并执行团队形成策略，实现虚拟临时 团队的自组织。

相关文献研究方向和创新点如表4所示。

表4 相关文献研究方向和创新点

| 文献        | 研究方向     | 创新点               |
|-----------|----------|-------------------|
| 文献[46,49] | 抗操纵信誉系统  | BFT 共识结合令牌经济模型    |
| 文献[44,50] | 动态信任评估   | 迁移学习与边缘计算优化       |
| 文献[45]    | 零信任实时监测  | KD-tree快速定位与区块链审计 |
| 文献[47,48] | 轻量级分布式架构 | 多智能体分层管理与ZKP认证    |
| 文献[51]    | 复杂场景信任管理 | AGV信任建模与自组织团队形成   |

从相关研究来看，信任与信誉管理研究旨在提升 多智能体系统的安全性、鲁棒性和可靠性，解决系统 中信任缺失、易受攻击等核心痛点，如防御女巫攻击、 数据投毒、坏嘴攻击、Zigzag攻击等，保障系统的稳 定运行。其技术手段具有多样性，创新大致可以分为4 个方面：一是在评估与验证技术方面，采用不同的数 学模型对智能体的信任和信誉进行量化，并使其具备 抗各类欺骗攻击的能力；二是采用不同的安全模型和 架构，如引入零信任安全模型，实现持续验证和动态 授权等；三是采用不同的密码学与共识机制，结合密 码学原语与分布式共识机制，如BFT共识、门限加密 和NIZK，优化信誉更新的实时性与准确性，实现隐私 保护与抗操纵的平衡；四是选用不同的约束模型，将 区块链技术与令牌经济模型结合，如双令牌机制，激 励诚信行为，实现服务评价的可验证性与抗欺诈性。 未来研究应重点关注抗量子密码学与信任管理的融合

研究，推动可信执行环境与信任评估的深度耦合，以 及跨链互操作框架下的全局信誉治理体系构建，加快 多智能体系统在金融、军事等高安全要求领域的应用。

## 2.2 系统层面的防御措施

## 2.2.1 冗余与容错设计

冗余与容错设计可以有效提升系统可靠性，冗余 是容错的核心，通过冗余资源为代价来换取可靠性， 可以大幅度提升系统的容错性能。多智能体系统的冗 余主要由同类智能体提供，容错则由冗余结构、安全 架构、容错控制算法来实现。容错方法[52]主要分为被 动式、主动式和弹性式3种。被动式方法是传统的容 错技术，包括复制、检测、检查点/重启和恢复、负 载均衡和任务调度。在主动式方法中，系统被预先阻 止达到故障状态，包括监控、预测和抢占。弹性容错 是采用智能学习方法对缺陷进行预测，并通过应用一 些方法来预防/调节缺陷的影响。当前研究集中在冗 余平衡、效能优化、加速响应、跨层级容错协同[53]以 及调和安全与隐私的冲突上[54]。YUAN[55]等人引入 动态耦合增益自适应调节方法，允许不同动力学特性 的智能体（如无人机与地面机器人）自主调整控制参 数，形成隐性冗余，当部分节点失效时，剩余节点通 过增益重组维持包容控制。实验结果显示，在30%节 点随机故障下仍能保持85%的跟踪精度（传统方法仅 52%)。

容错方法主要通过协议设计、控制策略和数学模 型实现，使系统能够在故障或异常情况下仍然保持稳 定。LIU[56]等人在应对篡改传感器测量数据的欺骗攻 击和篡改控制器输出数据的注入攻击组成的混合网络 攻击（Hybrid Cyber Attacks）时，设计了分布式观测器 和控制器，采用概率分布模型描述攻击的随机性，并 从攻击隐蔽性和资源受限约束角度假设攻击强度有 界（基于Euclidean范数约束）。控制器设计通过增益矩 阵调整补偿攻击影响，使系统达成"有界共识"（即状 态偏差在有限范围内)，即使在攻击发生时也能保持稳 定运行。该方法使系统对混合攻击免疫，避免攻击导

<!-- page: 10 -->

致共识失败或性能崩溃。

LI[57]等人研究多智能体系统面临外部网络欺骗攻 击和内部执行器故障的包含控制问题，采用了双层控 制架构，在网络层设计了事件触发脉冲控制协议处理 欺骗攻击。该协议仅在特定事件触发时激活脉冲信号， 以减少通信能耗并抵御随机注入的恶意攻击。在物理 层设计了容错控制器处理执行器故障，通过建模效率 因子来补偿故障影响，维持系统稳定性。并定义了触 发函数，仅在误差超过阈值时激活控制，以减少不必 要的通信和计算开销。通过时间补偿项来确保采样间 隔不会无限趋近于零，防止控制过度频繁触发。该研 究的创新在于将容错控制与安全机制（如事件触发脉 冲）集成，实现"故障-攻击"协同处理。

表5相关文献在容错研究上的区别

| 文献     | 稳定性理论                                     | 优化方法                                       | 决策过程                                   |
|--------|-------------------------------------------|--------------------------------------------|----------------------------------------|
| 文献[53] | 一致最终有界 性（Uniformly Ultimate Bounded, UUB) | Lagrange 乘子法、 Lyapunov 安全成本 网络             | 约束马尔可夫决策过程                             |
| 文献[54] | 拜占庭容错共识+ 可信执行环境（硬 件隔离                     | 加密优化模型，交 替方向乘子法                            | 分层迭代框架+计算结 果链上验证+经济激励 与认证机制            |
| 文献[55] | Lyapunov 稳定性理 论，Barbalat引理， 凸包收敛性理论       | LMI优化，鲁棒自 适应优化                             | 分层决策架构，信息受 限下的决策策略，性能- 鲁棒性权衡           |
| 文献[56] | 均方有界共识                                    | 多轮询协议 (Multiple Rapid Ring Protocol, MRRP) | 集成概率攻击模型和边 界约束，通过分布式观 测器-控制器实现鲁棒 决策    |
| 文献[57] | 二次型 Lyapunov 函数，触发函数包 含时间补偿项，避 免 Zeno 行为  | 事件触发机制减少 通信负担，冲动控 制最小化能量消耗                 | 感知邻居状态→计算触 发函数→若触发，则施 加冲动控制→动态补偿 故障和攻击 |
| 文献[58] | 均方有界稳定性的 Lyapunov 框架                      | 基于LMI 的鲁棒 控制设计                             | 决策过程分为攻击响应 层和脉冲控制层                     |
| 文献[59] | 概率有界的椭球集 稳定性理论                            | 基于 LMI 的椭球 区域极小化与扰动 抑制优化                   | 混合攻击建模（FDIAs + 重放攻击）与输出反馈 容错控制         |

YANG[58]等人研究了多智能体系统在连续和离散 的混合欺骗攻击下的安全共识跟踪问题，研究中采 用了有向超图拓扑结构来描述复杂的变量关系，使 用脉冲控制机制来及时纠正系统的状态，从而减少欺 骗攻击对系统状态的影响。在数学上，该研究通过 Lyapunov稳定性理论和线性矩阵不等式（Linear Matrix Inequality，LMI）方法，建立了系统均方有界共识的充 分条件，确保了所提出的脉冲控制策略能够在欺骗攻 击下维持系统的稳定性和安全性。

PANG[59]等人针对时间变化的随机多智能体系统 面临的混合攻击（虚假数据注入攻击与重放攻击），提 出基于Bernoulli序列的FDIAs模型描述随机攻击特性 并设计控制器增益确保攻击干扰的能量被约束。将传 感器饱和非线性分解为线性部分与扇区有界非线性的 组合，通过Lyapunov方法确保闭环系统对饱和现象的 鲁棒性，避免因饱和导致控制失效。采用椭圆区域约 束与优化设计实现了概率保证的松弛容错，采用输出 反馈降低信息依赖性实现分布式协议的冗余通信，以 上方法均为软件实现的隐式的冗余和容错设计。

以上文献均在容错研究方面做出了创新性工作， 其差异主要体现在使用的稳定性理论、优化方法和决 策过程上，具体区别如表5所示。

## 2.2.2安全策略与安全审计

针对MAS动态演化与开放互联特性引发的内生 安全风险，当前研究聚焦于零信任范式下的动态防御 体系构建。MURCIA[60]等人提出的跨域协同身份管理 框架突破了传统方案局限，采用主链策略共识结合子 链域内事务的双层区块链与属性基加密（ABE）方法， 实现跨域身份的动态协同，解决了传统中心化方案的 信任单点故障问题；通过行为指纹分析（LSTM模型） 和短期令牌机制，支持实时异常检测与最小权限控制， 在智慧城市测试中阻断了99.2%的跨域攻击；采用轻 量级ZK-SNARKs协议和边缘缓存将延迟压缩至50ms 以内，适用于大规模物联网场景。

针对审计日志的双重属性（安全凭证&amp;数据资 产）引发的保护-利用矛盾，LIU[61]提出一种融合联邦学 习（Federated Learning，FL）与双加密机制（同态加密+ 属性基加密）的审计数据价值评估框架，FL框架在 本地训练审计数据，仅上传加密的梯度参数，差分隐 私（Differential Privacy，DP）对数据添加噪声，可确 保个体数据不可追溯，由此解决了数据共享中的隐私 与定价难题。通过分布式模型训练保护原始数据隐私， 结合Shapley值量化各方数据贡献，并利用区块链确保

<!-- page: 11 -->

评估过程透明可审计。实验结果显示，该方案在百万 级审计日志中实现了99%的攻击防御率，价值计算效 率提升6倍，交易成本降低40%。

前文列出的两项代表性工作分别从动态防御架 构[60]与数据安全流通[61]维度展开了创新，为跨域协同 和工业物联网（Industrial Internet of Things，IIoT）等高 敏感领域提供了可扩展的技术范式。

## 3跨域安全威胁与安全架构演进

## 3.1 跨域安全威胁

跨域安全威胁是指在联网环境中，由于不同安全 域之间的信息交互和资源共享，导致安全风险跨越原 有安全边界，对网络系统、数据、用户等造成威胁的 现象。早期的多智能体系统多为封闭式系统，一般不 与外界直接联网，例如，大企业的内部智能生产线一 般与互联网之间存在物理隔离，受到跨域攻击的可能 较小。随着智能交通、智慧城市、智能家庭建设的全 面推进，多智能体系统已经渗透到人类生活的各个方 面，大量多智能体系统直接与互联网相连，此时，遭 到跨域攻击的可能迅速增加。

随着大型语言模型（Large Language Model，LLM） 技术的快速迭代，特别是MCP（Model Context Protocol) 协议发布之后，LLM直接调用多智能体成为可能，而 人类对提升工作效率的无止境需求，必将催生出完全不 需要人工干预的全自动系统。要实现全无人干预的自动 系统，那么通过语音或文字输入，命令LLM调动各类 生产型智能体来调动工业生产、无人驾驶、智慧交通就 是必然的发展趋势，这在带来便利的同时，也使多智能 体系统面临来自LLM发起的跨域攻击风险，且风险更 难以追溯。

当前，有很多程序员在编程时会借助LLM的帮 助，而LLM在训练阶段就可能遭受过注入攻击或越狱 攻击[62]，自身内部往往存在安全缺陷。在提示词攻击[63] 下，LLM生成的内容很可能包含恶意代码，如果这部 分恶意代码被写入最终程序，就很容易造成实际损失。 另外，当前开源大模型的迭代速度很快，个人就可以

获得并开展针对性训练。单个黑客或小型黑客团体有 可能利用开源大模型训练出专用于攻击的专业大模型， 从而使网络安全乃至多智能体系统安全面临更严峻的 安全挑战。

LIANG[64]等人研究了一种新型对抗性补丁攻击方 法，用于攻击自动驾驶汽车中广泛使用的基于深度神 经网络（Deep Nueral Network，DNN）的视觉对象检 测方法，可降低视觉识别准确性。LU[65]等人提出一种 基于骨干网络的新型对抗攻击方法，通过修改输入图 像以接近Lipschitz常数点（Lipschitz-Constrained Policy， LCP)，导致感知模块中的所有子模型产生错误推断来 降低自动驾驶安全性。LIU[66]等人则利用外部动态磁 场可以操纵扬声器发声这一机理，实现了一种新型磁 注入恶意指令的攻击方法，将常见的扬声器和拾音器 变成了可以利用的物理后门。CHENG[67]等人进一步 开发了一种对抗性语言特征技术来攻击语音识别系统， 该研究开辟了基于语言特征空间的对抗音频攻击新方 向。这类研究大幅降低了通过视频、音频攻击的成本， 提高了攻击的隐蔽性和可持续性。

当视觉攻击与图像识别认证系统耦合或注入式声 音指令攻击与声纹身份识别系统耦合时，有可能在隐 蔽条件下突破身份认证系统，进而攻陷这个Agent并以 此为跳板继续攻击其他Agent，然后利用Agent间信任 链实现权限提升，在Agent间发起横向渗透攻击。在控 制足够多个Agent之后，甚至可以逐步植入后门，实现 模型寄生，此时就可以使多种攻击方式绕过系统的防 御。在LLM的统一调度下，持续侦测和长期潜伏的成 本将极大下降，成功实现时空协同类攻击（如隐私窃 取和熵增攻击）的可能将逐渐增大，这将给多智能体 系统带来更为严重的安全威胁。

从攻击链来看，新型跨域攻击也必须经过侦察识 别、初始入侵、横向移动、持久驻留和任务执行5个阶段， 在最终破坏性任务执行之前打断这个攻击链路即可实 现有效防御。从攻击机理来看，新型攻击首先需要利 用或创造一类漏洞，然后实现恶意指令的注入攻击。

<!-- page: 12 -->

要防御这类攻击，可以采用零信任策略和多维认证机 制，如综合采用声纹识别、图像识别和密钥认证方式， 就可以大幅度提高注入攻击的难度，提高系统安全性。

## 3.2多智能体系统安全架构演进

早期基础阶段（1990年—2000年）的多智能体系统 主要应用在工业自动化领域，由于工作环境多为封闭系 统，其安全风险较小，主要任务是保障智能体之间通信 的准确性和可靠性。安全架构主要采用中心化信任模型， 依赖中央权威或可信第三方实现安全控制[68]，通过普通 加密信道防止数据窃听和篡改，适用于封闭环境。随着 多智能体系统应用范围逐步拓展，其安全架构开始进入 分布式共识阶段（2000年—2010年），该阶段的多智能体 系统架构主要采用BFT架构和信任协商框架[69]。随着网 络技术的快速发展，接入多智能体系统的智能体数量迅 速提高，且移动智能体数量显著增多。为提高系统的安 全性和可用性，多智能体系统的安全架构开始进入去中 心化自治阶段（2010年—2020年)，在技术上开始利用 区块链不可篡改性和智能合约[70]自动化执行安全策略。 当前，随着深度学习、神经网络技术的成功应用，多智 能体系统的安全架构开始进入智能协同防御阶段（2020 年至今)，该阶段为避免数据集中泄露风险，多采用分 布式训练全局安全模型的联邦学习安全框架[71]。为提 高应对威胁的响应速度和能力，多采用智能体协同学习 技术来优化防御策略。

随着大模型的发展和多智能体系统规模的迅速扩 展，系统安全架构设计必然要沿着智能化、轻量化、 隐私优先、抗量子加密趋势演进。当前业界将多维安 全措施，组成多层自适应弹性安全架构。第一层安全 措施是智能体接入系统时需通过身份认证，在获得最 小权限时始终保持零信任。第二层安全措施是中间智 能体利用联邦学习等人工智能手段实时分析设备行为 指纹，开展入侵检测和信誉评估，并依据威胁情况自 动触发冗余节点切换。第三层安全措施是采用完全同 态加密（Fully Homomorphic Encryption，FHE）与可信 执行环境（Trusted Execution Environment，TEE）一起

工作，以确保处理中的数据"可用且不可见"。确保智 能体间通信安全和数据隐私安全。第四层安全措施是 物理安全，采用自修复硬件模块（如IBM原子级忆阻 器)实现硬件级容错，并通过软件层加密形成深度防御。 融合多维安全措施的自适应弹性多智能体系统架构组 成示意图如图2所示。

图2自适应弹性多智能体安全架构组成示意图

<!-- image -->

在内部工作逻辑上，多智能体系统需要有机协调 传感器数据、入侵检测分析、信誉权重更新、加密策 略调整、冗余资源调度和认证强度适配的动态反馈， 才能最大限度保证系统安全。

## 4结束语

多智能体系统的安全性本质上是高维动态博弈空 间中的纳什均衡求解问题，其复杂度随节点数呈超线 性增长，当前技术尚未突破"安全-效能-能耗"三角 约束的帕累托前沿。

在理论方面，需要在求解最优防御策略方面取得 突破，提高处理不确定攻击模式的能力。在密码算法 方面，进一步优化抗量子攻击的密码算法，推动量子 密钥分发（Quantum Key Distribution，QKD）与多智能 体系统融合，构建信任网络。

在技术方面，构建"感知-决策-进化"动态防御 体系，集成传感器（物理层）、协议指纹（网络层）、 行为熵值（应用层）的多模态数据，构建威胁态势超 图模型（HyperGraph-TS)，持续优化防御策略，提升 响应速度。

<!-- page: 13 -->

在创新性研究方向上，建议推动学科交叉融合， 如研发神经形态安全芯片提升硬件安全，基于人工智 能自学习能力，来提升入侵检测能力，并模仿人类社 会建立社会动力学模型来预判群体智能涌现的意外安 全风险等。

## 参考文献：

[1] BALAJI P G, SRINIVASAN D. Innovations in Multi-Agent Systems and Applications-1[M]. Heidelberg: Springer, 2010.

[2] DORRI A, KANHERE S S, JURDAK R. Multi-Agent Systems: A Survey[J]. IEEE Access, 2018, 6: 28573-28593.

[3] BO Jianxiong, ZHAO Xu. Vehicle Edge Computing Task Offloading Strategy Based on Multi-Agent Deep Reinforcement Learning[EB/OL]. (2025-03-05)[2025-05-10]. https://link.springer.com/article/10.1007/ s10723-025-09800-x#citeas.

[4] CHEN Jie, ZHANG Zequn, WANG Liping, et al. Self–Adaptive Production Scheduling for Discrete Manufacturing Workshop Using Multi— Agent Cyber Physical System[EB/OL]. (2025-03-26)[2025-05-10]. https://www.sciencedirect.com/science/article/abs/pii/S0952197625006384. [5] CHENG Yuheng, ZHAO Huan, ZHOU Xiyuan, et al. A Large Language Model for Advanced Power Dispatch[EB/OL]. (2025-0315)[2025-05-10]. https://doi.org/10.1038/s41598-025-91940-x.

[14] JIN Zengwang, JIANG Lingyang, DING Junyi, et al. A Review of Research on Industrial Control System Security[J]. Netinfo Security, 2025, 25(3): 341-363.

金增旺，江令洋，丁俊怡，等．工业控制系统安全研究综述].信 息网络安全，2025，25（3）：341-363.

[15] JAIN G, SOLOMON J N R. Taxonomy of Multi-Agent Systems Attacks and their Defense Tactics in Certifying Security of Cyber Physical Systems[C]//IEEE. 2023 International Conference on Advances in Computation, Communication and Information Technology (ICAICCIT). New York: IEEE, 2023: 648-652.

[16] LI S C, HUANG Y, TAI B C, et al. Using Data Mining Methods to Detect Simulated Intrusions on a Modbus Network[C]//IEEE. 2017 IEEE 7th International Symposium on Cloud and Service Computing (SC2). New York: IEEE, 2017: 143-148.

[17] ZHANG Tianyu, YANG Guanghong, YE Dan. Asymmetrical Vulnerability of Heterogeneous Multi-Agent Systems under False-Data Injection Attacks[EB/OL]. (2024-10-22)[2025-05-10]. https://www. sciencedirect.com/science/article/pii/S0005109824004412.

[18] ROCHER L, TOURNIER A J, YA D M. Adversarial Competition and Collusion in Algorithmic Markets[J]. Nat Mach Intell, 2023, 5: 497–504. [19] MATT T, BHARANIDHARAN S, SAMI A, et al. A Review of Threat Modelling Approaches for APT-Style Attacks[EB/OL]. (202101-16)[2025-05-10]. https://www.sciencedirect.com/science/article/pii/ S2405844021000748.

[6] SHITHARTH S, ALSHAREEF A M, KHADIDOS A O, et al. A Conjugate Self-Organizing Migration (CSOM) and Reconciliate Multi— Agent Markov Learning (RMML) Based Cyborg Intelligence Mechanism for Smart City Security[EB/OL]. [2025-05-10]. https://pubmed.ncbi.nlm.nih. gov/37735185/.

[7] DING Lifu, YAN Gangfeng. A Survey of the Security Issues and Defense Mechanisms of Multi-Agent Systems[J]. CAM Transactions on Intelligent Systems, 2020, 15(3) : 425-434.

丁俐夫，颜钢锋．多智能体系统安全性问题及防御机制综述J].智 能系统学报，2020，15（3）：425-434.

[8] Foundation for Intelligent Physical Agents. FIPA ACL Message Structure Specification[EB/OL]. (2002-12-03)[2025-05-10]. http://www.fipa.org/ specs/fipa00061/SC00061G.html.

[9] Foundation for Intelligent Physical Agents. FIPA Abstract Architecture Specification[EB/OL]. (2002-12-03)[2025-05-10]. http://www.fipa.org/ specs/fipaoo001/SC00001L.html.

[10] Foundation for Intelligent Physical Agents. FIPA Agent Management Specification[EB/OL]. (2004-03-18)[2025-05-10]. http://www. fipa. org/ specs/fipa0023/SC00023K.html.

[20] SHAYMAA M K, HAYRETDIN B, TARMO K. Threat Modeling of Industrial Control Systems: A Systematic Literature Review[EB/OL]. (2023-10-27)[2025-05-10]. https://www.sciencedirect.com/science/ article/pii/S0167404823004534.

[21] KANYAMEE K, SATHITWIRIYAWONG C. High-Availability Decentralized Multi-Agent Key Recovery System[C]//IEEE. 2009 Eighth IEEE/ACIS International Conference on Computer and Information Science. New York: IEEE, 2009: 290-294.

[22] MANI A K, ADEDAYO O M. Dynamic Calculation of Password Salts for Improved Resilience Towards Password Cracking Algorithms[C]//IEEE. 12th International Symposium on Digital Forensics and Security (ISDFS). New York: IEEE, 2024: 1-6.

[23] BACHTIAR M M, DITANAYA T H, WASISTA S, et al. Security Enhancement of AES Based Encryption Using Dynamic Salt Algorithm[C]// ICAE. 2018 International Conference on Applied Engineering (ICAE). Amsterdam: Elsevier, 2018: 1–6.

[24] YE Qing, HE Junfei, YANG Zhichao. Research Progress in LatticeBased Public-Key Encryption with Keyword Search[J]. Netinfo Security, 2024, 24(6): 903–916.

[11] WU Jiangxing. Cyber Resilience System Engineering Empowered by Endogenous Security and Safety[M]. Heidelberg: Springer, 2024.

叶清，何俊霏，杨智超．基于格的可搜索公钥加密研究进展J].信 息网络安全，2024，24（6）：903-916.

[12] HEDIN Y, MORADIAN E. Security in Multi-Agent Systems[J]. Procedia Computer Science, 2015, 60: 1604-1612

[13] ZHANG Dan, FENG Gang, SHI Yang, et al. Physical Safety and Cyber Security Analysis of Multi-Agent Systems: A Survey of Recent Advances[J]. IEEE/CAA Journal of Automatica Sinica, 2021, 8(2): 319–333.

[25] HASAN H, SALAH T, SHEHADA D, et al. Secure Lightweight ECC-Based Protocol for Multi-Agent IoT Systems[C]//IEEE. The 13th International Conference on Wireless and Mobile Computing, Networking and Communications (WiMob). New York: IEEE, 2017: 1-8.

[26] YAN Yamin, CHEN Zhiyong, VARADHARAJAN V. Consensus of Networked Control Multi-Agent Systems Using a Double-Layer Encryption Scheme[J]. Journal of Automation and Intelligence, 2023(2): 218-226.

<!-- page: 14 -->

[27] VARMA R, MELVILLE C, PINELLO C, et al. Post Quantum Secure Command and Control of Mobile Agents Inserting Quantum-Resistant Encryption Schemes in the Secure Robot Operating System[C]//IEEE. 2020 Fourth IEEE International Conference on Robotic Computing (IRC). New York: IEEE, 2020: 33-40.

[28] ZHANG Jian, LI Lei, LIU Weidong, et al. Multi-Subject Information Interaction and One-Way Hash Chain Authentication Method for V2G Application in Internet of Vehicles[C]//IFIP. 2022 4th International Conference on Intelligent Information Processing (IIP). Heidelberg: Springer, 2022:134-137.

[29] LAU C H, YAN Fan, CHAN S. Effectiveness of Authentication Schemes in the Internet of Things Networks with Different Structural Topologies[C]//ACM. 2023 International Wireless Communications and Mobile Computing (IWCMC). New York: ACM, 2023: 1118-1123.

[30] NABIL T C, OMAR A O, HASSAN E G, et al. Secured Storage of Smart Grid Events: Blockchain Based on Multi Agents Markov Decision Processes[C]//IEEE. 2024 11th International Conference on Wireless Networks and Mobile Communications (WINCOM). New York: IEEE, 2024:1-7.

[31] KAMALAKANTA S, Y. VENU M, RAHUL K, et al. Attention Based Multi-Agent Intrusion Detection Systems Using Reinforcement Learning[EB/OL]. (2021-07-01)[2025-05-10]. https://www.sciencedirect. com/science/article/abs/pii/S2214212621001411.

[32] SREEKANTH V, KAMALAKANTA S, DINESH M, et al. Federated Reinforcement Learning Based Intrusion Detection System Using Dynamic Attention Mechanism[EB/OL]. (2023-09-19)[2025-05-10]. https://www. sciencedirect.com/science/article/abs/pii/S2214212623001928.

[33] ZHANG Chen, LIAN Zhuotao, HUANG Huakun, et al. PCIDS: Permission and Credibility-Based Intrusion Detection System in IoT Gateways[J]. IEEE Internet of Things Journal, 2024, 11(1): 904–913.

[34] USAMA A, MOHAMMAD N, AMNA S, et al. Signature-Based Intrusion Detection Using Machine Learning and Deep Learning Approaches Empowered with Fuzzy Clustering[EB/OL]. (2025-01-11)[2025-05-10]. https://www.nature.com/articles/s41598-025-85866-7.

[35] WANG Jing. Multi Agent System Based Smart Grid Anomaly Detection Using Blockchain Machine Learning model in Mobile Edge Computing Network[EB/OL]. (2024-11-23)[2025-05-10]. https://www.sciencedirect. com/science/article/pii/S0045790624007523.

[36] CHENG Fabin, LIANG Hongjing, NIU Ben, et al. Adaptive Neural Self–Triggered Bipartite Secure Control for Nonlinear MASs Subject to DoS Attacks[J]. Information Sciences, 2023(631): 256-270.

[37] LI Hui, WU Wei, TONG Shaocheng. Adaptive Fuzzy OutputFeedback Secure Consensus Fault-Tolerant Control of Nonlinear MultiAgent Systems Under DoS Attacks[EB/OL]. (2024-11-20)[2025-05-10]. https://link.springer.com/article/10.1007/s40815-024-01898-7.

[38] HU Xiaoyan, LI Yuanxin, TONG Shaocheng. Event-Triggered Secure Control of Nonlinear Multi—Agent Systems Under Sensor Attacks[J]. Journal of the Franklin Institute, 2023(360): 9468-9489.

[39] FAN Na, GAO Yuxin, LI Jialong, et al. Multi-Attack Identification and Mitigation Mechanism Based on Multi-Agent Collaboration in Vehicular Named Data Networking[EB/OL]. (2025-03-25)[2025-05-10]. https:// www.sciencedirect.com/science/article/abs/pii/S138912862500194X.

[40] HUO Shicheng, WU Hao, WU Tiejun, et al. Secure Output Containment of Heterogeneous Multi-Agent Systems against Hybrid Attacks[J]. ISA Transactions, 2024(148): 191-200.

[41] CAVALCANTE R C, BITTENCOURT I I, SILVA A P D, et al. A Survey of Security in Multi-Agent Systems[J]. Expert Systems with Applications, 2012, 39: 4835-4846.

[42] ZHENG Min, WANG Hong, LIU Hong, et al. Survey on Consensus Algorithms of Blockchain[J]. Netinfo Security, 2019, 19(7): 8-24.

郑敏，王虹，刘洪，等.区块链共识算法研究综述J].信息网络安全， 2019,19（7)：8-24.

[43] BENNACEUR J, ZOUAGHI W, MABROUK A. MultiDimensional Trust Model: Towards Multi-Layered Secure Architecture for Enhanced Threat Information Sharing[EB/OL]. (2024-10-17)[2025-0510]. https://doi.org/10.1007/s11518-024-5631-y.

[44] ANAMIKA S, RAJESH K D, ANUPAM K S. Personalized Device Authentication Scheme Using Q-Learning-Based Decision-Making with the Aid of Transfer Fuzzy Learning for IIoT Devices in Zero Trust Network (PDA-QLTFL)[EB/OL]. (2024-07-17)[2025-05-10]. https://www. sciencedirect.com/science/article/abs/pii/S004579062400363X.

[45] WEI Feng, CHEN Zhao, WANG Yin, et al. Security Risk Assessment System for Power Monitoring Systems Based on Zero Trust Architecture[C]// IEEE. 2024 4th International Conference on Computer Science, Electronic Information Engineering and Intelligent Control Technology (CEI). New York: IEEE, 2024: 215-218.

[46] MRABET K, BOUANANI F E, BEN-AZZA H. Generalized Secure and Dynamic Decentralized Reputation System with a Dishonest Majority[J]. IEEE Access, 2023, 11: 9368-9388.

[47] AL-SHAMAILEH M, ANTHONY P, CHARTERS S. Trust and Reputation Management in IoT Using Multi-Agent System Approach[C]// Springer. PRICAI 2023: Trends in Artificial Intelligence. Heidelberg: Springer, 2023: 480-485.

[48] KHANDAIT A U, PATTANSHETTI T R. Lightweight Authentication System Based on Zero Knowledge Proof for IoT Devices[C]//IEEE. 2024 Global Conference on Communications and Information Technologies (GCCIT). New York: IEEE, 2024: 1–5.

[49] AKRAM J, ANAISSI A. DDRM: Distributed Drone Reputation Management for Trust and Reliability in Crowdsourced Drone Services[C]// IEEE. 2024 IEEE International Conference on Web Services (ICWS). New York: IEEE, 2024: 921-931.

[50] KE Changbo, XIAO Fu, CAO Yan, et al. A Group-Vehicles Oriented Reputation Assessment Scheme for Edge VANETs[J]. IEEE Transactions on Cloud Computing, 2024(12): 859–875.

[51] FORTINO G, MESSINA F, ROSACI D, et al. A Trust-Based Team Formation Framework for Mobile Intelligence in Smart Factories[J]. IEEE Transactions on Industrial Informatics, 2020(16): 6133-6142.

[52] MUSHTAQ S U, SHEIKH S, IDREES S M, et al. In-Depth Analysis of Fault Tolerant Approaches Integrated with Load Balancing and Task Scheduling[J]. Peer-to-Peer Networking and Applications, 2024, 17: 43034337.

<!-- page: 15 -->

[53] SUN Huihui, JIANG Hui, ZHANG Long, et al. Multi-Robot Hierarchical Safe Reinforcement Learning Autonomous Decision-Making Strategy Based on Uniformly Ultimate Boundedness Constraints[EB/OL]. (2025-02-18)[2025-05-10]. https://www.nature.com/articles/s41598025-89285-6.

[54] SUN Qinghan, MA Huan, ZHAO Tian, et al. Break down the Decentralization-Security-Privacy Trilemma in Management of Distributed Energy Systems[EB/OL]. (2024-05-27)[2025-05-10]. https://www.nature. com/articles/s41467-024-48860-7#citeas.

[55] YUAN Chengzhi, ZENG Wei, DAI Shilu. Distributed Model Reference Adaptive Containment Control of Heterogeneous Uncertain Multi-Agent Systems[J]. ISA Transactions, 2019, 86: 73-86.

[56] LIU Jinliang, ZHENG Hao, ZHA Lijuan, et al. Secure Consensus for Multiagent Systems with Hybrid Cyber Attacks: A Multi-Round-Robin Protocol-Based Approach[EB/OL]. (2024-06-10)[2025-05-10]. https:// www.sciencedirect.com/science/article/abs/pii/S0020025524007928.

[57] LI Wenyu, SADER M, ZHU Zhibin, et al. Event-Triggered FaultTolerant Secure Containment Control of Multi-Agent Systems through Impulsive Scheme[J]. Information Sciences, 2023(622): 1128-1140.

[58] YANG Zonglin, LING Guang, GE Mingfeng. Secure Impulsive Tracking of Multi-Agent Systems with Directed Hypergraphtopologies against Hybrid Deception Attacks[EB/OL]. (2024-09-09)[2025-05-10].

https://www.sciencedirect.com/science/article/abs/pii/S0893608024006154. [59] PANG Kai, MA Lifeng, BAI Hongyang, et al. Probability-Guaranteed

Secure Consensus Control for Time-Varying Stochastic Multi-Agent Systems under Mixed Attacks[J]. Journal of the Franklin Institute, 2022(359): 2541–2564. [60] MURCIA J M B, CÁNOVAS E, GARCÍA-RODRÍGUEZ J, et al. Decentralised Identity Management Solution for Zero-Trust Multi-Domain Computing Continuum Frameworks[EB/OL]. (2024-08-09)[2025-05-10]. https://www.sciencedirect.com/science/article/pii/S0167739X2400429.

[61] LIU Cong. Application of Security Algorithm in Audit Data Asset Valuation Based on Distributed Machine Learning[EB/OL]. (2023-0518)[2025-05-10]. https://link.springer.com/article/10.1007/s11277-023-

10497-y#citeas.

[62] HOSSAIN M Z, IMTEAJ A. Securing Vision-Language Models with a Robust Encoder Against Jailbreak and Adversarial Attacks[C]//IEEE. 2024 IEEE International Conference on Big Data (BigData). New York: IEEE, 2024:6250-6259.

[63] ZHANG Yingying, JIANG Zhengdan, CHENG Xingkai, et al. A Method of SQL Injection Attack Detection Based on Large Language Models[C]//IEEE. 2024 2nd International Conference on Computer Network Technology and Electronic and Information Engineering (CNTEIE). New York: IEEE, 2024: 154–158.

[64] LIANG Jingguo, YI Ru, CHEN Jicheng, et al. Securing Autonomous Vehicles Visual Perception: Adversarial Patch Attack and Defense Schemes with Experimental Validations[EB/OL]. (2024-05-21)[2025-05-10]. https://ieeexplore.ieee.org/document/10535728.

[65] LU Yantao, REN Haining, CHAI Weiheng, et al. Time-Aware and Task-Transferable Adversarial Attack for Perception of Autonomous Vehicles[J]. Pattern Recognition Letters, 2024(178): 145-152.

[66] LIU Tiantian, LIN Feng, WANG Zhangsen, et al. MagBackdoor: Beware of Your Loudspeaker as a Backdoor For Magnetic Injection Attacks[C]//IEEE. 2023 IEEE Symposium on Security and Privacy (SP). New York: IEEE, 2023: 3416-3431.

[67] CHENG Peng, WANG Yuwei, HUANG Peng, et al. ALIF: LowCost Adversarial Audio Attacks on Black-Box Speech Platforms Using Linguistic Features[C]//IEEE. 2024 IEEE Symposium on Security and Privacy (SP). New York: IEEE, 2024: 1628-1645.

[68] WOOLDRIDGE M, JENNINGS N R. Intelligent Agents: Theory

and Practice[J]. The Knowledge Engineering Review, 1995, 10(2): 115–152. [69] SCHMIDT S, STEELE R, DILLON T S, et al. Fuzzy Trust Evaluation

and Credibility Development in Multi-Agent Systems[J]. Applied Soft Computing, 2007(7): 492–505.

[70] CHRISTIDIS K, DEVETSIKIOTIS M. Blockchains and Smart Contracts for the Internet of Things[J]. IEEE Access, 2016(4): 2292–2303.

[71] PAPADOPOULOS G T, ANTONA M, STEPHANIDIS C. Towards Open and Expandable Cognitive AI Architectures for Large-Scale MultiAgent Human-Robot Collaborative Learning[J]. IEEE Access, 2021(9): 73890-73909.
