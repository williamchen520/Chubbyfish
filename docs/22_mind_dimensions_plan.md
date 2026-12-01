# Chubbyfish 心智维度讨论表与建设计划

状态：讨论稿  
日期：2026-12-01  
范围：Chubbyfish 心智引擎，不包含 Mao/GHOST 展示层  
前提：当前时间层 P0–P3 已完成，本文讨论“时间之后还缺什么”

---

## 0. 一句话结论

当前 Chubbyfish 是：

```text
有状态、有记忆、有时间、有表达的反应式人格引擎
```

距离“持续存在的心智角色”，还缺：

```text
自我
意图
他人模型
身体
注意力
发展
```

这份文档把讨论整理成两张表：

```text
表 A：现状 vs 人类维度
表 B：建设计划
```

---

## 1. 表 A：心智维度讨论表

“重要性”按对**人格连续性**的影响评估，不是按“像不像人”评估。

| 编号 | 维度 | 当前 Chubbyfish | 人类对应 | 缺口 | 重要性 | 备注 |
|---|---|---|---|---|---|---|
| D01 | 自我模型 / 自传性身份 | `display_name`、trait、profile 文案 | “我是谁”、经历、价值观、边界、承诺、自我评价 | 没有连续自我叙事；人格是参数固定，不是故事连续 | **高** | 最优先；决定“还是不是同一个人” |
| D02 | 意图 / 计划 / 前瞻记忆 | goal weights、行为采样、idle heartbeat | 想做什么、计划、答应过什么、未完成事项 | 没有持久意图、承诺、截止时间、未来行动 | **高** | 决定“有反应”还是“有目的” |
| D03 | 他人模型 / Theory of Mind | 六个 aggregate relationship states | 用户知道什么、想要什么、是否在试探、是否口是心非 | 只有关系状态，没有“关于你的模型” | **高** | 决定共情、误会、解释、修复 |
| D04 | 身体 / 内感受 | fatigue 作为一个关系状态；circadian | 睡眠、饥饿、疼痛、精力、紧张、行动成本 | 没有身体预算；情绪缺少身体来源 | **高** | 决定“累了所以不想说”是否成立 |
| D05 | 情绪粒度 / 调节 | valence、arousal、少量标签 | 愤怒/羞耻/内疚/嫉妒/思念；混合情绪；reappraisal/suppression | 有强度，没有结构；没有调节策略 | 中高 | 先做离散情绪，再做调节 |
| D06 | 注意力 / 工作记忆 / 内在生活 | memory recall、salience、activation | 注意力瓶颈、工作记忆、当前想法、走神、反刍 | 没有“她现在正在想什么” | 中高 | 决定是否像“有内在生活” |
| D07 | 学习 / 发展 / 可塑性 | 很慢的 trait drift；adaptive state；memory | 成长、创伤、修复、习惯化、技能学习、价值观变化 | 参数可调，但不会真正发展 | 中高 | 先做可审计的慢变化，不做无边界自修改 |
| D08 | 价值观 / 道德情绪 / 规范 | guards、boundaries、taboos | 内疚、羞耻、骄傲、公平、忠诚、承诺责任 | 会拒绝，但不一定“因为觉得不对” | 中 | 要与 self-model 绑定 |
| D09 | 未来时间 / 情景未来思维 | elapsed、circadian、subjective time | 期待、担忧、倒计时、planning、pre-experience | 能回看过去，不能真正面向未来 | 中高 | 与 D02 前瞻记忆合并推进 |
| D10 | 具身行动 / 后果 | Live2D 表情、动作、语音 | 行动成本、体力消耗、环境反馈 | 身体是表现层，不是行动层 | 中低 | 当前桌宠阶段可后置 |
| D11 | 记忆结构 / 来源 / 置信度 | 文本记忆、ACT-R 激活、consolidation | 情景/语义/程序记忆；来源、置信、修订 | 记忆主要是文本行，不是完整记忆结构 | 中高 | 影响 D01/D03 的可信度 |
| D12 | 元认知 / 不确定性 | uncertainty、confidence 的雏形 | 知道自己不知道；自我纠正；元情绪 | 没有“对自己判断的判断” | 中 | 可与 D03/D05 联动 |
| D13 | 社会关系 / 依恋 / 修复 | trust/rapport/patience/fatigue/safety/engagement | 依恋风格、权力、亲密、嫉妒、修复 | 关系是聚合值，不是关系史 | 中高 | 与 D03 成对建设 |
| D14 | 内在动机 / 无聊 / 好奇 | idle behavior 由规则/决策触发 | 好奇、无聊、探索、玩耍、意义感 | 主动行为不是由内在驱动产生 | 中 | 与 D02/D06 联动 |
| D15 | 时间 | 已完成 P0–P3 | 过去、现在、未来、节律、主观时长 | 时间层已有，但未来时间仍弱 | 已覆盖 | 不再作为主要缺口 |

---

## 2. 四个最关键的缺口

如果只选四个：

```text
1. D01 Self-model / 自传性身份
2. D02 Intention / 计划 / 前瞻记忆
3. D03 User model / Theory of Mind
4. D04 Interoception / 身体状态
```

理由：

```text
D01 决定她是不是“同一个人”
D02 决定她是不是“有目的”
D03 决定她是不是“看见你”
D04 决定她是不是“活在一个身体里”
```

没有这四个，其他维度容易变成：

```text
更丰富的反应
而不是更完整的心智
```

---

## 3. 表 B：建设计划

这里用 `M` 表示 Mind 维度阶段，避免和已经完成的时间层 `P0–P3` 混淆。

| 阶段 | 目标维度 | 交付物 | 依赖 | 验收标准 | 风险 / 边界 |
|---|---|---|---|---|---|
| M0 | 基线 | 当前 trait / affect / relationship / memory / time / behavior | 无 | 现有 246 tests 全绿 | 不重写架构 |
| M1 | D01 自我模型 | `SelfModel`：身份、价值观、边界、承诺、简短自传；持久化 + 审计 + API | memory、time | 跨会话能回答“我是谁/我坚持什么/我答应过什么”；变化有审计 | 不能靠 prompt 假装；不能无证据改写 |
| M2 | D02 意图 / 前瞻记忆 | `Intention`：目标、状态、截止时间、来源、完成/取消；prospective memory | M1、time、scheduler | “三天后提醒我”能持久化并在到期时触发；未完成意图可见 | 不做完整规划器；不伪造未来 |
| M3 | D03 他人模型 | `UserModel`：偏好、边界、已知事实、置信度、来源、时间 | M1、memory | 能区分“用户说过”与“我推测”；能识别不确定 | 不做读心；不推断敏感属性 |
| M4 | D04 内感受 | `BodyState`：energy、sleep、pain/tension、行动成本 | time、affect | 疲劳能影响表达和行动阈值，且有边界 | 不假装生理测量；不做医学判断 |
| M5 | D05 情绪粒度 / 调节 | 离散情绪 + 对象/原因/行动倾向；reappraisal/suppression 策略 | M1、M4 | 能说“我不是生气，是失望”；调节有成本 | 不无限扩张情绪表；先做核心 8–12 种 |
| M6 | D06 注意力 / 工作记忆 | working memory buffer、salience competition、当前关注点 | M2、M3 | 同一时刻只处理有限上下文；当前关注点可审计 | 不做全局意识；容量必须有限 |
| M7 | D07 学习 / 发展 | 慢速、边界内的 trait/skill/value 变化；life events | M1、M5 | 变化跨周可观察、可回滚、有审计 | 不允许无边界自修改 |
| M8 | D08 价值观 / 道德情绪 | 价值优先级、guilt/shame/pride、规范冲突 | M1、M5 | 拒绝/道歉有价值和关系依据 | 不做道德说教 |
| M9 | D09 未来 / 具身 | 情景未来、行动后果、身体预算进入决策 | M2、M4 | “期待/担忧/倒计时”能影响行为 | 不伪造未发生事件 |

---

## 3.1 当前进度

```text
M1  Self-model    已完成第一版
M2  Intention     已完成第一版
M3  User model    已完成第一版
M4  Interoception  已完成第一版
M5  Emotion        已完成第一版
M6  Attention      已完成第一版
M7  Learning       已完成第一版
M8  Values / moral 已完成第一版
M9  Future / embodiment 已完成第一版
```

M1 已落地：

```text
SelfModel 数据模型
SessionStore self_models 表
GET  /v1/self
POST /v1/self
source / confidence / timestamp
self_model_audit.jsonl
decision prompt 注入
```

M1 暂不含：

```text
自动从对话抽取自我事实
自我叙事生成模型
价值观冲突推理
```

M2 已落地：

```text
Intention 数据模型
SessionStore intentions 表
GET  /v1/intentions
POST /v1/intentions
create / update / complete / cancel
due_at / status / source / confidence
intention_audit.jsonl
due intention 进入 prompt
```

M2 暂不含：

```text
完整规划器
重复任务 recurrence
后台常驻提醒
自动从对话抽取承诺
```

M3 已落地：

```text
UserModel：facts / preferences / boundaries / beliefs / user_beliefs
stated / inferred / observed 区分
source + confidence + timestamp
SessionStore user_models 表（schema 4）
GET  /v1/user
POST /v1/user
decision prompt 注入【关于你】
```

M3 暂不含：

```text
自动读心
自动情绪推断
敏感属性推断
跨用户共享
```

M4 已落地：

```text
BodyState：energy / sleep_debt / tension / pain / asleep
按真实 elapsed 推进
sleep / wake / update API
SessionStore body_states 表（schema 5）
decision prompt 注入【身体】
```

M4 暂不含：

```text
生理测量
自动睡眠检测
疾病/疼痛诊断
行动成本进入策略
```

M5 已落地：

```text
离散情绪：joy / anger / sadness / anxiety / fatigue / tenderness
对象 / 原因 / 行动倾向
felt_intensity / expressed_intensity 分离
regulation: none / reappraisal / suppression / distance / savoring
调节成本（紧张、疲劳）
decision prompt 注入【情绪】
```

M5 暂不含：

```text
羞耻/内疚/嫉妒等完整情绪表
自动情绪推断
调节策略学习
长期情绪调节效果
```

M6 已落地：

```text
注意力容量 = 5
prior focus 每轮衰减
候选：due intention / memory / self / user / body / affect
select → 当前 focus
inner_thought：从 focus 生成一句内心
session state 持久化 attention
decision prompt 注入【当前注意】和【内心】
```

M6 暂不含：

```text
连续常驻内心独白
真实工作记忆实验
注意力训练
多线程意识
```

M7 已落地：

```text
DevelopmentState：skills / life_events
practice：成功增益递减，失败微降，上限 0.95
life_event：来源 + 时间 + impact
SessionStore development 表（schema 6）
GET  /v1/development
POST /v1/development
decision prompt 注入【成长】
```

M7 暂不含：

```text
自动从对话学习技能
技能迁移
人格重写
完整人生阶段
```

M8 已落地：

```text
价值来自 self_model.values / boundaries
行为对齐价值 → pride
照顾价值 + 冷淡/转交 → guilt + norm_conflict
边界价值 + 敌意场景 + 玩笑 → shame + norm_conflict
低置信、可审计
decision prompt 注入【道德】
```

M8 暂不含：

```text
通用道德推理
内疚/羞耻的长期累积
价值观冲突调解
外部规范学习
```

M9 已落地：

```text
Anticipation：text / at / valence / likelihood / source / confidence
hope / fear / dread 由 valence × likelihood × proximity 推导
SessionStore anticipations 表（schema 7）
GET  /v1/future
POST /v1/future：add / complete / cancel
action_cost：每个行为的精力/紧张成本
decision prompt 注入【未来】【行动成本】
```

M9 暂不含：

```text
完整期望效用规划
自动从日历发现未来事件
行动成本真正写回 body_state
具身环境反馈
```

## 4. 建议执行顺序

```text
M1 Self-model
  ↓
M2 Intention / prospective memory
  ↓
M3 User model / ToM
  ↓
M4 Interoception
  ↓
M5 Emotion granularity / regulation
  ↓
M6 Attention / working memory
  ↓
M7 Learning / development
  ↓
M8 Values / moral emotions
  ↓
M9 Future / embodiment
```

原因：

```text
M1 是身份锚点
M2/M3 让身份有方向和对象
M4/M5 让状态有身体和结构
M6 让内在生活有容量边界
M7/M8 让长期变化有根据
M9 最后补未来与行动
```

---

## 5. 第一阶段的最小闭环

M1 不建议一上来做“完整自传”。先做最小闭环：

```text
SelfModel {
  identity: 我是谁
  values: 我重视什么
  boundaries: 我不接受什么
  commitments: 我答应过什么
  recent_story: 最近发生了什么
}
```

写入规则：

```text
只从有证据的交互/记忆写入
每条有 source + confidence + timestamp
重要变化进入审计
```

读取位置：

```text
decision prompt
relationship appraisal
boundary guard
memory admission
```

验收：

```text
跨会话仍然知道“我是谁”
被问到“你答应过我什么”能给出有来源的答案
与新证据冲突时能修订，而不是编造
```

---

## 6. 不做什么

这份计划明确不做：

```text
不假装主观体验
不做完整神经仿真
不做无边界自我修改
不做读心式用户建模
不做无证据的未来编造
不做无限情绪表
不做全局意识/常驻内心独白
```

可以做的是功能等价物：

```text
self-narrative
intention stack
user belief model
interoceptive variables
attention bottleneck
bounded plasticity
```

---

## 7. 与当前时间层的关系

时间层已经提供：

```text
elapsed
event envelope
circadian
consolidation
subjective time
```

后续维度必须建立在时间层之上：

```text
SelfModel 需要 memory + time
Intention 需要 future time + scheduler
UserModel 需要 memory + source time
BodyState 需要 circadian + elapsed
Emotion 需要 appraisal + body
Attention 需要 salience + working memory
Development 需要 long-horizon time
```

所以顺序不是随意的：

```text
先有时间，再有自我
先有自我，再有意图
先有意图，再有他人模型
```

---

## 8. 结论

Chubbyfish 已经解决了：

```text
性格
情绪
关系
记忆
时间
表达
```

接下来不是继续加表情或动作，而是补：

```text
自我
意图
他人
身体
注意力
发展
```

这份表的作用不是一次做完所有维度，而是明确：

```text
哪些是身份必需
哪些是行动必需
哪些是社会认知必需
哪些可以后置
```


## 10. M10（M9 之后的增量）

M10-A Emotional Echo 已完成：

```text
affect_tag 编码
正负非对称衰减
echo 脉冲进入 affect
```

M10-B 心境一致性检索已完成：`memory.activation.mood_weight = 0.1`（仅 ab/mao）。
M10-C 再巩固已完成：`echo.reconsolidation = {enabled: true, rate: 0.05}`（仅 ab/mao）。

详见 [`25_design_supplement.md`](25_design_supplement.md)。


## 11. M9 闭环补充（已完成）

`action_cost` 已由 service 在本轮结束后写回 `body_state`：

```text
energy -= action_cost.energy
tension += action_cost.tension
```

下一次决策会读取扣减后的身体状态。


## 12. 情绪调节的实际应用（已完成）

```text
emotion_regulation.cost.tension → body_state.tension
emotion_regulation.cost.fatigue → body_state.sleep_debt
visual.build(..., regulation=...) → intensity × expression_ratio
```


## 13. 身体/未来/道德 → affect（已完成）

```text
body low energy/high tension → dv/da impulse
future hope/fear → dv/da impulse
morality pride/guilt/shame → dv/da impulse
```

多个来源同时进入 `apply_events`，允许正负同时存在，审计字段：`affect_drivers`。


## 14. 离散情绪 episode 持久化（已完成）

```text
session state["emotion_episodes"]
每轮衰减
同键合并
多情绪并存
```


## 15. episode → affect（已完成）

```text
persistent emotion_episodes
  → bounded affect bias
  → 下一轮 sampling
```


## 16. 跨 session 情绪对象（已完成）

```text
emotion_objects(personality, user_id, key)
跨 session 加载 + 时间衰减
GET /v1/emotions
```


## 17. 主动反刍（已完成）

```text
persistent negative episode
  → bounded rumination pulse
  → affect + prompt
```


## 18. 情绪对象 → user model（已完成）

```text
emotional_stance = {tone, valence, unresolved}
```


## 19. 心结叙事记忆（已完成）

```text
emotion_knot memory
  ↔ emotion episode memory_id
  ↔ user_model.unresolved.text
```


## 20. 心结回忆降低强度（已完成）

```text
kind=emotion_knot recall
  → relief rate 0.08
```


## 21. 道歉 / 修复（已完成）

```text
user_repair event
  → emotion.repair(rate=0.8)
  → unresolved 关闭
```


## 22. 心结 ↔ 关系状态（已完成）

```text
emotion.relationship_tie(episodes, states)
  → trust / safety / rapport / patience soft caps
```
