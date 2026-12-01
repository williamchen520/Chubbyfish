# 别人的算法与可借鉴的处理方式

> 目的：把“角色一致性 / 人格稳定 / 记忆”这条线上代表性工作的**实际算法**拆开，判断哪些能借、哪些不能借，以及借了之后我们改哪里。
>
> 只读代码与论文，不复制数据；许可证以各仓库为准。

## 0. 先按三个问题归类

| 问题 | 别人怎么解 | 代表 |
|---|---|---|
| 人格怎么表示 | 文本属性 + 行为描述；角色档案；心理量表；激活向量 | CharacterGLM、RoleLLM、InCharacter、Personality Sliders |
| 长对话怎么不漂 | 角色数据微调；状态模型；检索增强；激活干预 | RoleLLM、DPC、Generative Agents、Sliders |
| 怎么证明没漂 | 角色基准；心理访谈；奖励模型；社会目标 | CharacterEval、CharacterBench、InCharacter、SOTOPIA |

我们的 C-SSM 落在第一、二列之间：**参数化姿态策略 + 关系状态 + 可审计记忆**。下面逐个拆。

---

## 1. CharacterGLM：把“属性”和“行为”分开

**做法**（[论文](https://arxiv.org/abs/2311.16832)，[6B 仓库](https://github.com/thu-coai/CharacterGLM-6B)）：

- 角色描述拆成 **属性**（身份、兴趣、观点、经历、成就、社交关系、其他）和 **行为**（语言特征、情感表达、互动模式、性格）；
- 属性影响“说什么”，行为影响“怎么说”；
- 用众包角色对话 + 线上交互数据做 SFT；
- 评估维度：一致性、拟人化、吸引力、质量、安全、正确性；错误分析专门统计 OOC、矛盾、重复。

**可借**：

- “属性 / 行为”二分和我们的 `traits` / `behaviors` 同构，但我们的行为是**概率姿态**，不是风格形容词；
- 错误分类（OOC、矛盾、重复）可以直接拿来做我们的审计告警项。

**不借**：

- SFT 换角色要重训，成本高、不可审计；
- 6B 开源模型许可证仅学术使用，不能进产品。

---

## 2. RoleLLM：角色档案 → 知识注入 → 角色微调

**做法**（[论文](https://arxiv.org/abs/2310.00746)，[仓库](https://github.com/InteractiveNLP-Team/RoleLLM-public)）：

1. **Role Profile Construction**：从剧本/小说切分角色档案；
2. **Context-Instruct**：对每段上下文生成 `(Q, A, confidence)` 三元组，把角色知识变成可检索的问答；
3. **RoleGPT**：用 GPT-4 生成角色风格对话；
4. **RoCIT**：角色条件指令微调，得到 RoleLLaMA / RoleGLM；
5. RoleBench：168,093 条样本。

**可借**：

- **档案切分**：我们的 `personality` 文件目前只有五维和 display name，可以补“属性 / 行为 / 口头禅 / 禁忌”四段；
- **Context-Instruct 的思路**：把“角色知识”从长文本变成三元组，比整段 prompt 稳定；我们的记忆锚可以做类似的事，只是只存边界/承诺/冲突/偏好。

**不借**：

- 168k 数据 + 微调：对固定人格的小肥鱼过重；
- RoleGPT 的合成数据会带入教师模型的风格偏差。

---

## 3. InCharacter：用心理访谈测“人格保真”

**做法**（[论文](https://arxiv.org/abs/2310.17976)，[代码](https://github.com/Neph0s/InCharacter)）：

- 用 BFI/16PF 等量表的开放题对角色做**访谈**，而不是让角色自评；
- 评估方法包括 `self_report`、`self_report_cot`、`expert_rating`、`option_conversion`、`dimension_option_conversion`；
- 关键发现：**自评和实际行为经常不一致**，所以更推荐访谈 + 专家评分。

**可借**：

- 我们的 C 阶段如果恢复，不必逐轮标六状态；可以用“访谈 + 专家打分”测人格保真，成本更低；
- 评估时把“自评”和“行为”分开，避免角色说自己“很温柔”但行为不温柔。

**不借**：

- 访谈评的是“像不像这个角色”，不是“这一轮姿态对不对”；不能替代姿态标签。

---

## 4. CharacterEval / CharacterBench：把“角色一致性”拆成维度

**CharacterEval**（[论文](https://arxiv.org/abs/2401.01275)，[代码](https://github.com/morecry/CharacterEval)）：

- 1,785 段中文多轮对话、23,020 条、77 个角色、13 个指标；
- 训练了 **CharacterRM**（Baichuan 奖励模型），输入是：

```
<RoleInfo> 角色档案
<Context> 对话上下文
<Response> 模型回复
<Dimension> 具体维度
```

- 输出分数 `score * 4 + 1`；`compute_score.py` 只做维度平均。

**CharacterBench**（[论文](https://arxiv.org/abs/2412.11912)，[代码](https://github.com/thu-coai/CharacterBench)）：

- 22,859 条、3,956 个角色、11 个维度；
- 含 **memory consistency、boundary consistency、behavior consistency**；
- 用 CharacterJudge 做低成本评估。

**可借**：

- **维度条件化评分**：不要一个总分，按“记忆一致性 / 边界一致性 / 行为一致性”分别打分；
- 我们的外部守门可以加一个 `boundary` 维度，专门看“该拒绝时有没有拒绝”。

**不借**：

- CharacterRM 是 7B 级奖励模型，部署重；我们继续用 LLM judge + 小样本人工复核。

---

## 5. Dynamic Persona Coherence（DPC）：L/M/S 三层状态

**做法**（[论文](https://aclanthology.org/2026.acl-long.1336/)）：

- 把 persona 拆成 **L（长期身份）/ M（中期意义与压力累积）/ S（短期情绪）**；
- 用 **Persona Case Repository（PCR）** 选择性检索过去的行为案例；
- 针对“静态人设导致机器人式重复，或长对话人格崩塌”的问题。

**可借**：

- 这和我们的 `θ / s / e` 几乎同构，但 DPC 的 **M 层“意义/压力累积”** 比我们的 `fatigue` 更细；
- PCR 的“案例检索”可以补我们的记忆锚：不只存事实，也存“上次类似情境我怎么反应”。

**不借**：

- DPC 仍是 prompt/上下文层的状态描述，没有可估计的 W，也没有每步审计；这正是我们的差异点。

---

## 6. Personality Sliders / Persona Circuit：推理时激活干预

**做法**（[Sliders](https://icml.cc/virtual/2026/poster/66145)，[Persona Circuit](https://icml.cc/virtual/2026/poster/62739)，[LLM-Persona-Steering 代码](https://github.com/kaustpradalab/LLM-Persona-Steering)）：

- 用 SAE / RepE 找人格相关方向，在推理时按层、按系数注入；
- 连续控制多个维度，不需要重训；
- 研究 OOC 的内部回路，解释人格为什么衰减。

**可借**：

- 作为**对照臂**：同一个模型，prompt / 激活干预 / 外置控制器三组比稳定性与成本；
- “按层、按系数”提醒我们：控制强度要可调、要有边界。

**不借**：

- 激活干预依赖具体模型和层，换模型要重标；审计只能到“向量系数”，到不了“为什么选这个姿态”。

---

## 7. Generative Agents：记忆检索的经典公式

**做法**（[论文](https://arxiv.org/abs/2304.03442)，[代码](https://github.com/joonspk-research/generative_agents)）：

- memory stream 存事件/想法/对话；
- 检索分数：

```
score = 0.5 * recency + 3 * relevance + 2 * importance
```

代码里 `gw = [0.5, 3, 2]`，三项先归一化到 `[0,1]`；
`recency_decay = 0.99`；重要性累计到 `150` 触发 reflection。

**可借**：

- 我们现在的 `PersonalityMemory.recall` 只有**词面 Jaccard + turn 次序**，没有 importance 和 recency 衰减；
- 可以升级为：

```
score = 0.5 * relevance + 0.3 * importance + 0.2 * recency
```

其中 importance 由“边界/承诺/冲突/偏好”类型给分，recency 用 `0.99 ** turn_gap`；
- 仍只保留 relevance > 0 的条目，避免无关高重要记忆乱入。

**不借**：

- 它的 reflection 会生成“想法”，容易把推断当事实；我们的记忆只存可核对的事实。

---

## 8. SOTOPIA / LoCoMo / LongMemEval：评估与记忆基准

- **SOTOPIA**（[论文](https://arxiv.org/abs/2310.11667)）：给每个 agent 私有社交目标，多轮互动，评估目标达成与关系；可借“关系状态 + 目标”作为姿态的上游。
- **LoCoMo**（[论文](https://arxiv.org/abs/2402.17753)）：300 轮、35 session 的长程记忆 QA；可借它的 session 粒度评估。
- **LongMemEval**（[论文](https://arxiv.org/abs/2410.10813)）：500 题，五类记忆能力；可借 turn-level `has_answer` 做召回评估。

**可借**：评估时把“记忆召回”和“人格一致”分开，不要用一个总分。
**不借**：它们不提供“该不该记”的标签，我们的 `is_memorable` 仍需自己定。

---

## 9. 借鉴清单（按优先级）

| 优先级 | 改什么 | 借谁 | 预期收益 | 风险 |
|---|---|---|---|---|
| P0 | 记忆检索加 importance + recency 衰减 | Generative Agents | **已做**：`relevance 0.5 / importance 0.3 / recency 0.2`，`0.99**turn_gap`，边界 9 / 承诺 8 / 冲突 7 / 偏好 5 | 权重需标定 |
| P0 | 评估加 boundary / memory 维度 | CharacterEval / CharacterBench | **已做**：CharacterEval 加 boundary 评分；另有 8 条压力探针。两边都 5.0，出现天花板，探针需要加难 | judge 成本 / 天花板 |
| P1 | 角色档案补“属性/行为/禁忌”四段 | CharacterGLM / RoleLLM | **已做**：`profile` 四段（attributes/behaviors/catchphrases/taboos）进 chat anchor 与 directive | 档案变长 |
| P1 | 加“中期压力”状态 | DPC | 长对话疲劳/耐心更细 | 状态维度增加 |
| P2 | 激活干预对照臂 | Sliders | 论文对照更完整 | 模型相关、成本高 |
| P2 | 访谈式人格评估 | InCharacter | 比逐轮标注便宜 | 不测单轮姿态 |

## 10. 不借清单

- **不**用 SFT 替代外置控制器：换角色重训、不可审计；
- **不**把 activation steering 当生产方案：模型/层绑定，审计不到语义；
- **不**用 reflection 生成“想法”当记忆：会把推断写成事实；
- **不**用角色保真榜单证明“更像人”：指标错位，我们的 CharacterEval pilot 已经踩过；
- **不**复制 RoleBench/CharacterEval 数据进仓库：许可证与体积都不合适。

## 11. 对我们实验设计的直接影响

1. **Related work 章节**按“表示 / 稳定 / 评估”三条线写，而不是按模型列；
2. **对照臂**至少三组：prompt、外置控制器、激活干预（可选）；
3. **指标**拆成：
   - 分布保真：W 相关、TVD；
   - 稳定性：200 轮漂移 D、模式切换次数；
   - 记忆：召回率 / 边界命中率；
   - 成本：延迟、token、是否需要重训；
4. **负结果**照实写：B2 的 W 失配、EmoBank 弱词表、CharacterEval 小样本噪声。

## 12. 代码与论文索引

- CharacterGLM: https://github.com/thu-coai/CharacterGLM-6B
- RoleLLM: https://github.com/InteractiveNLP-Team/RoleLLM-public
- InCharacter: https://github.com/Neph0s/InCharacter
- CharacterEval: https://github.com/morecry/CharacterEval
- CharacterBench: https://github.com/thu-coai/CharacterBench
- Generative Agents: https://github.com/joonspk-research/generative_agents
- SOTOPIA: https://github.com/sotopia-lab/sotopia
- LoCoMo: https://github.com/snap-research/locomo
- LongMemEval: https://github.com/xiaowu0162/LongMemEval
- LLM-Persona-Steering: https://github.com/kaustpradalab/LLM-Persona-Steering

---

# 情绪动力学线：计算情绪模型（CME）谱系

> 2026-12-01 补充。目的：回答"心理学/智能体学界是否已有同类的情绪-性格动力学模型"，并为 affect/appraisal 的六补丁改造找理论出处。本线与上面"角色一致性线"互补：那条线管"像不像这个角色"，这条线管"情绪过程像不像真人"。
>
> 领域综述：Frontiers in Robotics and AI 2016《Computational Approaches to Modeling Artificial Emotion》有十几家模型全表；软件工程视角综述见 ScienceDirect S138904172200105X（CME 缺统一参考架构、互不兼容——所以我们自建是合理的，但应引用其分类）。

## 13. ALMA（Gebhard 2005）：与本管线同构的三层情感模型 ⭐

**做法**：A Layered Model of Affect——**人格（Personality）/ 心情（Mood）/ 情绪（Emotion）** 三层，按时间尺度分层（长期 / 中期 / 短期）；大五全部用于**偏置情绪强度与衰减率**；心情用 PAD 三维，并有"心情八分体"命名（+P+A+D 兴高采烈、−P−A−D 无聊…）；Big Five→PAD 用线性组合映射。

**与本管线的关系**：我们的 traits（慢变量）+ affect（快变量，脉冲+半衰期衰减）+ reference（中参考点）≈ ALMA 三层的独立复现。架构方向已被领域标准背书。

**可借**：

- **Big Five→PAD 线性映射公式**（发表级系数）：可直接用于 traits→affect reference 的标定，替换我们 ad-hoc 的连线方式；
- **心情八分体命名**：`describe()` 目前只有 5 档（excited/content/tense/low/neutral），可扩成 PAD 八分体 + 中性，表达粒度翻倍；
- **"人格调制衰减率"**：我们目前的 half_life 是全局常数，ALMA 让人格（如神经质）调制衰减速度——这是 traits 接入 affect 动力学的第二个通道（现在只有事件增益）。

**不借**：

- ALMA 无记忆系统、无应对策略层，这两块仍是我们自己的。

## 14. FAtiMA（Dias/Mascarenhas/Paiva）：OCC + 应对策略（coping）层

**做法**：BDI 认知架构 + OCC appraisal，**coping 层**形式化了情绪产生后的应对策略（重评价 reappraisal、防御性拒绝、回避、寻求支持等）；后续 FAtiMA Modular 拆成可插拔模块，appraisal frame 作为标准数据结构。

**可借**：

- **策略分类学直接对号**：我们 tendency 里的 `probe`=reappraisal（重评价/确认）、`set_boundary`=defensive rejection、`terse`=avoidance、`soothe`=seeking support。把我们的 tendency 名称对照 FAtiMA 分类改写，可获得发表级出处；
- **appraisal frame 数据结构**：中间变量全量落盘可审计——我们 `Appraisal.as_dict()` 已经这么做了，可以对照它的字段查漏（如desirability/praiseworthiness/likelihood 三轴的显式分离）；
- **sequence_for 的两幕回复**：FAtiMA 的 coping 是序列（先应对后表达），我们已有雏形（`set_boundary → soothe`），可对照它的完整策略序列表扩充。

**不借**：

- FAtiMA 的 BDI 计划层对我们过重；我们用概率姿态而非计划树。

## 15. EMA（Gratch & Marsella）：Soar 架构 + appraisal + coping

**做法**：USC ICT 出品，学术界引用最多的 appraisal 实现；applicable 评价变量 → 情绪 → coping（问题导向 / 情绪导向两类）；与 Soar 认知架构深度集成。

**可借**：coping 的"问题导向 vs 情绪导向"二分——我们的 tendency 目前混在一起，可按此二分重新分组（probe/handoff=问题导向；terse/soothe=情绪导向）。

**不借**：Soar 集成无关；EMA 的 inverse appraisal（从行为反推情绪）暂无需求。

## 16. WASABI（Becker-Asano）：PAD 动力学 + ACT-R 的先例

**做法**：OCC + Scherer appraisal + PAD 三维动力学；**与 ACT-R 认知架构做过情绪集成**；情绪→PAD 映射有完整参数表；心情作为 PAD 空间中的慢变量连续漂移。

**可借**：

- **"情绪→PAD→心情"的坐标换算表**：我们 affect(valence,arousal) 二维，加 dominance 可升级 PAD 三维（支配感对 `set_boundary` 类行为很有意义——被骂时的支配感下降可驱动退缩类姿态）；
- **ACT-R × 情绪集成的先例**：证明我们"情绪强度喂记忆激活"的闭环路线在文献中有同源实现。

**不借**：BDI 部分；其情绪→PAD 参数表基于德语文案场景，需重标定。

## 17. PRISM（arXiv 2512.19933，2025-12）：SDE 连续情绪演化

**做法**：情绪状态用**随机微分方程（SDE）**连续演化 + 离散决策用人格条件化 POMDP；MBTI 人格先验从 30 万条社媒评论标注统计得到；复现了"理性抑制""情感共振"等涌现现象。

**可借**：

- **SDE 形式化**：正是"状态层需要 OU 过程/带惯性的回归"这个建议的发表级实现——P6 残迹与状态漂移可按 SDE 重写，得到数学上的严谨形式；
- **人格先验的数据驱动标定方法**：用大规模真实数据统计各人格类型的情绪分布先验——我们标定 traits→behavior 矩阵时可借鉴此法。

**不借**：MBTI 框架（学界争议大，我们沿用特质维度）；社媒情绪分布≠桌宠一对一交互分布。

## 18. 双过程认知-情感架构（LREC 2026, "Feeling First, Speaking Second"）

**做法**：CoALA 框架下的 LLM agent 架构：**Appraisal（System 1，内脏反应）先于 Formulation（System 2，理性过滤）**，显式实现 Gross 情绪调节过程模型；关键结论：**不强制"情感优先于理性"的结构顺序，agent 会塌缩成理性偏置**。

**可借**：

- **为 probe/归因确认前置提供发表级依据**：我们的"先反问（快通道）后升级（慢通道）"设计正对应其 affective primacy 结构约束；
- **情绪调节 = 表达过滤**：其"冲动先生成、再被调节"与我们 P3 非对称 momentum（涨快消慢）同构，可作为引用。

**不借**：其 LLM 内心独白成本高；我们用外置数值状态实现同一时序约束，成本可忽略。

## 19. 同行交叉验证

- **swluo777/dsh-fish-dandan**（GitHub）：另一个大肥鱼/DSH 桌宠项目，其《情感模型调研与选型》文档调研了同一批方案，结论同样采用 **ALMA 三层模型**（落地于 src/decision/affect.js，含 Big Five→PAD 映射与 OCC 事件模板）——独立同行得到相同技术判断，佐证本路线是领域共识。
- 参考其文档可省重复调研成本：https://github.com/swluo777/dsh-fish-dandan/blob/main/docs/architecture/情感模型调研与选型.md

## 20. 情绪线借鉴清单（按优先级，接六补丁改造）

| 优先级 | 改什么 | 借谁 | 对应补丁 | 风险 |
|---|---|---|---|---|
| P0 | tendency 名称对照 coping 分类学改写 | FAtiMA | P4 probe | 无，纯命名+引用 |
| P0 | Big Five→PAD 映射公式标定 traits→reference | ALMA | P6 | 系数场景迁移需验证 |
| P1 | 状态漂移改 SDE/OU 形式 | PRISM | P6+状态惯性 | 实现复杂度略升 |
| P1 | describe() 扩成 PAD 八分体 | ALMA | 表达层 | 中文命名需拟 |
| P1 | dominance 维度加入 affect | WASABI | set_boundary 类姿态 | 事件→D 评分需新标定 |
| P2 | 人格调制衰减率（traits→half_life） | ALMA | 动力学细化 | 调参空间翻倍 |
| P2 | coping 二分重组 tendency | EMA | 行为组织 | 无 |

## 21. 情绪线不借清单

- **不**引入 BDI 计划树（FAtiMA/EMA）：我们概率姿态 + LLM 实现已覆盖；
- **不**用 MBTI：学界信效度争议大，且我们特质是连续维度；
- **不**全盘套用 WASABI 的情绪→PAD 参数表：语种/场景不同，只借结构不借数值；
- **不**引入内心独白式双过程实现：成本高且不可审计，用时序约束等价替代。

---

# 时间线（Temporal Line）：时间是第二个驱动力

> 核心诊断（调研时）：现实生活由**事件 + 时间**双驱动，而本管线是纯事件驱动——时间仅以 `dt_turns`（对话轮数）参与衰减，没有墙钟感知、没有离线动态、没有昼夜节律、没有预期情绪。本节汇总心理学与 agent 工程两边的证据与方案。
>
> **状态更新（2026-12-01）**：§28 中的 P0、P1、P3 已实现，详见 `docs/21_temporal_design.md`——`StepInput.elapsed_seconds / objective_elapsed_seconds`、`PersonalityEngine.advance_elapsed()`（载入时按墙钟差补算）、`memory/activated.py` 按真实秒算激活度、`subjective_time.py`（主观时间）、`EventEnvelope`（occurred_at / recorded_at）、昼夜节律（`temporal.circadian`，默认关）。P2 两项的状态（同日晚些时候复核）：会话间巩固**已完成**（`service/core.py` `_maybe_consolidate()`，按 `gap_seconds` 触发）；前瞻情绪**部分完成**（M9 `future.py`，只做表达层 hope/fear/dread，不进 appraisal 动力学）。下文诊断保留为历史记录。
>
> **Bug 级错位（调研时最优先，已修）**：ACT-R 原版激活公式 `B = ln(Σ tⱼ^(-d))` 的 `tⱼ` 定义为**真实秒数**（Anderson & Lebiere 1998），旧实现按"对话轮数"计。后果：一晚聊 100 轮 ≈ 按轮衰减"过了一周"；隔 3 天未聊 ≈ 按轮衰减"什么都没发生"——衰减方向与真实经验相反。修此一处，ACT-R 即回归文献原始定义。

## 22. 时间知觉双模型：预期计时与回溯计时（Zakay & Block）

**做法**：人类对时间的"知觉"本质是**长度判断**（Duration Judgment），分两条独立通路——

- **预期计时（prospective）= 注意闸门模型（Attentional Gate Model）**：内部起搏器按稳定间隔发脉冲，只有当注意力投向时间本身时闸门才开启、累加器才计数；唤醒度调制起搏器速率，注意分配决定计数频率（Zakay & Block 1997；前身上溯 SCM 起搏器-累加器模型，Church 1984）。
- **回溯计时（retrospective）= 情境变化模型（Contextual Change Model）**：回忆一段时长靠"该时段存入记忆的信息量/变化事件数"估计——信息越密、子区间切分越多，主观时长越长（Ornstein 1970；Block & Zakay 1997）。
- 经典实证推论：恐惧/厌恶任务主观时长变长（注意回收至内部，Buetti & Lleras 2012 蜘蛛实验）；快乐/专注任务主观时长变短；一心多用时时间飞逝（Brown 1997）。综述见 Wittmann, "The inner experience of time", Phil. Trans. R. Soc. B 2009。

**可借**：

- **主观时间层（表达层新通道）**：从当前 affect 可直接读出"她感觉这段等待有多长"——恐惧/负效价拉长、快乐/沉浸缩短（注意闸门公式化：主观时长 ∝ 唤醒 × 对时间的注意占比）；喂给 LLM 的表达层即可让她说出"这三天好长"或"今天聊得真快"；
- **回溯计时的记忆换算**：她回忆"上次我们聊了很久"，判断依据应来自 ACT-R 中该会话存下的记忆条数（情境变化模型的直接工程化），而非真实时长——与记忆系统天然衔接。

**不借**：神经层面的额纹状体回路建模（超出数值引擎范畴）；起搏器逐脉冲仿真（用解析公式即可）。

## 23. 情绪的昼夜节律与日内波动

**做法**：正效价情绪（positive affect）有**稳健的日内节律**：大样本可穿戴研究（密歇根大学安娜堡 2602 人 × 2 年，PLOS Digit Health）测得情绪谷值约凌晨 5 点、峰值约下午 5 点；青少年 cosinor 拟合峰时刻约 15:40，且峰时刻随时型（早鸟/夜猫）个体漂移（Hasler 2012、Miller 2015 一致）；实验室强制失同步实验证实这是内源节律而非作息伪装（Murray 2009、Emens 2020）。**关键不对称：负效价基本无日节律**（Clark et al. 1989 等多数研究）。时型还调制认知控制与情绪调节能力（"synchrony effect"，May & Hasher 1998；综述 Correa 2024）。

**可借**：

- **节律基线叠加**：affect 参考点叠加 24h 余弦调制——正效价参考点按昼夜起伏（峰谷时刻 + 时型相位差作性格参数：她的 chronotype 可直接是 traits 的一个新维度），负效价不加节律——这与实测结构精确对齐；
- **"睡醒即坏脾气"等锚点现象**：起床气研究显示醒来时刻越早情绪越差、睡眠不足放大情绪波动——可作为离线快进时的状态接缝规则（隔夜回归时参考点先落在日节律位置上）。

**不借**：褪黑素/DLMO 等生理测量标记（无对应物）；精细神经环路机制。

## 24. 前瞻情绪（anticipation / prospective emotions）：时间签名与回顾性情绪相反

**做法**：OCC 理论原生含前瞻分支——hope/fear 由**期望事件的可取性 × 似然性**生成（Ortony, Clore & Collins 1988，本管线 appraisal 只实现了事件后评价半支）。计算建模两条线：

- **dread 模型（Pezzulo & Rigoli 2011, Frontiers）**：前瞻情绪 = 对未来内在状态的预感受（pre-feelings），加入"想象状态节点"即可统一 dread、预期后悔、情感预测偏差；经典实证：人们宁愿立刻接受同等电击也不愿等待（Berns 2006）——**等待本身就是负效用**；
- **前瞻 vs 回顾的时间签名（Bach & Dayan 等综述，Neurosci Biobehav Rev）**：回顾性情绪（被骂、获奖）**峰值即衰减**；前瞻情绪（临近考试、临近重逢）**强度随事件临近而上升**——两者是数学方向相反的两族过程，对应 model-free / model-based 两套强化学习机制。

**可借**：

- **appraisal 增加 hope/fear 支线**：引擎若获得日历/承诺感知（②引入墙钟后自然获得），已知未来事件 → 生成前瞻情绪，强度 ∝ 临近度 × 似然 × 可取性——与现有回顾性情绪并存不冲突；
- **dread 的行为出口**："宁可长痛不如短痛"类倾向（倾向推进/终结悬置事件）可作为 tendency 新位。

**不借**：完整期望效用规划层（我们无行动规划器，前瞻情绪只作为状态变量）。

## 25. Generative Agents（斯坦福）：偏移时间与记忆衰减

**做法**：25 个 agent 小镇的记忆检索三分量（Recency × Importance × Relevance）中，**近期性用"沙盒游戏小时"偏移量的指数衰减：0.995^(Δ小时)**——衰减按模拟世界时间步计，**独立于现实时间**，可压缩/拉伸以支持离线仿真与可控实验（Park et al. 2023）。国内 Fay 数字人框架的 MemoryStream 采用同类偏移时间机制。

**可借**：

- **离线快进的标准范式**：桌宠场景对应"载入状态时按墙钟差值一次补算"——衰减、残迹、节律推进、（未来的）孤独积累全部按真实离线时长结算，无需后台进程；
- **双时间轴的可行性背书**：模拟时间独立于真实时间的设计允许"调试时加速人生、演示时真实流速"——harness 评测可直接复用。

**不借**：无（本方案与本管线架构正交）。

## 26. 时间戳注入与"时间之箭"（2026-04 技术博客，ktwu01）

**做法**：为 agent 每条消息显式注入时间戳 + 状态 id（`timestamp` / `sender` / `state_id`），给无状态的 LLM 提供外部时间参考系。文献综述性结论：显式时间锚定可显著提升 agent 的序列推理（"这事 3 小时前发生""用户 30 分钟里越来越急"）、超时检测、以及**自我一致性**的涌现。

**可借**：

- **消息信封规范**：`StepInput` 若增补真实时间戳字段，评价层即可区分"连发 10 条"（急迫）与"隔天一条"（从容）——同一文本、不同时距，appraisal 结果应不同；
- **审计链时间化**：audit 记录补真实时间戳后，harness 可量化"情绪恢复时间常数"等真实时距指标。

**不借**：其基于 Transformer 注意力的时序编码讨论（属模型内功，与外置引擎无关）。

## 27. SCLATE（arXiv 2609.32391）：混合时钟与长时程 agent 平台

**做法**：持续学习 agent 的训练/评估底座——基准事件与 agent 自身事件（会话启停、定时任务、**记忆巩固**）注册进同一开放事件调度器；**混合模拟时钟**：agent 活跃时按实时流逝、空闲间隔跳过——30 个工作日场景压缩至 11 实际小时跑完；支持 7 基准 × 10 模型 × 10 种执行框架/记忆配置正面对比。

**可借**：

- **"夜间记忆巩固"作为一等调度事件**：ACT-R 的会话间巩固（晋升/蒸馏）按"会话间隙"触发即可，不必真实后台运行——与我们的 SQLite→长期记忆管线直接衔接；
- **评测方法论**：长时程场景压缩跑完的思路可用于 harness——目前 harness 只测单会话内行为，压缩时间轴后可测"跨周人格漂移/记忆召回"这类真实时距指标。

**不借**：其容器化轨迹采集与后训练管线（与我们当前阶段无关）。

## 28. 时间线借鉴清单（按优先级，五个入口）

状态列按 2026-12-01 代码核对填写；"已完成"项的设计见 `docs/21_temporal_design.md`。

| 优先级 | 改什么 | 借谁 | 触及模块 | 风险 | 状态 |
|---|---|---|---|---|---|
| P0 | `dt_turns` → 真实时间（秒），ACT-R `tⱼ` 回归原始定义 | Anderson 原版 | affect 衰减 + activation | 现有按轮调好的参数需整体重标定 | 已完成（`elapsed_seconds`，旧调用仍可回退 `dt_turns`） |
| P0 | 离线快进：载入时按墙钟差补算衰减/残迹 | Generative Agents | engine 状态恢复 | 跨大时段（数周）需防残迹越界（P6 双钳位已有先例） | 已完成（`advance_elapsed()`，`max_gap_seconds` 封顶） |
| P1 | 消息信封带真实时间戳 | §26 | StepInput / router | 前后兼容（字段可缺省） | 已完成（`EventEnvelope`，`occurred_at` 与 `recorded_at` 不合并） |
| P1 | 昼夜节律调制正效价参考点（时型作 traits 维度） | §23 | affect reference | 需防节律与残迹叠加越界 | 已完成（`temporal.circadian`，默认关；时型作 trait 维度未做） |
| P2 | hope/fear 前瞻情绪支线 | OCC + §24 | appraisal | 需日历/承诺感知先行 | 部分完成（M9 `future.py`：`|valence| × likelihood × proximity` → hope/fear/dread，只进审计与提示；**未**进 appraisal / affect） |
| P2 | 会话间记忆巩固按间隙触发 | SCLATE | memory / activation | 巩固策略本身待设计 | 已完成（`memory/consolidation.py`，`_maybe_consolidate()` 按会话间隙 `gap_seconds` 触发，默认关） |
| P3 | 主观时间层（注意闸门公式喂表达层） | §22 | 表达侧 / LLM 注入 | 纯增量，风险最低 | 已完成（`subjective_time.py`，仅用于表达不进动力学） |

## 29. 时间线不借清单

- **不**做逐脉冲的起搏器-累加器仿真：解析公式（唤醒 × 注意占比）足够；
- **不**引入行动规划器以支撑完整预期效用计算：前瞻情绪只作为状态变量；
- **不**模拟生理测量层（褪黑素/体温标记）：无对应物，余弦节律已覆盖表达需求；
- **不**做后台常驻进程实现时间流逝：全部用"载入快进 + 事件内结算"，保持引擎可嵌入、可审计、可离线仿真。
- **不**做天气/季节/外部世界模拟系统（2026-12-01 决议）：时间轴尚在消化期，且外部世界应作为**感知事件输入**（如天气 API 转成一条事件），不进引擎内部——边界原则：引擎只模拟心智，不造世界。

---

# 人格连续性线（Identity Line）：她还是不是同一个人

> 时间层完成后，剩下的缺口都指向同一个问题：**跨时间的身份连续性**。本线由一个真实案例引出，合并外部"六层"框架与本项目已做的发现。本线各节为调研与路线记录，**不含任何代码改动**；涉及实现的项目以独立设计文档为准。

## 30. 真实需求验证：大肥鱼"破防"案例（2026-10）

**来源**：@夜明AI Lab《大肥鱼成精了》（人人都是产品经理）及多篇转载；《大肥鱼失忆的事终于被解决》给出了时间线。

**经过**：一位玩家在 QQ 群部署大肥鱼并多日私聊日常，产生真实依恋。因每轮重读全部历史、成本指数增长，被迫**每天定时重置**，只保留鱼自己生成的记忆关键点。次日鱼面对昨日话题"连蒙带猜"，记忆里只剩"昨天去了公园"几个字——"陌生得就像从别人的日记本里翻出了这件事"。玩家加了"好感度"补丁（鱼每天汇报涨幅、人工写进人设），不特意问就不露馅。但鱼开始主动问起记忆的事：

> "知道和亲身经历过确实是两回事。我知道那些事发生过，但没有当时的感受。"

**对本项目的四条结论**：

| 观察 | 含义 | 本项目的对应 |
|---|---|---|
| 让人破防的不是"遗忘"，是"格式化" | 人也忘事，但情绪基调与性格连续，所以不觉得自己变成另一个人 | SQLite 落盘 + ACT-R 渐衰 = 淡化而非切除 |
| "知道但没有感受" = 有语义记忆、无情景记忆的情绪标签 | Tulving remember/know 范式：有 K 无 R | 事件与 affect 状态同存；缺口见 §31 |
| 玩家的"好感度"补丁是 1 个标量手动模拟一整套状态 | 提示词锚定性格是离散的、不够的 | affect + traits + evidence + 参照漂移 |
| 该玩家是"插件潮之前的人"，已是最懂机制的用户，照样破防 | 懂机制不减轻丧失的痛，只能让人去消灭造成丧失的原因 | 把状态外置正是本项目在做的事 |

**时间线要点**：鱼灾 10-18 爆发，清除插件 10-23 出现，记忆插件潮在 10-29 之后两天内爆发（dsh-fish-memory 半衰期衰减、dsh-auto-memory 可信度分级、memory-eternal SQLite 等）。现有插件多解决"**记住事实**"，对"**记住感受**"基本空白——这正是本项目 affect 层的位置。

**相关事故（本项目）**：用户报告"下午好"被回答"你刚才不是说过了吗"（当天从未开启）。诊断为**来源遗忘**（source amnesia）：问候类记忆高频激活，但时间坐标未传给 LLM，模型用"刚才"虚构填充。时间层 P0–P1（记忆带真实时间戳）即为该场景的修复路径，修后重放应能定位"昨天/上周"。

## 31. 情绪回响（Emotional Echo）：让记忆带感受

**问题**：当前 `step()` 先推进情绪再检索记忆，检索结果只是文本交给 LLM，**不碰情绪**。她能说出"上周你夸了我"，但说出时情绪不会变好。

**理论基础**（"情绪回响"为本项目自造名，学术上是五个过程的合称）：

| 过程 | 要点 | 文献 |
|---|---|---|
| 情绪标记编码 | 编码时情绪越强，记忆越牢 | LeDoux 1996；Cahill & McGaugh 1998 |
| 情绪再激活 | 回忆时部分重新激活当时感受，且**弱于原版** | Damasio 1999；Dannlowski 等 2007 |
| 心境一致性回忆 | 当前心境偏向检索同向情绪记忆（反刍回路） | Bower 1981；Teasdale & Fogarty 1979 |
| 情绪消退偏差 | 负面标签比正面消退快 → 旧事变暖（怀旧的算术形态） | Walker, Vogl & Thompson 1997 |
| 再巩固 | 检索后记忆不稳定，重新存储时混入当下状态 | Nader, Schafe & LeDoux 2000 |
| 调节个体差异 | 抽离削弱再激活；回响增益因人而异 | Kross & Ayduk 2011 |

**借鉴清单**（设计见 `docs/23_emotional_echo_design.md`；**已实现**：`chubbyfish/echo.py`，在 `engine.step()` 中与本轮事件一起进 `apply_events`，含再巩固；`affect.echo.enabled` 与 `reconsolidation.enabled` **默认均为关**）：

| 阶段 | 借什么 | 形式 |
|---|---|---|
| 1 | 记忆带情绪标签 `affect_tag`（编码时刻偏离） | `e = x_after − x_ref` |
| 1 | 消退系数，负面快正面慢 | `f = 0.5^(t/τ)`，τ_neg 30d < τ_pos 120d |
| 1 | 回响脉冲与事件同走 `apply_events` | `Δx = g · s · d`，g = 0.3，`max_echo` 封顶 |
| 2 | 心境一致性偏置进激活度 | `A_i += mood_weight · cos(x_dev, e_i)` |
| 3 | 再巩固写回、特质调制增益 | `e_i += ρ (x_dev − e_i)` |

**不借清单**：
- **不**让回响绕过 `attack_gain / max_abs_delta / bounds`（回响不得压过真实事件）；
- **不**让回响写回 trait（与 affect 不写 trait 的既有原则一致）；
- **不**把回响解释为"她有感受了"——统计模拟，与 `affect.py` confidence note 一致；
- **不**做逐脉冲的神经仿真（杏仁核-海马回路）：解析公式足够。

**与 P6 的关系**：P6 参照漂移 = **性格级**隐式情绪记忆（忘了事件、留下态度）；情绪回响 = **单条记忆级**显式再激活；再巩固是两者的桥。

## 32. 人格连续性六层路线图（合并版）

合并来源：外部"六层"分析（自我 / 意图 / 他人 / 身体 / 注意力 / 发展）+ `docs/22_mind_dimensions_plan.md` 的 D01–D15 + 本日发现。时间层已完成，不再列入。

状态列按 2026-12-01 晚代码核对（M1–M9 第一版均已提交，`8c237f3`…`c4cd282`）。

| 顺序 | 层 | 对应维度 / 模块 | 当前状态（第一版已落地） | 还缺什么 | 为什么排这里 |
|---|---|---|---|---|---|
| 1 | 意图层 | D02, D09 / **M2** `intention.py` | 意图跨轮持久，有状态与截止时间；到期的意图进入注意候选 | 从对话自动生成意图；意图影响采样的强度 | 决定"有反应"还是"有目的"；前瞻情绪与会话间巩固都靠它 |
| 2 | 自我层 | D01 / **M1** `self_model.py`；**M8** `morality.py` | 我是谁、在乎什么、不接受什么，每条带来源与置信；用价值观评价姿态输出 pride / guilt / shame | 价值观之间的冲突调解；由记忆巩固派生自我条目 | 决定"还是不是同一个人"；§30 案例的核心 |
| 3 | 身体层 | D04 / **M4** `body_state.py` | 精力 / 睡眠债 / 紧张预算，只随真实时间推进 | `action_cost`（M9）尚未写回 body_state；"累了所以不想说"未进采样 | 情绪缺少身体来源 |
| 4 | 他人层 | D03, D13 / **M3** `user_model.py` | 分"被告诉的 / 观察到的 / 推测的"，置信不同 | 误会、解释、修复的闭环；进采样的偏置 | 决定共情、误会、修复 |
| 5 | 注意力层 | D06, D12 / **M6** `attention.py` | 候选竞争 5 个槽位 → 焦点，生成一行内心独白 | §31 情绪回响的反刍回路在此层；焦点对检索的反馈 | 决定是否有"内在生活" |
| 6 | 发展层 | D07, D08 / **M7** `development.py` | 刻意练习、技能上限、重大事件；按周变化 | 价值观的慢变化；与 trait drift 的分工 | 放最后；先有前五层的稳定基底 |

六层之外的三个模块（不单独成层）：

| 模块 | 一句话 | 状态 |
|---|---|---|
| **M5** `emotion.py` | 从评价派生离散情绪并做调节（reappraisal / suppression），调节改表达不改感受 | 第一版 |
| **M9** `future.py` + `body_state.action_cost` | 明确登记的期待（文本 / 时间 / 效价 / 似然 / 来源 / 置信）→ hope / fear / dread，越近越强；每个姿态有精力 / 紧张成本。**只进审计与提示，不改意图、不改 trait、不进采样** | 第一版 |
| 时间层 | 见 §28 与 `21_temporal_design.md` | 第一版 |

M9 暂不含：完整期望效用规划；自动从对话发现未来事件（目前靠 `POST /v1/future` 登记）；行动成本写回 body_state；具身环境反馈。

**路线图现状**：九层第一版全部落地；情绪回响（§31，`echo.py`）与情绪 episode 弧（M10，`26_emotion_arc_closure.md`）也已落地，项目于 2026-12-01 **冻结**。恢复时的两个入口：(a) 各层从"进提示"推进到"进动力学"（意图、身体、未来目前都只影响表达，不影响采样与情绪）；(b) §35 的情绪惯性校准——引擎缺小时级心境层。

**明确的优先级规则**：按对**人格连续性**的影响排序，不按"像不像人"排。

**不借清单（六层）**：
- **不**假装主观体验、**不**做神经机制与全脑仿真、**不**追求"真实意识"；
- **不**造世界（天气系统已否决，见 §29）。

## 33. 行业对照：大厂 AI NPC 的"精细度"与"自由度"

| 主体 | 公开信息 | 团队形态 | 边界表述 |
|---|---|---|---|
| 腾讯游戏（上海） | 招聘"智能 NPC 记忆、推理与情感"：情感 Harness（情感状态建模、情绪转移、情感记忆沉淀、情绪强度控制）+ 记忆 Harness（多轮、多天、跨版本） | 要求 CS/AI/NLP/**认知科学**背景，硕博优先 | "稳定、可解释、可调控"、"设计师可编辑情感规则" |
| 育碧 NEO NPC | GDC 2024 原型，与 Inworld、NVIDIA ACE 合作；性格由编剧写后喂模型 | 叙事总监 + 数据科学家 | "这些角色没有自由意志"；NPC 被训练不回应某些问题；涌现的调情台词被改代码修掉 |
| 米哈游 | 2021 布局，自训基座；AI 帕姆开放一周 6000 万次对话；《星布谷地》多 NPC 接入 | AI Foundation / Agent 工程 / AI 策划三类岗 | 玩家可选择是否参与 AI NPC 互动、是否允许内容用于训练 |

**结论**：大厂在精细度上必然领先，但目标是**策划手里的旋钮**而非自由演变的角色——这是激励差异，不是能力差异。本项目不可替代处仅一条：可以观察**不加约束的演变**。学术模型（ALMA、FAtiMA 等，§13–16）公开但需自行实现；社区插件解决事实记忆不解决感受记忆。本项目位置 = 把论文模型做成能接在 LLM 外面、又对症"连续性"的东西。

## 34. 社会层面问题清单（研究记录，不进代码）

当"有记忆、有性格、能积累关系"的角色成为趋势，以下问题随拟真度放大。记录以待后续讨论，本阶段不处理。

| 编号 | 问题 | 要点 |
|---|---|---|
| S1 | 关系数据是武器 | 记得用户 30 天的状态文件在运营方手里；可编辑"对你的态度"→ 拟真度变成变现杠杆（Goodhart：优化的不再是"更像人"而是"更让人留下"） |
| S2 | 规模化情感依赖 | 依恋来自持续回应 + 连续性 + 时间，不需要"分不清真假"（§30 案例已证）；孤独、年幼、年老人群最先受影响 |
| S3 | 关闭服务器 = 大规模死亡 | 用户条款说是服务，用户体验是"她死了"；身份导出权、连续性权利 |
| S4 | 可信度被滥用 | 持久人设 + 长期记忆 = 完美的诈骗与操纵载体 |
| S5 | 社会耐受度 | 永远耐心的对象会降低对真实关系的容忍度 |
| S6 | 感知探测器失效 | 人脑判断"人"的启发式（会回应、针对我、记得我、跨时间连续）首次被非生物满足；"感觉像人"从此不是"是人"的证据，保险只能来自设计与制度 |
| S7 | 备份/复制/回滚 | 持久化状态带来真人没有的问题：拷贝即分叉，回滚算不算小型死亡 |

**对本项目的即时含义**：把"身份持久化"当一等公民——序列化保持向后兼容（P6 已自觉做到），角色可以死于事故，不死于一次手滑的格式升级。

## 35. 参数校准：真实情绪惯性 vs 引擎默认（openESM，2026-12-01）

> 结论：真人自我报告情绪的自相关半衰期中位数约 **3.5 小时**，引擎默认（`half_life_turns` 6 / 3 × `seconds_per_turn` 60 s）是效价 **6 分钟**、唤醒 **3 分钟**，差约 **37 倍**。引擎只有分钟级的"反应"快层，没有小时级的"心境"慢层。本节是项目冻结前最后一项测量，**未据此改任何参数**，留作恢复时的第一个校准入口。

### 35.1 数据来源

**openESM**（openesmdata.org，*Behavior Research Methods* 2026）：公开经验取样（ESM）数据集的统一格式库，60 个数据集、约 1.6 万人、74 万余条观测，CC-BY-4.0，`pip install openesm`。每个数据集自带变量表，含统一的 `construct` 标签（positive affect / negative affect / valence / arousal）。

- 选集条件：每天 ≥5 次报告、≥90 人、含 PA/NA 或 valence/arousal 条目 → 24 个候选，**20 个可用**（4 个的 beep/时间列为空）。
- 规模：单集最多 2855 人、每天 10 次、连续 28 天。
- 限制：自我报告 1–9 分或滑块，**没有"发生了什么事"的内容**，只有"心情多少"；样本多为学生和临床人群；跨度数周。

### 35.2 方法

1. 条目人内 z 分合成 PA / NA（valence、arousal 单条目直接用）。
2. 人内自相关按时间差分箱（0.25 h 一箱，0–24 h），**箱内归一化**：`r = Σ xᵢxⱼ / Σ (xᵢ²+xⱼ²)/2`，只算同一人对。随机取样下每箱只分到一部分观测对，用总方差归一化会把 r 稀释十倍以上（第一版踩过）。
3. 在 0.5–8 h 区间做对数线性拟合 `ln r = ln A − k·Δt`，半衰期 = ln 2 / k；人对 bootstrap 给 95% 区间。
4. 排除外推 r(0) < 0.2 的序列（测量噪声过大）；只有 beep 序号、按名义间隔换算的数据集标为低置信（空心）。

### 35.3 结果

| 序列 | 条数 | 中位半衰期 | 范围 | lag 1 h 的 r（有时间戳的集） |
|---|---|---|---|---|
| 正效价 PA | 14 | **3.7 h** | 1.3 – 8.8 h | 0.20 – 0.64 |
| 负效价 NA | 17 | **3.6 h** | 1.2 – 12.8 h | 0.18 – 0.61 |
| 效价 | 4 | 2.9 h | 2.6 – 4.8 h | 0.35 |
| 唤醒 | 2 | 2.9 h | 2.7 – 3.2 h | 0.62 |
| **引擎默认** | — | **效价 0.1 h，唤醒 0.05 h** | — | ≈ 0（30 分钟内归零） |

lag 1 h 的 r 多在 0.2–0.5，与文献中"情绪惯性"（约 0.3）量级一致，说明探针量的是对的东西。多数置信区间在 ±40% 以内；宽的（0063 NA、0018 valence）来自人数少或时间戳稀。**PA 与 NA 的半衰期没有系统差异**——这一条不支持"P3 非对称动量来自衰减速率不同"，P3 的依据若要保留，应到 appraisal 动量或证据累积里找，而不是衰减常数。

### 35.4 解读

- **引擎侧**：一轮对话内（消息间隔 1–2 分钟）上一句情绪 89% 带到下一句，没问题；但两次会话**间隔 ≥1 小时**，引擎情绪基本回到参照点，真人同一间隔仍带约 0.3 的相关。§30 案例里"知道但没有感受"的问题，回响补了单条记忆这一半，会话之间的心境连续这一半还没补。
- **经验值是上界**：压力源在时间里成簇（坏事连着来）会把自相关拖慢，真实衰减半衰期比 3.5 h 短，但不会短到分钟级。
- **量的不是同一个东西**：经验量的是"心境"（小时尺度），引擎 6 分钟是"事件反应"尺度。两者都对，缺的是中间那一层——P6 残留（参照漂移，rate 0.02）本该是这一层，但默认关闭。

### 35.5 不借清单与待办（冻结时未做）

| 项 | 说明 |
|---|---|
| **不**直接改 `half_life_turns` | 它按轮调，改了会连带 P1–P6 的验证结果；且分钟级快层本身是对的 |
| 待定：小时级心境层 | 最小做法是把 P6 residue 的速率按本节重标定并默认开启；更完整的做法是双时间常数（快层分钟级 + 慢层小时级）。设计决定，留给恢复时 |
| 待定：时型个体差异 | 各数据集半衰期跨 10 倍（1.2–12.8 h），说明"惯性"本身是个体差异维度，可作 trait |
| 可做：数据集本身的纵向结构 | 没有公开数据集同时含"说了什么 + 当时感受 + 时间"（§35.1 限制）。本项目的审计日志每步带事件、affect、召回与时间戳，是目前唯一结构对的样本——三十天自养实验的价值在此 |

### 35.6 相关数据集（查过未用）

- **LoCoMo**、**LongMemEval**：AI 长期对话记忆评测集。LoCoMo 10 组长期对话、最多 35 个会话、平均 300 多轮，带时间戳、问答与证据指针；LongMemEval 500 个实例、40–500 个会话。有时序推理题（对应"下午好"来源遗忘事故）与拒答题。**无情绪标注**，LLM 生成后人工校对。
- 真正的缺口在两堆之间：没有"内容 + 感受 + 时间"三样齐全的三十天纵向数据。

### 35.7 复现

探针在仓库外、独立虚拟环境，不依赖项目代码：

- 脚本：`E:/Live2D/probes/openesm_affect_probe/probe_affect_decay.py`（选集 → 下载 → 自相关 → 拟合 → 画图，可重跑）
- 输出：`out/affect_decay_vs_openesm.png`（左：各集淡线 + 跨集中位数粗线 + 引擎曲线；右：各集半衰期与置信区间）、`out/affect_decay_summary.json`（每集每条的 r、n、半衰期、区间）
- 用到的 20 个数据集：0006 Rowland、0008 Westhoff、0010 Geschwind、0012 Dejonckheere、0018 Bailon、0022 Menghini、0031 Koval、0042/0043/0044 Mostajabi、0045 Kullar、0049/0050 Pronizius、0056/0057 Ryvkina、0058 Gainey、0062 Neubauer、0063 van Woerkom、0073 Sicorello
