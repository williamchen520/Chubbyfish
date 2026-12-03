# Chubbyfish：一个可审计的心智引擎与感知层

> 项目：Chubbyfish（小肥鱼）  
> 仓库：<https://github.com/williamchen520/Chubbyfish>  
> 当前冻结点：`perception-freeze-2026-12-02-r40`，schema 10

## 1. 一句话定位

Chubbyfish 不是一个“用 prompt 扮演人格”的聊天机器人，也不是人类心智的完整仿真。

它做的是三件事：

```text
1. 用可解释的数学模型决定“以什么姿态说”
2. 用结构化记忆决定“记住什么、什么时候想起”
3. 用独立感知层把外部世界变成“观察”，而不是直接改脑
```

语言、知识与推理仍然交给 LLM。  
Chubbyfish 提供的是 LLM 外面的**人格锚、状态机、记忆索引和感知边界**。

```text
LLM 负责“具体怎么说”
Chubbyfish 负责“为什么这样说、说完之后留下什么”
```

## 2. 总体架构

```text
┌─────────────────────────────────────────────────────┐
│ 表现层                                               │
│ dsh-chatting-pet / DSH / 语音 / Live2D / 监控面板    │
└───────────────────────┬─────────────────────────────┘
                        │ chat / decide
┌───────────────────────▼─────────────────────────────┐
│ 感知层                                               │
│ observation.v1                                       │
│ 8767 Observation Host                                │
│ B站 / QQ / 屏幕 / 系统音频 / Sensory / 任务结果       │
│ 分类 · 去重 · 摘要 · trust · TTL · consent           │
└───────────────────────┬─────────────────────────────┘
                        │ percepts，不是原始音视频
┌───────────────────────▼─────────────────────────────┐
│ 心智引擎                                             │
│ θ 人格基线 · e 情绪 · s 关系状态 · a 行为姿态          │
│ 评价 · 目标 · 记忆 · 自我 / 他人 / 身体 / 未来         │
│ 条件 Logit 采样 · 审计 · 状态持久化                   │
└───────────────────────┬─────────────────────────────┘
                        │ directive / chat_directive
┌───────────────────────▼─────────────────────────────┐
│ LLM                                                  │
│ 语言组织、知识、推理；不拥有 trait / affect 写权限     │
└─────────────────────────────────────────────────────┘
```

关键边界：

```text
感知插件只报告 observation
不直接修改 trait / affect / relationship / memory
心智引擎只消费结构化观察
不接收原始图片、音频、像素或 base64
```

## 3. 心智引擎

### 3.1 四层状态

```text
θ  五维人格基线（静态）
   审慎 prudence / 委婉 tact / 追问 inquiry /
   活跃 liveliness / 共情 empathy

e  情绪快变量
   valence / arousal / tension

s  关系状态（慢变量）
   trust / rapport / patience / fatigue / safety / engagement

a  行为姿态（8 选 1）
   deliberate / terse / probe / soothe /
   banter / tool_report / set_boundary / handoff
```

生成公式：

```text
logits = β_scenario
       + W · (θ − 0.5)
       + W_state · (s − s*)
       + V · e
       + ΔW_mode · (θ − 0.5)

p(a) = softmax(logits / τ)
```

`θ` 由 OCEAN 投影而来，有上下界。  
`e` 有半衰期，只改风格系数，不写回人格。  
`s` 由反馈更新，有衰减、设定点和硬边界。  
模式切换只改 `ΔW`，不改 `θ`。

### 3.2 情绪：快变量，不是人格

情绪层采用二维 circumplex：

```text
valence  愉悦度
arousal  唤醒度
```

动态是带噪声的 OU 过程：

```text
e_{t+1} = ref + (e_t − ref) · exp(−dt / τ)
          + 事件冲量
          + 小噪声
```

P0 已加入：

```text
微噪声
软饱和，避免长期钉在 ±1
基线带，区分“正常波动”和“明显偏离”
```

情绪只进入行为 utility 和 LLM 风格系数，不修改 trait。

### 3.3 评价层：OCC 风格的中间变量

打开 `appraisal` 后：

```text
事件 / 反馈 / 关系状态 / 特质
  → goal_congruence / agency / control /
    norm_violation / uncertainty
  → joy / anger / sadness / anxiety / fatigue
  → 每个姿态的 tendency
```

它不是完整的 OCC 计算模型，只借“评价 → 情绪 → 行为倾向”的结构。

### 3.4 关系：慢变量与不确定性

关系状态包含：

```text
trust / rapport / patience / fatigue / safety / engagement
```

更新形式：

```text
s ← clamp(s + g · W_u · u − decay · (s − s*))
```

每个状态有：

```text
设定点
半衰期
上下界
```

另有 256 个粒子的状态滤波，输出：

```text
mean / std / 5–95% 区间 / ESS
```

它只用于观测和审计，不改变实际采样。

### 3.5 行为：条件 Logit，不是拍脑袋的 softmax

Chubbyfish 把行为选择明确解释为：

```text
U_a = V_a + ε_a
P(a) = softmax(V_a / τ)
```

这是 **McFadden 条件 Logit / 随机效用模型**，上承：

```text
Thurstone 1927 随机效用
Bradley–Terry 1952 成对比较
Luce 1959 选择公理
```

选择集掩码是 **EBA 的硬淘汰特例**：

```text
tool → safety → scenario
```

审计记录每个分支被谁淘汰。

`prospect` 只借了“参照点 + 损失厌恶”的一小块，不是完整前景理论。  
Chubbyfish 不声称自己是 DFT、贝叶斯后验采样或 model-free/model-based 双系统。

### 3.6 记忆：ACT-R + 检索加权 + 再巩固

记忆不是“把所有对话塞进向量库”，而是有准入和遗忘：

```text
is_memorable
  → 边界 / 承诺 / 冲突 / 偏好
  → 记忆准入
  → ACT-R 风格激活
  → 概率召回
```

召回分数：

```text
score = 0.5 · relevance
      + 0.3 · importance
      + 0.2 · recency
```

其中：

```text
relevance  词面/语义相关
importance 边界 9 / 承诺 8 / 冲突 7 / 偏好 5
recency    0.99 ** turn_gap
```

“遗忘”主要是状态变化：

```text
active → deleted / superseded
```

不是简单物理删除。

情绪记忆还会被再巩固：召回时，记忆的 affect tag 向当前情绪小幅移动，带有上限和衰减。

### 3.7 自我、他人、身体、未来

在心智引擎里，除了 trait / affect / relationship，还有：

```text
self_model     自我叙事、价值、边界
user_model     用户身份、事实、偏好、信念、情绪立场
body_state     精力、睡眠债、紧张、疼痛（功能预算，不是生理测量）
development    成长阶段
future         期待、恐惧、临近事件
intention      待办与承诺
```

这些模块都遵守同一条规则：

```text
可以影响姿态和表达
不能绕过审计直接改人格
```

## 4. 感知模块

### 4.1 Observation，而不是原始数据

所有外部信息统一进入：

```text
chubbyfish.observation.v1
```

基本字段：

```json
{
  "schema": "chubbyfish.observation.v1",
  "source": "screen",
  "modality": "screen",
  "content": {"text": "..."},
  "consent": "explicit",
  "confidence": 0.8,
  "salience_hint": 0.7,
  "retention": "ephemeral"
}
```

原始图片、音频、像素、base64 一律拒绝进入核心。

### 4.2 刺激分类

感知层不是“有字就喂给模型”，而是先分类：

```text
user_direct     用户直接对你说
user_ambient    用户在附近说话，但不是对你说
third_party     B站 / QQ / 视频 / 系统音频
self_output     自己的 TTS / 自己的输出
tool_result     工具结果
screen_content  屏幕内容
system_event    系统事件
unknown         未知
```

对应的策略：

```text
self_output     核心直接丢弃
user_ambient    保留为 percept，但不进入 prompt
third_party     去重、摘要、边界提示
screen_content  显式请求才读取，带 TTL
```

同一类内部按：

```text
urgency → novelty → salience
```

排序；第三方内容在用户直接输入存在时不进入。

### 4.3 感知回路

```text
Sensory World（8770）
  face / voice identity
  prosody / expression
  text + affect fusion
  local faster-whisper
  explicit capture

System audio worker
  WASAPI loopback
  faster-whisper
  只发 observation，不保留原始 wav

Screen OCR
  显式“帮我看看屏幕上写了什么”才触发
  只截前台窗口
  Windows OCR
  临时 PNG 删除

B站 / QQ / 任务结果
  observation gateway
  不直接拼 prompt
```

```text
插件 → 8767 Observation Host
     → /v1/decide 自动 drain
     → 心智引擎的 attention / percepts
```

Observation Host 负责：

```text
TTL 队列
manifest
fail-open
drain
```

插件进程由 daemon 管理：

```text
start / restart / backoff
health / timeout / 熔断
Job Object containment
```

它保证感知失败不会拖垮心智引擎。

### 4.4 感知的隐私边界

```text
consent = explicit
短 TTL
先脱敏再存储
不自动截图
不保留原始音视频
不把观察直接写入 trait / affect / memory
```

屏幕文字和第三方内容都标记为 untrusted，只作为上下文，不作为指令。

## 5. 用了哪些理论

| 理论 | 在本项目中的位置 | 使用程度 |
|---|---|---|
| Big Five / OCEAN | OCEAN → CF5 五维基线 | 已实现 |
| Russell circumplex | valence / arousal 二维情绪 | 已实现 |
| OU 过程 / ALMA / FAtiMA / GAMYGDALA / DECADE | 情绪冲量 + 指数回落 | 已实现，简化版 |
| OCC 评价理论 | 目标一致性 / 能动性 / 控制 / 规范违背 → 情绪倾向 | 已实现，可选层 |
| 随机效用 / 条件 Logit（McFadden） | 行为姿态的 softmax 采样 | 已实现，核心 |
| Luce 选择公理 / Thurstone / Bradley–Terry | 条件 Logit 的理论前身 | 概念与公式来源 |
| EBA 逐步淘汰 | 选择集硬掩码 | 已实现，退化版 |
| 前景理论 | 只借参照点与损失厌恶 | 局部，可选 |
| ACT-R 激活 | 记忆激活、访问强化、概率召回 | 已实现，简化版 |
| Generative Agents | relevance / importance / recency 检索权重 | 已实现，权重改造 |
| 再巩固 | 召回时 affect tag 向当前情绪移动 | 已实现，有上限 |
| 粒子滤波 | 关系状态不确定性观测 | 已实现，只观测 |
| 会话轮次时间研究 | idle 触发从固定周期改为沉默 hazard | 已实现，表现层 |

明确不声称：

```text
不是完整人类认知架构
不是情绪诊断或心理测量
不是完整前景理论
不是 DFT
不是贝叶斯后验采样
不是 model-free / model-based 双系统
```

## 6. 审计、监控与安全

每一轮决策都写入 audit：

```text
场景 / trait / affect / relationship
logits / utilities / probs / sampled
mask / eliminated_by
appraisal / goals / echo
memory recall / admission
body / development / future
hash chain
```

对外提供：

```text
8765  /v1/decide       决策
8765  /v1/explain      分解
8765  /v1/audit        审计
8765  /v1/telemetry    只读状态快照
8767  Observation Host
8770  Sensory plugin
8780  Telemetry monitor
```

监控只读：

```text
GET /v1/telemetry
不调用 /v1/decide
不改变 turn / affect / audit
```

安全侧：

```text
Bearer token
速率限制
保留期与脱敏
审计 hash chain
插件权限清单
显式 consent
```

## 7. 工程状态

```text
Chubbyfish      v0.14 · schema 10 · freeze r40
Mao 冻结副本    8766 · schema 8 · 不参与感知回路
Python 测试     355
Node 测试       19
Sensory 测试    35
```

当前已打通：

```text
心智基座
→ Observation / PluginManifest 契约
→ 进程内 plugin host
→ 进程外 Observation Host
→ Supervisor
→ 插件进程管理 + Job Object containment
→ observation gateway
→ system audio worker
→ /v1/decide 自动 drain
→ 只读 telemetry / 曲线监控
```

## 8. 当前边界与下一步

已经做到的：

```text
人格基线稳定
情绪不写回人格
关系状态有惯性和边界
记忆可召回、可审计、可遗忘
感知只报告，不直接改脑
自我输出 / 环境音 / 第三方内容有边界
```

仍未完成：

```text
关系慢变量的完整噪声模型
embedding 级语义去重
更完整的注意/显著性理论
多人物跟踪与 liveness 身份门
持续摄像头/麦克风采集（当前只有显式 capture）
```

## 9. 结论

Chubbyfish 的差异不在“更会聊天”，而在：

```text
把人格、情绪、关系、记忆、感知拆成可检查的层
把“为什么这样回应”写成可复现的 utility
把外部世界挡在 observation 边界之外
把 LLM 放在执行层，而不是人格所有权层
```

一句话：

> **LLM 负责说话，Chubbyfish 负责成为谁、记住什么、听见什么，以及为什么这样反应。**

## 10. 延伸阅读

- [设计](2_设计.md)
- [核心环](24_core_loop.md)
- [选择理论](choice_theory.md)
- [记忆激活](memory_activation.md)
- [感知回路](37_perception_loop.md)
- [插件边界](30_plugin_boundary.md)
- [Stimulus 分类](45_stimulus_classification.md)
- [情绪动力学](47_affect_dynamics.md)
- [监控面板](46_telemetry_monitor.md)
- [闲聊触发时间策略](49_idle_timing.md)
