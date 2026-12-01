# Chubbyfish Temporal Design Note

状态：设计草案  
日期：2026-12-01  
范围：Chubbyfish 心智引擎的时间语义与状态推进  
不包含：Mao/GHOST 的展示层、Live2D、TTS、ASR

## 实现进度

```text
P0-1  ACT-R t_j 改为真实秒                  已完成
P0-2  affect / relationship / evidence 走 elapsed  已完成
P0-3  载入时按墙钟差一次补算                 已完成
P1    EventEnvelope + occurred_at            已完成
P2    昼夜节律（正效价参考点）           已完成
```

P0-2 当前使用：

```json
"temporal": {
  "seconds_per_turn": 60,
  "max_gap_seconds": 259200,
  "circadian": {
    "enabled": false,
    "peak_hour": 17.0,
    "amplitude": 0.06
  }
}
```

`elapsed_seconds` 优先；没有真实时间戳的旧调用仍可回退到 `dt_turns`。

P0-3 由 `PersonalityEngine.advance_elapsed()` 完成：恢复会话后先推进连续状态，
再以 `dt_turns=0` 进入本轮事件，避免同一段时间被计算两次。

P1 的 `EventEnvelope` 已进入 API 和审计：

```json
{
  "type": "user_hostility",
  "intensity": 1.0,
  "occurred_at": "2026-12-01T09:00:00+08:00",
  "recorded_at": "2026-12-01T10:00:00+08:00",
  "source": "import",
  "sequence": 3,
  "event_id": "evt-api"
}
```

`occurred_at` 是事件在世界中发生的时间；`recorded_at` 是 Chubbyfish 收到它的时间。
两者不同时不会被合并成同一个时间戳。

---

## 0. 核心原则

> **现实是时间和事件一起的两条线，并行，并且互相作用。**

这两条线不是同一条线的两种叫法：

```text
Event Line   发生了什么
Time Line    世界经过了多久
```

`turn`、`dt_turns`、`tick` 都不能同时代表这三件事：

```text
一次事件
一段真实时间
一次调度心跳
```

Chubbyfish 必须把它们拆开：

```text
Event Line    离散、有序、可审计
Time Line     连续、真实、与事件无关地前进
State Line    由两者共同推导出来的状态
```

状态不是第三条“原始线”，而是两条线积分后的结果：

```text
State(t) = Dynamics(State(t0), elapsed_time) + EventImpulses(events)
```

这条原则是后面所有设计的约束。

---

## 1. 当前实现的缺口

当前 Chubbyfish 的时间语义主要是：

```text
StepInput.dt_turns
AffectState.t
half_life_turns
AdaptiveModel.enter_turns / exit_turns
evidence.half_life_turns
```

问题不是“参数叫 turns”，而是：

### 1.1 事件和时间被合并

```python
dt_turns = 1.0
```

同时表示：

```text
一次交互
一轮时间
一次 tick
```

### 1.2 调用端把 12 秒映射成 1 轮

GHOST bridge 每 12 秒发送：

```json
{"dt_turns": 1}
```

于是“6 轮半衰期”实际变成 72 秒，但它不是从真实时间推导出来的。

### 1.3 会话间隔没有进入状态

`SessionStore` 写了：

```text
updated_at
```

但 `get()` 只返回：

```text
personality
state
```

`updated_at` 被丢掉。

服务重启、电脑休眠、隔天再打开，引擎都不知道中间过了多久。

### 1.4 审计时间戳只是日志

每次决策的 `timestamp` 存在，但不参与：

```text
affect 衰减
relationship 漂移
evidence 衰减
memory 检索
idle 判断
```

### 1.5 ACT-R 激活原来也按轮数，不是真实秒数（已修）

[`activation.py`](../chubbyfish/activation.py) 的
`base_activation(access_turns, current_turn, decay)` 用：

```text
current_turn - access_turn
```

作为 `t_j`。

但 ACT-R 原始定义是：

```text
B = ln(Σ t_j^(-d))
```

其中 `t_j` 是**真实时间**，不是对话轮数。

后果：

```text
一晚聊 100 轮
  → 按轮数衰减，像过了很久

隔 3 天未聊
  → 轮数没有变化，像什么都没发生
```

这不是“参数没调好”，而是**时间单位错了**。

修复状态：

```text
activation.base_activation_time(access_times, current_time, decay)
  → t_j 使用 epoch 秒

memory row:
  access_times / created_at
  → 新记忆写入真实时间

recall_activated(..., now=...)
  → 支持 fake clock
```

旧的 `base_activation(access_turns, current_turn, decay)` 保留为兼容层，
但运行时 ACT-R 使用秒。

### 1.6 没有日历和作息

当前没有：

```text
现在几点
今天几号
是否跨日
早上 / 下午 / 深夜
几天没见
```

---

## 2. 两条线的定义

### 2.1 Event Line：事件线

事件线记录“发生了什么”，是离散的、可排序的、可审计的。

```text
Event {
  event_id
  session_id
  type
  occurred_at       事件在现实中发生的时间
  recorded_at       事件进入 Chubbyfish 的时间
  source            user / assistant / ui / scheduler / system
  sequence          同一会话内单调递增
  payload           结构化内容
}
```

首批事件类型：

```text
user_message
assistant_reply
tap
head_pat
drag_end
idle_heartbeat
session_start
session_resume
system_sleep
system_wake
memory_recall
memory_admit
```

关键点：

- `occurred_at` 和 `recorded_at` 可以不同。离线消息、延迟投递、补录历史必须保留两个时间。
- 事件可以没有时间推进，例如同一秒内的连续点击。
- 事件不能凭空产生。没有发生的事不能为了“让角色有生活”而伪造。

### 2.2 Time Line：时间线

时间线记录“世界经过了多久”，它独立于事件存在。

```text
TemporalContext {
  now_utc
  now_local
  timezone
  utc_offset
  last_event_at
  last_user_at
  last_assistant_at
  last_advanced_at
  elapsed_since_last_event_seconds
  elapsed_since_last_user_seconds
  crossed_local_date
  local_date
  local_time
  day_phase          morning / afternoon / evening / night
  weekday
}
```

时间线的关键点：

- 没有事件时，时间仍然前进。
- 时间线不是通过“每轮加一”表示，而是通过真实时间戳查询。
- 时间线不负责触发行为；触发行为需要事件线上的 `idle_heartbeat` 或 `session_resume`。
- 时间线不编造事件。用户离开的三个小时里发生了什么，Chubbyfish 不知道，也不应该假装知道。

### 2.3 State Line：状态线

状态是从两条线推导出的结果：

```text
affect
relationship
evidence
goals
memory activation
```

它不是原始输入，而是：

```text
时间衰减 + 事件脉冲 + 约束
```

---

## 3. 两条线如何互动

不是简单的“时间影响事件”或“事件影响时间”，而是双向的。

### 3.1 时间 → 事件

时间会改变事件的含义：

```text
用户 10 秒后说“我回来了”
  和 4 小时后说“我回来了”
  字面相同，语义不同
```

时间会影响：

```text
absence 分类
事件显著度
问候方式
主动说话的时机
疲劳 / 作息判断
记忆检索的 recency
```

### 3.2 事件 → 时间

事件会改变时间锚点和时间常数：

```text
用户发言
  → 更新 last_user_at

角色回复
  → 更新 last_assistant_at

睡眠 / 关机
  → 记录 system_sleep_at

恢复
  → 计算 gap，但不补造事件

高唤醒事件
  → 可以改变 affect 的衰减速度
```

注意：

> 事件可以改变“时间如何被解释”，但不能改变“真实经过了多少秒”。

### 3.3 两条线的耦合点

| 时间线事实 | 如何进入事件线 | 事件如何回写时间线 |
|---|---|---|
| 距上次用户消息的间隔 | `absence_class`、问候、主动说话判断 | `user_message` 更新 `last_user_at` |
| 是否跨日 | `first_contact_today`、跨日问候 | `session_resume` 记录恢复锚点 |
| 当前作息 | 深夜/清晨的语气、疲劳解释 | `assistant_reply` 不覆盖用户锚点 |
| 记忆年龄 | 检索 recency、遗忘候选 | `memory_recall` 更新 `last_accessed_at` |
| 空闲时长 | `idle_heartbeat` 决定是否主动 | `idle_heartbeat` 自身是事件，不是时间线直接发行为 |
| 睡眠/关机间隔 | 恢复后的解释与问候 | `system_sleep` / `system_wake` 记录锚点 |

这张表是“互动”的边界：

```text
时间线提供事实
事件线提供触发和语义
```

时间线不能绕过事件线直接产生行为；事件线也不能改写真实经过的秒数。

### 3.4 状态是积分，不是逐 tick 循环

正确做法：

```text
在事件入口计算一次 elapsed
  → 用闭式衰减把连续状态推进到 now
  → 再应用本事件脉冲
```

错误做法：

```text
每 12 秒调用一次
  → dt_turns += 1
  → 假装这就等于真实时间
```

闭式推进的好处：

- 休眠 8 小时后恢复，不需要执行 2400 次 tick；
- 服务重启不会丢失时间；
- 结果可重复、可审计；
- 长时间间隔不会因循环次数和采样率产生偏差。

---

## 4. 时间尺度

不同状态不能共用一个半衰期。

建议的第一版尺度：

| 状态 | 时间尺度 | 说明 |
|---|---|---|
| affect 脉冲 | 秒–分钟 | 情绪反应 |
| mood residue | 小时 | 心情残留 |
| relationship | 小时–天 | 信任、耐心、亲密 |
| hostile evidence | 小时–天 | 敌意证据 |
| memory activation | 天–月 | 记忆强度 |
| trait drift | 月–年 | 人格缓慢变化 |

不要把所有 `half_life` 都改成一个秒数。  
应该让每个状态明确声明自己的时间单位：

```json
{
  "affect": {
    "half_life_seconds": 90
  },
  "relationship": {
    "half_life_hours": 72
  },
  "evidence": {
    "half_life_hours": 12
  },
  "memory": {
    "half_life_days": 30
  }
}
```

第一版可以继续保留 turn 参数作为兼容层，但**运行时动力学必须走秒/小时**。

---

## 5. 时间推进算法

### 5.1 入口

每次事件进入时：

```text
1. 读取 anchors
2. now = clock.now()
3. elapsed = max(0, now - last_advanced_at)
4. temporal = build_context(now, anchors)
5. advance continuous state by elapsed
6. apply event impulses
7. update anchors
8. persist state + anchors
9. emit temporal snapshot for decision/render
```

### 5.2 分段处理

长时间间隔不建议一个公式直接吞掉，应该分段：

```text
0–10 分钟      正常情绪衰减
10 分钟–2 小时  心情 residue 开始主导
2 小时–1 天     relationship 缓慢漂移
1 天以上        跨日语义 + 长间隔语义
```

每一段可以有不同处理，但不需要伪造中间事件。

### 5.3 上限

每个状态都必须有：

```text
max_gap
```

防止：

```text
离开 30 天
  → 情绪被推进到极端
  → 关系被推进到完全陌生
```

上限不是“忽略时间”，而是“超过一定时间后，变化进入饱和区”。

### 5.4 时钟异常

必须处理：

```text
系统时间回拨
时区改变
夏令时
休眠 / 唤醒
服务重启
```

建议：

- 计算间隔用单调时钟；
- 计算日期和时间用墙钟；
- 如果墙钟回拨，`elapsed` 取 0，并记录 `clock_anomaly`；
- 时区改变不重算历史状态的“绝对时长”，只影响日历语义。

---

## 6. 事件与时间的交互规则

### 6.1 用户消息

```text
更新 last_user_at
计算 elapsed_since_last_user
生成 absence 分类
应用用户事件脉冲
```

### 6.2 助手回复

```text
更新 last_assistant_at
记录回复时长
不重置用户 absence
```

### 6.3 空闲心跳

`idle_heartbeat` 是事件线上的显式事件，不是“时间线自己触发了行为”。

```text
scheduler 发出 idle_heartbeat
  → 计算 elapsed
  → 判断是否满足主动说话条件
  → 如果满足，生成主动事件
```

这样“主动说话”仍然有事件来源，可以审计。

### 6.4 会话恢复

```text
session_resume
  → 计算 gap
  → 标记 first_contact_today
  → 决定是否问候
  → 但不补造离开期间的事件
```

### 6.5 记忆检索

记忆的 recency 应该使用：

```text
now - last_accessed_at
```

而不是：

```text
节点在列表中的位置
```

记忆的 `created_at`、`last_accessed_at`、`valid_from`、`valid_to` 必须分开。

---

## 7. 数据模型

### 7.1 TemporalState

持久化到 session state：

```json
{
  "temporal": {
    "schema_version": 1,
    "timezone": "Asia/Shanghai",
    "last_event_at": "2026-12-01T13:05:41+08:00",
    "last_user_at": "2026-12-01T13:05:41+08:00",
    "last_assistant_at": "2026-12-01T13:05:46+08:00",
    "last_advanced_at": "2026-12-01T13:05:46+08:00",
    "local_date": "2026-12-01",
    "day_phase": "afternoon",
    "absence_class": "minutes",
    "clock_anomaly": null
  }
}
```

### 7.2 EventEnvelope

```json
{
  "event_id": "evt_01J...",
  "session_id": "ghost-mao-v1",
  "type": "user_message",
  "occurred_at": "2026-12-01T13:05:41+08:00",
  "recorded_at": "2026-12-01T13:05:42+08:00",
  "source": "user",
  "sequence": 42,
  "payload": {
    "text": "我回来了"
  }
}
```

### 7.3 TemporalSnapshot

给决策和渲染用的只读快照：

```json
{
  "now_local": "2026-12-01T13:05:41+08:00",
  "elapsed_seconds": 14400,
  "elapsed_human": "4 小时",
  "crossed_local_date": false,
  "day_phase": "afternoon",
  "absence_class": "hours",
  "is_first_contact_today": false
}
```

---

## 8. API 和兼容性

### 8.1 StepInput

新增：

```python
temporal: Optional[TemporalContext] = None
```

保留：

```python
dt_turns: float = 1.0
```

但语义降级为：

```text
仅兼容旧调用和测试
不用于真实 affect/relationship 动力学
```

如果同时提供：

```text
temporal 优先
dt_turns 只作为 fallback
```

### 8.2 SessionStore

`get()` 返回 `updated_at`，服务层用它做：

```text
now - updated_at
```

作为没有 `last_advanced_at` 时的兜底。

### 8.3 状态迁移

旧状态没有 `temporal`：

```text
首次恢复
  → last_seen_at = now
  → 不追溯衰减
  → 标记 migrated_without_gap
```

不能假装知道旧会话中间经过了多久。

---

## 9. 提示词与表现层

时间事实进入 LLM，但不应该写成命令：

错误：

```text
你现在必须因为过了 4 小时而表现得想念用户。
```

正确：

```text
当前时间：2026-12-01 17:05
上次对话：2026-12-01 13:05
真实间隔：4 小时
是否跨日：否
```

让模型根据上下文决定怎么表达。

表现层可以使用：

```text
day_phase
absence_class
first_contact_today
```

但必须来自 `TemporalSnapshot`，不能由模型猜。

---

## 10. 测试矩阵

必须使用可注入的 fake clock，禁止依赖真实 `datetime.now()` 做断言。

### 10.1 基本间隔

```text
0 秒
10 秒
5 分钟
2 小时
1 天
7 天
30 天
```

### 10.2 边界

```text
跨日
跨周
夏令时切换
时区改变
系统时间回拨
休眠 8 小时
服务重启
```

### 10.3 不变量

```text
时间越长，affect 绝对值不应反弹
任何状态不越界
事件顺序不因时间推进改变
没有事件时不能产生虚假事件
同一 elapsed 的闭式推进与分段推进结果一致（在容差内）
```

### 10.4 回归

```text
同一事件序列 + 同一时间线
  → 同一状态
```

---

## 11. 实施顺序

### Phase 1：时间事实

```text
TimeSource
TemporalContext
last_seen_at / last_user_at / last_assistant_at
SessionStore 返回 updated_at
```

### Phase 2：状态推进

```text
affect 用 elapsed_seconds
relationship 用 elapsed_hours
evidence 用 elapsed_hours
保留 dt_turns fallback
```

### Phase 3：事件模型

```text
EventEnvelope
event sequence
occurred_at / recorded_at
```

### Phase 4：日历语义

```text
day_phase
crossed_local_date
absence_class
first_contact_today
```

### Phase 5：提示词与主动行为

```text
TemporalSnapshot 进入 prompt
idle_heartbeat 使用真实间隔
问候使用 absence
```

---

## 12. 不做什么

这版明确不做：

```text
假装知道用户离开期间发生了什么
用模型自由编造时间
用 turn 数模拟真实时间
在每次 tick 都重算全部历史
让时间线直接触发行为而没有事件
用 prompt 里的一句“现在很晚了”代替真实状态推进
```

---

## 13. 研究参考

这些是实现方式和设计依据，不是可直接照抄的答案。

### 情绪时间衰减

- ALMA: <https://alma.dfki.de/papers/iva06.pdf>
- FAtiMA Toolkit: <https://github.com/GAIPS/FAtiMA-Toolkit>
- FAtiMA `ActiveEmotion`: <https://github.com/GAIPS/FAtiMA-Toolkit/blob/master/Assets/EmotionalAppraisal/ActiveEmotion.cs>

FAtiMA 用 `tick` 差值 + 半衰期做指数衰减，值得借鉴的是“显式时间差”，不是它的具体数值。

### 记忆时间

- Generative Agents: <https://arxiv.org/abs/2304.03442>
- Generative Agents 代码: <https://github.com/joonspk-research/generative_agents>
- MemoryBank: <https://arxiv.org/abs/2305.10250>
- MemoryBank 代码: <https://github.com/zhongwanjun/MemoryBank-SiliconFriend>
- Agent Memory Atlas: <https://github.com/neoneye/agent-memory-atlas>

需要警惕：

- Generative Agents 的 recency 参考实现按列表位置衰减，不是按 `last_accessed_at`；
- MemoryBank 参考实现的遗忘曲线有运算符优先级问题；
- 开源不等于正确，必须自己验证公式。

### 时间间隔与对话连续性

- Time Sharing in Conversational AI: <https://zenodo.org/records/22719153>
- AI Companion Time Anchor: <https://github.com/See-Sol-Lab/ai-companion-time-anchor>

Time Anchor 对“上次消息 / 真实间隔 / 跨日 / 主动看表”的语义拆分很值得参考。

### 时间化记忆

- Graphiti: <https://github.com/getzep/graphiti>

Graphiti 的 `valid_at` / `invalid_at` / transaction time 适合记忆事实，不适合情绪衰减。

### 整合式参考

- feltstate: <https://pypi.org/project/feltstate/>
- feltstate 源码: <https://github.com/Morephine/feltstate>

feltstate 是目前最接近“人格 + 情绪 + 时间 + 记忆”整合的参考，但仍标注为 experimental，常数是角色参数，不是心理学测量值。

---

## 14. 验收标准

这版设计完成后，应该能回答：

```text
用户 10 秒后回来，和 4 小时后回来，状态是否不同？
隔夜后情绪是否自然回落？
关机 8 小时后恢复，是否补算时间？
没有事件时，是否知道时间在走？
有事件时，事件是否更新了时间锚点？
主动说话是否由事件触发，而不是由时间线凭空触发？
记忆 recency 是否按真实时间，而不是列表位置？
所有时间行为是否能用 fake clock 重现？
```

如果这些问题不能同时回答“是”，说明时间层还没有真正建立。

---

## 15. 待定决策

这些问题需要在实现前定下来：

1. `absence_class` 的分档边界；
2. 各状态 `max_gap`；
3. 是否允许事件改变 affect 的衰减速度；
4. 关系恢复是纯时间驱动，还是需要正向事件；
5. 本地时区以系统为准，还是允许用户覆盖；
6. 休眠和关机是否区分；
7. 旧会话迁移时是否完全不做追溯衰减。

默认建议：

```text
时间负责衰减
事件负责意义
两者都不能单独决定人格
```

## 16. 与 `related_work.md` 时间线建议的对齐

`docs/related_work.md` 的“时间线”章节给出了更细的心理学与工程建议。
本设计接受其中的主线，但把优先级和边界重新排了一遍。

| `related_work` 建议 | 本设计决定 | 原因 |
|---|---|---|
| P0：`dt_turns` → 真实秒，ACT-R `t_j` 回归真实时间 | **接受，列为最高优先级** | 这是单位错误，不是参数问题 |
| P0：载入时按墙钟差一次补算 | **接受** | 与本文“事件入口闭式推进”一致 |
| P1：消息信封带真实时间戳 | **接受** | `EventEnvelope.occurred_at/recorded_at` |
| P1：昼夜节律调制正效价参考点 | **接受为 P2，不阻塞 v1** | 需要先有稳定的墙钟和日节律测试 |
| P2：hope/fear 前瞻情绪 | **暂缓** | 需要日历/承诺感知；没有真实未来事件时容易变成编造 |
| P2：会话间记忆巩固按间隙触发 | **接受为 P2** | 与 ACT-R/长期记忆管线衔接 |
| P3：主观时间层（注意闸门） | **接受为表达层增量** | 只影响说法，不影响核心状态 |

### 16.1 和 `related_work` 的一个事实差异

`related_work.md` §25 说 Generative Agents 使用：

```text
0.995^(Δ小时)
```

但公开参考实现的 `extract_recency()` 实际按节点位置衰减：

```python
recency_vals = [recency_decay ** i for i in range(1, len(nodes) + 1)]
```

不是按 `last_accessed_at` 的时间差。

这不影响“实时/模拟时双时间轴”这个设计结论，但说明：

```text
论文描述 ≠ 参考实现
参考实现 ≠ 正确实现
```

本设计采用真实 `elapsed`，不采用位置衰减。

### 16.2 一个必须保留的边界

`related_work` 说“时间是第二个驱动力”，这个说法在状态层成立，但在事件层要加限制：

```text
时间驱动状态衰减
事件驱动行为触发
```

时间线不能直接产生一条用户消息或一次主动说话；
主动说话必须由 `idle_heartbeat` / `scheduler_event` 这样的**事件线事件**触发。

否则就会变成：

```text
时间自己编造事件
```

这正是本文第 3 节要禁止的。


## 17. P2 昼夜节律

P2 已实现一个最小版本：

```text
circadian.enabled
circadian.peak_hour = 17.0
circadian.amplitude = 0.06
```

affect 的 valence 参考点在一天内做余弦偏移，峰值约 17 点，谷值约 5 点。
`chubby_ab` 和 `mao` 显式打开；全局默认关闭。

当前只调制 valence，不调制 arousal；没有引入 chronotype 新 trait 维度。


## 18. P2 会话间记忆巩固

会话恢复时，如果真实间隔超过：

```json
"memory": {
  "consolidation": {
    "enabled": true,
    "gap_seconds": 21600
  }
}
```

就在本轮决策前触发一次离线巩固：

```text
加载旧记忆
  → plan 共激活簇
  → 生成 consolidated 摘要
  → 源行标记 consolidated_into
  → 再做本轮决策
```

没有间隔、间隔不足或没有可合并簇时不会产生新行。


## 19. P3 主观时间表达

P3 只做表达层，不写回任何状态：

```text
subjective_time.estimate(
  objective_elapsed,
  affect.valence,
  affect.arousal,
  event_count,
  memory_count,
)
```

它返回：

```json
{
  "objective_seconds": 3600,
  "subjective_seconds": 4680,
  "objective_human": "约 1 小时",
  "subjective_human": "约 1.3 小时",
  "ratio": 1.3,
  "label": "longer"
}
```

启发式：

```text
负效价 + 高唤醒 → 等待显得更长
正效价 + 沉浸   → 时间显得更短
记忆/事件密度   → 回溯时显得更长
```

该结果进入 StepOutput、审计和 prompt，但不会被 affect / relationship / evidence / memory 读取。
