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
