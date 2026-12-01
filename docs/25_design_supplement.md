# Chubbyfish 设计补充：M1–M9 之后

状态：设计补充稿  
日期：2026-12-01  
依据：

- [`related_work.md`](related_work.md)：理论与开源参考
- [`22_mind_dimensions_plan.md`](22_mind_dimensions_plan.md)：M1–M9 计划
- [`23_emotional_echo_design.md`](23_emotional_echo_design.md)：情绪回响方案
- [`24_core_loop.md`](24_core_loop.md)：核心环与状态所有权

本文只补设计，不改实现。目的是把三份文档之间“已经落地 / 只是设计 / 还没有决定”的部分分清。

---

## 1. 三份文档各自解决什么

| 文档 | 作用 | 当前状态 |
|---|---|---|
| `related_work.md` | 理论与开源实现依据 | 参考文档，未全部转为代码 |
| `23_emotional_echo_design.md` | 记忆被想起时带回部分当时情绪 | **未实现** |
| `24_core_loop.md` | M1–M9 在 `step()` 中的位置与状态所有权 | 当前实现快照 |
| `22_mind_dimensions_plan.md` | M1–M9 建设计划 | M1–M9 已完成第一版 |

---

## 2. 对照结论

### 2.1 M1–M9 的真实定位

M1–M9 目前都是：

```text
读入 StepInput
  → 产生状态或观察
  → 进入 prompt / audit / StepOutput
```

它们**没有直接改写采样 logits**，也没有改写 trait。

```text
M1 Self-model      读进 prompt
M2 Intention       到期项进入 attention / prompt
M3 User model      读进 prompt
M4 Body            读进 prompt
M5 Emotion         读进 prompt + 调节成本
M6 Attention       产生 focus / inner_thought
M7 Development     读进 prompt
M8 Morality        读进 prompt
M9 Future          读进 prompt + action_cost
```

这与 `24_core_loop.md` 的“M1–M9 只影响表达和观察”一致。

### 2.2 `23_emotional_echo_design.md` 尚未落地

当前记忆行有：

```text
text
importance
access_turns
access_times
created_at
```

没有：

```text
affect_tag
```

也没有：

```text
echo impulse
mood-congruent activation bias
reconsolidation
```

所以现在仍然是：

```text
想起一件事
  → 只把文本交给 LLM
  → 不会带回当时的情绪
```

### 2.3 `24_core_loop.md` 需要小幅修订

`24` 的整体结构仍然正确，但有三处需要更新：

1. 行号不能作为定位依据，应按钩子名；
2. `activation.py` 已经使用真实秒数，不再是纯 turn；
3. `recall` 仍发生在 `apply_events` 之后，若做 echo，需要显式保存“事件前 affect”。

---

## 实现状态

```text
M10-A  affect_tag + 非对称 fade + echo  已完成
M10-B  mood-congruent recall             已完成
M10-C  reconsolidation                   已完成
```

M10-A 的实际行为：

```text
记忆写入时保存 affect_tag
召回时读取 recall_probability + created_at
正/负标签分别按 120/30 天半衰期衰减
echo 脉冲进入 AffectModel.apply_events
默认全局关闭；chubby_ab / mao 显式开启
```

M10-B 已实现：

```text
recall 使用事件前 affect_before 计算 mood_dev
带 affect_tag 的记忆增加 cosine 偏置
mood_weight 默认 0（全局关闭）
chubby_ab / mao 显式设为 0.1
```

M10-C 已实现：

```text
被召回的记忆按 rate 向当前 mood_dev 移动
rate = 0.05
仅对带 affect_tag 的记忆生效
默认全局关闭；chubby_ab / mao 开启
```

边界：

```text
echo 不写 trait
echo 不覆盖事件
echo 上限 max_echo
enabled=false 时输出不变
```

## 3. 补充设计一：Emotional Echo（M10）

建议把 `23` 的方案作为 **M10**，而不是塞进 M1–M9。

### 3.1 五步链

```text
① 编码：记忆写入时保存当时 affect 偏差
② 衰减：正负情绪按不同半衰期变淡
③ 回响：被召回的记忆给当前 affect 一个受限脉冲
④ 偏置：当前心境影响下一次记忆检索
⑤ 再巩固：回忆后微调记忆标签
```

### 3.2 数据字段

记忆行新增：

```json
{
  "affect_tag": {
    "v": 0.42,
    "a": 0.18
  }
}
```

- 这是**编码时相对参考点的偏差**，不是绝对 valence/arousal。
- 旧行没有 `affect_tag`：
  ```text
  e = (0, 0)
  ```
  不产生回响，也不参与心境偏置。
- 重复命中时保留最初编码标签，不因为重复写入而覆盖。

### 3.3 回响公式

```text
f_i = 0.5 ^ (t_i / τ)
τ = τ_neg  if e_v < 0
τ = τ_pos  if e_v >= 0

s = clamp(Σ r_i · f_i, 0, 1)
d = (Σ r_i · f_i · e_i) / (Σ r_i · f_i)
Δx = clamp(g · s · d, -max_echo, +max_echo)
```

其中：

```text
r_i  记忆召回概率
t_i  记忆年龄（天，从 created_at 算）
g    回响增益，必须 < 0.5
```

`Δx` 作为额外脉冲，与事件脉冲一起走：

```text
AffectModel.apply_events()
```

这样自动复用：

```text
attack_gain
max_abs_delta
bounds
```

### 3.4 事件前后顺序

当前 `step()`：

```text
apply_events(本事件)
  → recall
  → attention
  → ...
```

做 echo 时不要直接在当前顺序上取“当前 affect”算 `x_dev`，否则会拿到事件后的值。

建议：

```text
affect_before = deepcopy(self.affect_state)
  → recall(..., mood_dev=affect_before - ref)
  → echo(Δx)
  → apply_events(事件 + Δx)
  → attention(...)
```

也就是说：

```text
recall 用事件前心境
echo 在事件前计算
事件和回响一起推进 affect
```

不要求真的把 `recall` 移到 `apply_events` 前面，只要显式保存 `affect_before`。

### 3.5 心境一致性偏置

在 ACT-R 打分阶段：

```text
c_i = cosine(x_dev, e_i)
A_i = A_i + mood_weight · c_i
```

建议：

```text
mood_weight ≤ 0.3
```

只影响带 `affect_tag` 的记忆。旧行不受影响。

### 3.6 再巩固

被召回的记忆：

```text
e_i ← clamp(e_i + ρ · (x_dev_after - e_i), bounds)
```

建议：

```text
ρ = 0.05
reconsolidation.enabled = false by default
```

它和 P6 的参考点漂移不是同一层：

```text
P6  人格级情绪残留
ρ   单条记忆级再巩固
```

### 3.7 配置

```json
"affect": {
  "echo": {
    "enabled": false,
    "gain": 0.3,
    "gain_arousal": 0.3,
    "max_echo": 0.25,
    "min_tag_intensity": 0.05,
    "fade_half_life_days": {
      "negative": 30,
      "positive": 120
    },
    "reconsolidation": {
      "enabled": false,
      "rate": 0.05
    }
  }
},
"memory": {
  "activation": {
    "mood_weight": 0.1
  }
}
```

默认全部关闭，与 P6 的 opt-in 风格一致。

### 3.8 验收

沿用 `23` 的 T-A 到 T-H：

```text
T-A  正标签回响量 ≈ g·r·f·e
T-B  10 天 vs 100 天，负/正衰减比不同
T-C  旧行无标签 → 回响 0，输出逐位一致
T-D  enabled=false → 输出逐位一致
T-E  回响 + 事件仍满足 max_abs_delta / bounds
T-F  负心境下负标签召回率显著提高
T-G  同一记忆连续 50 轮检索，不发散
T-H  reconsolidation 开启后标签按 ρ 移动
```

### 3.9 风险

| 风险 | 对策 |
|---|---|
| 反刍循环：心情差 → 想起坏事 → 更差 | `mood_weight≤0.3`、`max_echo`、单步上限 |
| 回响压过真实事件 | `gain<0.5`、与事件共用 `attack_gain` |
| 每次检索都抖动 | `min_tag_intensity`、只对 `f>0.05` 的记忆回响 |
| 破坏确定性 | `enabled=false` 时逐位一致；不新增随机采样点 |
| 与 P6 叠加越界 | 复用 `bounds` 与 `max_abs_delta`，不许另写夹紧 |

---

## 4. 补充设计二：核心环的所有权

`24_core_loop.md` 的所有权划分应固定为：

| 状态 | 所有者 | 引擎是否可写 |
|---|---|---|
| `affect_state` / `evidence` / `adaptive` / `goals` | 引擎 | 是 |
| `self_model` | 宿主（service） | 否，只读 + digest |
| `intentions` / `user_model` / `body_state` / `development` / `future` | 宿主 | 否，只读 + digest |
| `attention` | 引擎计算，宿主持久化 | 是（session state） |
| `emotion_regulation` / `morality` / `action_cost` / `subjective_time` | 观察层 | 否，只进输出/审计 |
| `affect_tag`（未来 M10） | 记忆库 | 由记忆层写 |

关键约束：

```text
M1–M9 不进采样
M10 的 echo 才进 affect 动力学
```

---

## 5. 补充设计三：M1–M9 之后的待决项

这些问题不应偷偷在代码里决定：

### 5.1 `recall()` 与事件顺序

- 现状：先 `apply_events`，后 `recall`。
- M10 方案：保存 `affect_before`，不改调用顺序。
- 需要决定：是否为了简洁，把 `recall` 真正前移？

建议：

```text
不改顺序，保存 affect_before
```

理由：避免影响现有随机数消耗顺序。

### 5.2 `activation_score()` 的签名

- 方案 A：增加 `mood_dev` 参数。
- 方案 B：像 spread 一样，用 `activation.offset()` 事后加偏置。

建议：

```text
方案 A
```

因为偏置发生在采样前，`offset()` 更适合事后调整。

### 5.3 `consolidation` 的标签继承

多条记忆合并时：

```text
affect_tag = importance 加权平均
```

不要把不同情绪的标签简单相加。

### 5.4 配置 schema

`23` 的新 key 需要进入：

```text
contracts/config.schema.json
```

否则 strict validation 会拒绝。

### 5.5 行动成本是否写回 body

M9 当前：

```text
action_cost 只输出
不写回 body_state
```

M10 之后应决定：

```text
A. 继续只读，保持引擎近似纯函数
B. 由宿主在 step 后应用成本
C. 引擎直接写回（不推荐）
```

建议 B：宿主应用，便于回滚和审计。

### 5.6 自动抽取

M1/M2/M3 目前都是显式 API 写入。

下一步如果要自动抽取：

```text
对话 → 候选事实 → 置信度 → 宿主审核 → 写入
```

不要让 LLM 直接改 self-model。

---

## 6. 建议的 M10 分片

### M10-A（核心）

```text
affect_tag 写入
非对称 fade
echo Δx
```

完成即可回答：

> 想起那件事时，她会不会带回一点当时的感受？

### M10-B（检索偏置）

```text
mood_weight
cosine bias
```

### M10-C（可选）

```text
reconsolidation
importance-weighted tag inheritance
```

---

## 7. 优先级

| 优先级 | 事项 | 理由 |
|---|---|---|
| P0 | M10-A：标签 + 衰减 + 回响 | 直接回答“记忆有情绪吗” |
| P1 | M10-B：心境一致性检索 | 让“越想越像”成立 |
| P1 | 行动成本由宿主写回 | **已完成**，M9 从只读变成闭环 |
| P1 | 调节成本写回 body | **已完成**，紧张/睡眠债真实变化 |
| P1 | 调节影响视觉强度 | **已完成**，suppression 降低 visual intensity |
| P2 | M10-C：再巩固 | 高风险，默认关闭 |
| P2 | 自动抽取 self/user model | 需要审核，不宜先做 |
| P3 | chronotype 个性化 | 节律已有，个体差异后置 |

---

## 8. 不做

```text
不把 echo 直接写进 trait
不让 echo 覆盖真实事件
不让 mood_weight 无上限
不在 enabled=false 时改变任何输出
不用 LLM 直接改写记忆标签
不做后台常驻情绪回响
```

---

## 9. 结论

三份文档合起来，当前状态是：

```text
M1–M9 已完成第一版
Emotional Echo 仍是设计
Core Loop 结构基本正确，但需要按钩子名而非行号维护
```

最重要的补充不是再加一个模块，而是确定：

```text
M1–M9 只影响表达
M10 才允许影响 affect 动力学
```

这条边界保住了，后续加情绪回响才不会把整个人格引擎变成不可审计的黑箱。


## 10. 离散情绪 episode 持久化（已完成）

```text
emotion_episodes 存入 session state
每轮按 episode_half_life_turns 衰减
同名/同对象/同原因合并，重复出现会增强
不同情绪并存，不强行收敛
prompt 增加【持续情绪】
```


## 11. episode → affect 持续偏置（已完成）

```text
prior emotion_episodes → affect_bias
anger / sadness / anxiety / joy / tenderness 各自有方向
episode_carryover_gain = 0.15
max_episode_bias = 0.12
```

这让持续情绪不只停留在 prompt，而是进入下一轮采样前的 affect。


## 12. 跨 session 长期情绪对象（已完成）

```text
emotion_objects 表（schema 8）
key = personality + user_id + name/object/cause
last_seen_at 按 wall-clock 衰减
session 结束后写回
新 session 自动加载
GET /v1/emotions?personality=&user_id=
```


## 13. 主动反刍（已完成）

```text
强负向长期 episode
  → rumination impulse
  → affect
  → 【反刍】prompt
```

配置：`emotion.rumination = {enabled, threshold, gain, max_bias}`。


## 14. 情绪对象绑定 user model（已完成）

```text
emotion_objects
  → user_model.emotional_stance
    tone: warm / guarded / mixed / neutral
    valence
    unresolved: 心结列表
```

每次决策后写回 user_models；`GET /v1/user` 可见。


## 15. 心结进入叙事记忆（已完成）

```text
负向 episode felt >= 0.15
  → kind=emotion_knot 的 memory 行
  → episode.memory_id / memory_text
  → user_model.unresolved 带 narrative
```

这样 `【关于你】` 不只有“生气”，还有具体那句心结。


## 16. 心结被回忆时降低强度（已完成）

```text
emotion_knot memory 被 recall
  → 对应 episode felt/expressed × (1 - 0.08)
  → emotion_relief 审计
```

不是一次原谅，只是回忆本身让尖角变钝。


## 17. 道歉 / 修复关闭 unresolved（已完成）

```text
检测 user_repair（文本或显式 payload）
  → 负向 episode felt × (1 - 0.8)
  → 低于 0.15 从 unresolved 移除
  → emotion_knot memory 仍保留
```

修复不是删除历史，只是关闭当前心结。


## 18. 心结 ↔ 关系状态（已完成）

```text
unresolved knot severity
  → soft caps: trust / safety / rapport / patience
  → 只在当前值高于 cap 时下压
  → 没有新心结时由正常反馈恢复
```

配置：`emotion.relationship_tie = {rate, caps}`。
