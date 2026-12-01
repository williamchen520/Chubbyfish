# Chubbyfish 核心环与概念索引

> **2026-12-01 收束更新**：M10 与情绪弧已落地；本文 §2/§4/§7 是 M9 时代的历史快照，其中“只影响表达、action_cost 只读出、echo 未做”等描述已过时。当前实现以 [`README.md`](../README.md)、[`25_design_supplement.md`](25_design_supplement.md)、[`26_emotion_arc_closure.md`](26_emotion_arc_closure.md) 为准。

状态：维护中（每新增一个模块，必须在 §2 登记一行）  
日期：2026-12-01  
读者：一周后的我们自己；任何第一次打开这个仓库的人  
范围：`chubbyfish/` 引擎层；不含 service / GHOST / Live2D 展示层

> 用途：两天内概念和理论涌现太多，这一页是"心智模型的样子"的唯一权威快照。  
> 打开这一页，十分钟内回答三个问题：**她是什么、每一步怎么走、哪个理论在哪一行。**

---

## 0. 一句话：她是什么

```text
她 = 固定的性格常数（trait）
   + 快慢两层状态（affect 快变量 / 关系状态与参照点慢变量）
   + 会衰退也会被唤起的记忆（ACT-R）
   + 由宿主传入、跨会话持久的九个心智维度（M1–M9）

每一步 = 事件与时间 → 推进状态 → 评价 → 采样一个姿态 → 把状态包交给 LLM 说出来
```

LLM 只负责"说"。所有"她是什么、她现在怎么样"都在引擎里，不在提示词里。

---

## 1. 五条不变量（任何模块不得违反）

| 编号 | 不变量 | 含义 |
|---|---|---|
| I1 | **状态在 LLM 外面** | LLM 是语言器官；人格、情绪、记忆全在引擎与持久化层 |
| I2 | **trait 不被任何东西改写** | affect、appraisal、feedback、回响都不写 trait；只有可选的极慢 drift（`traits.py`） |
| I3 | **一切可审计、可序列化、向后兼容** | 每步写 audit；状态可导出/恢复；旧字段缺省时行为不变 |
| I4 | **统计模拟，不是感受** | 每个模块 docstring 都写明：对可观测行为的建模，不主张意识 |
| I5 | **引擎只模拟心智，不造世界** | 天气、外部世界作为感知事件输入，不进引擎（related_work §29） |

---

## 2. `step()` 直线：每个模块挂在哪一点

行号会漂，**按钩子名定位，不按行号**。顺序即 `PersonalityEngine.step()` 的真实执行顺序。

| 钩子 | 做什么 | 模块 | 读 | 写 | 进采样？ | 理论 |
|---|---|---|---|---|---|---|
| H0 | 算时间步 `dt = elapsed_seconds / seconds_per_turn`（无真实时间则回退 `dt_turns`） | `temporal` 配置 | `StepInput.elapsed_seconds` | dt | — | 时间作第二驱动 |
| H1 | 事件 → 情绪脉冲；敌意文本做严重度分级（P5） | `config.resolve_event`、`severity.py` | `inp.events`、文本 | 脉冲 (dv, da) | 间接 | 词汇严重度 |
| H2 | **情绪推进**：向参照点指数衰减 + 加脉冲 × attack_gain + 双夹紧；参照点可漂移（P6）；昼夜节律 | `affect.py` | 脉冲、dt、`local_hour` | `self.affect_state` | 是（features） | 环状情绪模型；ALMA/FAtiMA 的脉冲-衰减 |
| H3 | 敌意证据累积，达阈值闩锁（P4） | `evidence.py` | 事件、dt | `self.evidence` | 间接 | 证据累积决策 |
| H4 | 取 trait 值（或极慢漂移） | `traits.py` | — | traits | 是 | 特质层 |
| H5 | **记忆检索**：ACT-R 激活 + 扩散 + 巩固惩罚，概率性召回 | `memory/activated.py` | `context_summary`、turn | 被召回行的 access 记录 | 间接 | ACT-R（Anderson & Lebiere 1998） |
| H6 | 注意力瓶颈：候选竞争 5 个槽位 → `focus`，生成一行内心独白 | `attention.py`（M6） | 召回、意图、自我/他人/身体、affect | `focus`、`inner_thought` | 否 | 注意闸门；工作记忆容量 |
| H7 | 估计主观时长（只用于表达） | `subjective_time.py` | 客观间隔、v、a、事件数、记忆数 | `subjective_time` | 否 | Zakay & Block 预期/回溯计时 |
| H8 | 关系六状态按反馈推进；模式切换；软模式后验；粒子滤波 | `adaptive.py`、`uncertainty.py`、`particles.py` | `inp.feedback`、dt | `self.adaptive`、`self.particles` | 是（logit delta） | C-SSM 自适应人格 |
| H9 | 推断本轮要保护什么：任务 / 关系 / 面子 | `goal.py` | scenario、文本 | `self.goals` | 是（goal bias） | 目标三元 |
| H10 | **OCC 评价**：情绪倾向 + 动量；可选简化愤怒公式（P2）、非对称动量（P3）、证据驱动 probe/boundary（P4） | `appraisal.py` | 事件、feedback、traits、arousal、goals、evidence | `_last_appraisal` | 是（tendency bias） | OCC（Ortony, Clore & Collins 1988） |
| H11 | 从评价派生离散情绪（名、对象、原因、行动倾向）并做调节 | `emotion.py`（M5） | `appraisal.emotions`、scenario、`inp.body_state` | `emotion_regulation` | 否 | 情绪调节策略（reappraisal / suppression） |
| H12 | **采样姿态**：特征 → backend（table 或 MLP）+ 偏置（adaptive、appraisal、goal）+ 可选参照点（prospect，默认关）→ softmax → 采样；EBA 消元与稀有选择告警 | `backends/`、`decision/utility.py`、`sampler.py`、`prospect.py`、`temperature.py` | traits、v、a、turn、scenario、last_behavior | 行为 idx | **是（核心）** | 效用 + softmax；EBA（Tversky 1972）；前景理论单项 |
| H13 | 安全守卫可覆盖姿态；生成两幕序列 | `guards.py`、`sequence_for` | 采样结果、scenario | `behavior`、`sequence` | 覆盖 | — |
| H14 | 用自我模型的价值观评价刚采样的姿态：pride / guilt / shame | `morality.py`（M8） | behavior、`inp.self_model` | `morality` | 否 | 自我意识道德情绪 |
| H14b | 查表得出刚采样的姿态花了多少精力 / 增加多少紧张 | `body_state.py` `action_cost()`（M9） | behavior | `action_cost`（只读出，**不**写回 body_state） | 否 | 行动成本 / 身体预算 |
| H15 | 姿态 → Live2D 意图 | `visual.py` | behavior、appraisal | `visual` | 否 | — |
| H16 | 写审计；决定是否存记忆（准入 ≠ 回忆）并写入 | `audit.py`、`salience.py`、`admission.py`、`memory/store.py` | 记忆文本、affect 强度 | audit 行、记忆行 | — | 记忆准入 |
| OUT | 状态包 `StepOutput` → `prompting.render_*` 渲染成 system 消息 → LLM | `prompting.py` | 全部（含 `inp.future`，M9 的 hope/fear/dread 由 service 在 `step()` 之前算好，引擎原样透传） | 给 LLM 的提示（含【未来】【行动成本】） | — | 前瞻情绪（只作状态变量） |

直线：**H1 → H2 → H10 → H12**。其余全部是挂在这四点旁边或之后的读出、偏置、观察。

> 两个 "prospect" 不是一回事：审计里的 `"prospect"` 是 H12 的前景理论参照（`prospect.py`，默认关）；M9 的 `future.prospect()` 算的是 hope / fear / dread，落在审计的 `"future"` 字段。

---

## 3. 谁拥有状态

这是判断"核心环有没有被改"的最快办法。

| 类别 | 状态 | 存活范围 | 持久化 |
|---|---|---|---|
| **引擎自有**（`PersonalityEngine` 成员） | `affect_state`、`evidence`、`goals`、`adaptive`、`particles`、`last_behavior`、`_last_appraisal` | 会话内 | `export_state()` / `restore` |
| **宿主传入**（`StepInput` 字段，由 service 持有） | `self_model`（M1）、`intentions` / `due_intentions`（M2）、`user_model`（M3）、`body_state`（M4）、`development`（M7）、`future`（M9 的 prospect 视图，由 `service/core.py` 用 `future.prospect()` 算好）、`attention` 候选、`regulation` 策略 | 跨会话 | 宿主负责，引擎只读 + digest 进审计 |
| **记忆库** | `PersonalityMemory`（JSONL，有上限） | 跨会话 | 文件落盘 |
| **观察层**（不进采样） | `subjective_time`、`temperature_suggested`、`uncertainty`、`soft_mix`、`prospect`、`morality`、`emotion_regulation`、`action_cost`、`future`、`visual`、`inner_thought` | 单步 | 只进审计与表达 |

关键事实：**M1–M9 九层不在引擎内部演化，它们由宿主持久化、每步传入。** 引擎对它们只做四件事：读进注意力候选（H6）、读进情绪调节与道德评价（H11、H14）、查行动成本（H14b）、写 digest 进审计并原样透传给提示（OUT）。所以 `step()` 仍然是"`StepInput` + 自有五样状态 → `StepOutput`"的近似纯函数。

---

## 4. 概念与理论索引

"对应理论"列是设计时参考的来源，不是实现照搬；引用年份以 `related_work.md` 各节为准。

### 4.1 情绪与评价

| 概念 | 一句话 | 对应理论 | 位置 |
|---|---|---|---|
| 效价 / 唤醒二维情绪 | 情绪是平面上的一个点，不是离散标签 | Russell 环状模型；PAD | `affect.py` |
| 脉冲 + 指数衰减（半衰期） | 事件是脉冲，之后向参照点松弛 | ALMA / FAtiMA / GAMYGDALA 共用 | `affect.py` |
| 上升时间 `attack_gain < 1` | 单个强事件不会瞬间到峰 | — | `affect.py` |
| 参照漂移 / 残留（P6） | 强情绪会在基线上留下慢慢消退的痕迹 | 心境残留 | `affect.py` `residue` |
| 昼夜节律 | 参考点随本地时间有余弦偏移 | — | `temporal.circadian` |
| OCC 评价 | 事件对目标/标准/态度的意义决定情绪 | Ortony, Clore & Collins 1988 | `appraisal.py` |
| 动量 / 非对称动量（P3） | 情绪倾向有惯性，负面惯性更强 | 情绪惯性 | `appraisal.py` |
| 敌意证据累积 + 闩锁（P4） | 多次敌意累积到阈值才"确认"，之后不轻易回落 | 证据累积决策 | `evidence.py` |
| 离散情绪 + 调节（M5） | 从二维评价派生命名情绪；调节改表达不改感受 | Gross 调节策略 | `emotion.py` |
| 情绪回响（**未实现**） | 想起记忆时部分重新激活当时的感受 | 再激活 / 心境一致性 / 消退偏差 / 再巩固 | 设计见 `23_emotional_echo_design.md` |

### 4.2 记忆、注意、时间

| 概念 | 一句话 | 对应理论 | 位置 |
|---|---|---|---|
| ACT-R 激活与概率召回 | 越久没想起越难想起；想起一次就更牢 | Anderson & Lebiere 1998 | `activation.py`、`memory/activated.py` |
| 扩散激活 | 被召回的记忆会把相邻记忆一起带出来 | 联想网络 | `memory/activated.py` `spread` |
| 记忆巩固与惩罚 | 多条合成一条，原始行降权 | — | `memory/consolidation.py` |
| 记忆准入 ≠ 回忆 | 什么有资格存进来，和什么能被想起是两件事 | — | `salience.py`、`admission.py` |
| 注意瓶颈 / 工作记忆 / 内心独白（M6） | 多个信号竞争少数槽位，赢家进入当前焦点 | 注意闸门；工作记忆容量 | `attention.py` |
| 主观时间 | 注意投向时间越多、唤醒越高，感觉越长 | Zakay & Block | `subjective_time.py` |
| 真实时间轴 | 衰减与激活按真实秒计；载入时补算 | ACT-R 原始定义 | `elapsed_seconds`、`advance_elapsed()` |
| 来源遗忘（事故） | 记得内容、忘了何时知道 → 虚构"刚才" | source amnesia | 时间戳传入提示即修复路径 |

### 4.3 性格、关系、决策

| 概念 | 一句话 | 对应理论 | 位置 |
|---|---|---|---|
| trait 硬边界 + 慢漂移 | 性格是常数，最多极慢动 | 特质层（大五式） | `traits.py` |
| 关系六状态 / 三反馈通道 / 四模式 | 关系状态在界内移动；压力或亲密切换权重矩阵 W 而非 trait | C-SSM | `adaptive.py` |
| 软模式后验 / 粒子滤波 | 对"现在是什么模式"有多确定 | 贝叶斯估计 | `uncertainty.py`、`particles.py` |
| 目标三元 | 本轮保护任务、关系还是面子 | — | `goal.py` |
| 姿态效用 + softmax 采样 | 八种姿态按效用抽签 | 随机选择理论（Luce） | `backends/`、`sampler.py` |
| EBA 消元 | 先按硬约束淘汰，再在幸存者里抽 | Tversky 1972 | `decision/utility.py` |
| 前景理论单项（默认关） | 低于参照点的效用被额外惩罚（损失厌恶 λ） | Kahneman & Tversky 1979 | `prospect.py` |
| MLP 残差策略头 | 用小网络逼近并修正表策略 | — | `backends/mlp.py` |
| 状态温度（观察） | 疲劳/安全/参与度"应该"如何改变随机性 | — | `temperature.py` |

### 4.4 九个心智维度（M1–M9，宿主持有）

| 编号 | 模块 | 一句话 | 对应概念 | 进采样？ |
|---|---|---|---|---|
| M1 | `self_model.py` | 我是谁、在乎什么、不接受什么、答应过什么；每条带来源与置信 | 自我叙事 / 自传记忆 | 否 |
| M2 | `intention.py` | 想做的事跨轮存活，有状态和截止时间，不假装提醒已发生 | 前瞻记忆 | 否（到期意图进注意候选） |
| M3 | `user_model.py` | 分"被告诉的 / 观察到的 / 推测的"，置信不同 | 心智理论 | 否 |
| M4 | `body_state.py` | 精力 / 睡眠 / 紧张预算，只随真实时间推进 | 内感受 / 身体预算 | 否 |
| M5 | `emotion.py` | 见 §4.1 | 情绪粒度与调节 | 否 |
| M6 | `attention.py` | 见 §4.2 | 注意力 | 否 |
| M7 | `development.py` | 刻意练习、技能上限、重大事件；按周变化 | 发展 / 可塑性 | 否 |
| M8 | `morality.py` | 用 M1 的价值观评价姿态，输出 pride / guilt / shame | 自我意识道德情绪 | 否 |
| M9 | `future.py`（+ `body_state.action_cost`） | 明确登记的期待 → hope / fear / dread，强度 = 效价 × 似然 × 临近度；每个姿态有精力 / 紧张成本。不改意图、不改 trait | 情景未来 / 前瞻情绪（OCC 的 hope/fear 分支，只作状态变量） | 否 |

**九层共同的事实**：目前没有一层进采样或改情绪动力学，全部只影响注意候选、调节表达、和交给 LLM 的提示。"进动力学"是下一阶段的事（见 §7）。

---

## 5. 补丁编号速查（"太稳定"问题的六个补丁）

| 编号 | 名字 | 一句话 | 位置 |
|---|---|---|---|
| P1 | 通道增益 | 情绪对姿态的影响放大（`affect_gain`、`tendency_gain`） | `backends/table.py`、`appraisal` |
| P2 | 简化愤怒公式 | 愤怒不再被多重因子相乘稀释 | `appraisal.py` `anger_formula` |
| P3 | 非对称动量 | 负面惯性 > 正面 | `appraisal.py` `asymmetric_momentum` |
| P4 | 敌意证据累积器 | 累积到 1.6 闩锁；未确认 → probe，已确认 → set_boundary | `evidence.py` |
| P5 | 词汇严重度分级 | 强骂 0.7–1.0，轻骂 0.3–0.6，玩笑封顶 0.3 | `severity.py` |
| P6 | 慢参照漂移 | 参考点以 0.02 速率跟随效价，最多 0.30，双夹紧 | `affect.py` `residue` |

归档说明：`docs/archive/20_情绪通道六补丁.md`。

---

## 6. 新模块登记规则

新增模块时，在 §2 加一行，必须回答五个问题：

```text
1. 挂在直线的哪一点（H0–H16 中的哪个之前/之后）
2. 读什么（哪些状态或输入）
3. 写什么（引擎自有状态？宿主状态？只写审计？）
4. 进不进采样（改 logits = 进；只进表达/审计 = 不进）
5. 对应理论是什么（没有理论的新模块要说明为什么需要）
```

任一答案违反 §1 的五条不变量，先停下来讨论，不合并。

---

## 7. 待做与未做（截至 2026-12-01 晚，M9 提交后）

```text
未做   情绪回响                 设计见 23 号文档，待 DSH 评估
未做   前瞻情绪进 appraisal     M9 只做了表达层；OCC 的 hope/fear 分支未接
未做   行动成本写回 body_state   M9 的 action_cost 只读出
未做   意图 / 身体 / 未来进采样   目前都只进提示
未做   自动从对话登记未来事件     目前靠 POST /v1/future
未做   时型作为 trait 维度       circadian 已有，个体差异未做
已做   会话间记忆巩固按间隙触发   memory/consolidation.py（默认关）
已做   M1–M9 第一版              全部只影响表达，不影响采样与情绪
否决   天气 / 外部世界系统       related_work §29
```
