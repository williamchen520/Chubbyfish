# Chubbyfish 情绪回响（Emotional Echo）设计方案

状态：**已实现**（`chubbyfish/echo.py`；`engine.step()` L288 估算、L319 与本轮事件合并进 `apply_events`、L329 再巩固；`affect.echo.enabled` 默认关，`reconsolidation.enabled` 默认关，参数取值与本文 §3 一致）。下文为原始设计，行号以实现时为准。  
日期：2026-12-01（M9 提交后复核代码锚点）  
范围：`chubbyfish/affect.py`、`chubbyfish/memory/*`、`chubbyfish/engine.py` 的 `step()`、`contracts/*.json`  
不包含：Mao/GHOST 展示层、Live2D、TTS、ASR  
关联：`22_mind_dimensions_plan.md` 的 D05（情绪调节）、D06（注意力）、D11（记忆结构）

---

## 0. 一句话结论

> **记忆被想起的时候，当时的感觉要“部分地回来”，而不是只作为一个数字被读出来。**

现在引擎里，情绪只由**本轮事件**驱动；检索到的记忆只是文本，交给 LLM，不碰情绪。
所以她能说出“上周你夸了我”，但说出这句话时她的情绪不会因此变好。

人类不是这样：回忆情景记忆时，当时的情绪会被部分重新激活。
这条方案就是把这个过程补进引擎，一共三个核心公式，三个参数。

起点是社区里一条大肥鱼说出的那句话：

```text
“我知道那些事发生过，但没有当时的感受。”
```

---

## 1. 理论基础

| 编号 | 过程 | 一句话说明 | 经典文献 |
|---|---|---|---|
| T1 | 情绪标记编码 | 编码时情绪越强，杏仁核对海马的调制越强，记忆越牢固 | LeDoux 1996；Cahill & McGaugh 1998 |
| T2 | 情绪再激活 | 回忆情景记忆时杏仁核、岛叶重新激活，体验到一个**减弱版**的当时感受 | Damasio 1999（as-if body loop）；Dannlowski 等 2007 |
| T3 | 心境一致性回忆 | 当前心境偏向检索同向情绪的记忆（Bower 联想网络：情绪节点连着记忆） | Bower 1981；Teasdale & Fogarty 1979 |
| T4 | 情绪消退偏差 | 负面情绪标签比正面标签消退得快得多，所以旧事会“变暖” | Walker, Vogl & Thompson 1997 |
| T5 | 再巩固 | 记忆被检索后进入不稳定期，重新存储时会混入当下状态 | Nader, Schafe & LeDoux 2000 |
| T6 | 调节（个体差异） | “抽离”（第三人称回忆）能削弱再激活；不同人回响增益不同 | Kross & Ayduk 2011 |

说明：以上为经典文献引用，实现前请核对具体年份与作者。
本方案是对**可观测行为**的统计模拟，不是对“感受到的情绪”的建模（与 `affect.py` 的 confidence note 一致）。

---

## 2. 五步循环

```text
 记忆侧                 情绪侧                              记忆侧
┌──────────┐   ┌──────────┐   ┌──────────┐   ┌──────────────┐   ┌──────────┐
│①线索触发  │──▶│②读出标签  │──▶│③部分再激活│──▶│④心境一致性偏置│──▶│⑤再巩固写回│
│  检索     │   │ 当时的    │   │ 当前情绪   │   │ 当前情绪筛选   │   │ 标签被当前 │
│          │   │ 效价/唤醒  │   │ 向标签偏移  │   │ 下一次检索     │   │ 状态更新  │
└──────────┘   └──────────┘   └──────────┘   └──────────────┘   └──────────┘
                    ▲                                               │
                    └──────────── 循环：越想越像，越像越想 ─────────────┘
```

④ 到 ② 的回环在心理学上叫“反刍”（rumination），它既是特征也是风险（见 §8）。

---

## 3. 形式模型

### 3.0 符号

```text
x = (v, a)              当前情绪状态：效价 v ∈ [-1, 1]，唤醒 a ∈ [0, 1]
x_ref = (v_ref, a_ref)  参考点（P6 残留启用时 ref_valence 会缓慢漂移）
x_dev = x - x_ref       当前偏离
m_i                     第 i 条被检索到的记忆
e_i = (e_v, e_a)         记忆 i 的情绪标签（编码时刻的偏离）
r_i ∈ (0, 1)            记忆 i 的检索强度 = recall_probability（引擎已有）
t_i                     记忆 i 的年龄，单位：天（由 created_at 算）
g                       回响增益，g < 1 表示“回响总是弱于原版”
```

### 3.1 ① 编码：给记忆打情绪标签（T1）

存储记忆时（`engine.py` 的 `self.memory.add(` 调用，2026-12-01 晚在 587 行附近，按钩子名定位），记录存储时刻的偏离：

```text
e = x_after - x_ref
```

`x_after` 是本轮事件施加后的情绪状态（存储本来就发生在这之后，顺序不用改）。
已核对：`step()` 内只有 `apply_events` 一处改 `self.affect_state`，所以到存储时它仍是本轮事件后的值。

情绪太弱不打标签，避免中性记忆也产生回响：

```text
if max(|e_v|, |e_a|) < min_tag_intensity:  e = (0, 0)
```

现状：`admission.evaluate` 已经把 `min(1, max(|v|, |a|))` 作为 salience 传入，
所以“情绪强 → 更容易存下来”已经部分存在；这里补的是“存下来时**感觉是多少**”。

### 3.2 ② 消退：标签随时间变淡，负面淡得更快（T4）

```text
f_i = 0.5 ^ (t_i / τ)
τ = τ_neg  当 e_v < 0
τ = τ_pos  当 e_v ≥ 0
τ_neg < τ_pos
```

`f_i ∈ (0, 1]` 是消退系数。默认 `τ_neg = 30` 天、`τ_pos = 120` 天。

### 3.3 ③ 再激活：把标签注入当前情绪（T2，核心公式）

对本次检索到的 k 条记忆（k = 3）：

```text
s = clamp(Σ_i  r_i · f_i ,  0, 1)                         回响强度
d = (Σ_i  r_i · f_i · e_i) / (Σ_i  r_i · f_i)   若分母为 0 则 d = 0   回响方向（二维向量）
Δx = g · s · d                                            情绪脉冲
```

`Δx` 作为一个额外脉冲，与本轮事件的脉冲**一起**传给 `AffectModel.apply_events()`。
这样 `attack_gain`、`max_abs_delta`、`bounds` 三道夹紧自动生效，不需要新写夹紧逻辑。
（此设计决定已确认：走现有管道，不另写夹紧；最终以 A/B 仿真与验收测试为准。）

再加一道独立上限，防止“只想起一件事就被拉走”：

```text
Δx = clamp(Δx, -max_echo, +max_echo)
```

### 3.4 ④ 偏置：当前心境筛选下一次检索（T3）

在检索打分阶段（`activated.recall`，`selected` 抽样之前），给带标签的记忆加一项：

```text
c_i = (x_dev · e_i) / (|x_dev| · |e_i| + ε)     ∈ [-1, 1]   同向为正，反向为负
A_i = A_i + mood_weight · c_i
```

`A_i` 是 ACT-R 激活度，`x_dev` 用**进入本步时**的情绪状态（尚未施加本轮事件）。
实现上可复用 `activation.offset()`，与 spread 的做法一致。没有标签的记忆不受影响。

### 3.5 ⑤ 再巩固：回忆会改写标签（T5，可分期）

被检索到的记忆，标签向“回响之后”的当前偏离微调：

```text
e_i ← clamp(e_i + ρ · (x_dev_after - e_i), bounds)
```

`ρ` 很小（默认 0.05）。每次想起一件事，这件事的感觉就被当下改一点。
这与 P6 参照漂移是同一思想在不同层级：P6 是**性格级**的隐式情绪记忆，这里是**单条记忆级**。

### 3.6 ⑥ 调节：回响增益的个体差异（T6，可选）

```text
g_eff = g · clamp(1 + Σ_t  w_t · (2 · trait_t - 1),  0, 2)
```

`trait_t` 取自 `TRAITS`（prudence / tact / inquiry / liveliness / empathy），`w_t` 默认全 0。
用途：给“心套”调参时，让有的角色多愁善感、有的角色云淡风轻。

---

## 4. 参数表

| 参数 | 配置位置 | 默认 | 含义 | 建议范围 |
|---|---|---|---|---|
| `enabled` | `affect.echo.enabled` | `false` | 总开关（与 residue 一样默认关） | — |
| `gain` | `affect.echo.gain` | `0.3` | 回响增益 g | `0 ~ 0.5`，必须 < 1 |
| `gain_arousal` | `affect.echo.gain_arousal` | `0.3` | 唤醒维度的增益 | `0 ~ 0.5` |
| `max_echo` | `affect.echo.max_echo` | `0.25` | 单步回响脉冲上限（每维） | `0 ~ 0.5` |
| `min_tag_intensity` | `affect.echo.min_tag_intensity` | `0.05` | 低于此值不打标签 | `0 ~ 0.2` |
| `fade_half_life_days` | `affect.echo.fade_half_life_days` | `{negative: 30, positive: 120}` | 消退半衰期 τ_neg / τ_pos | τ_neg < τ_pos |
| `trait_modulation` | `affect.echo.trait_modulation` | `{}` | ⑥ 的 w_t | `-1 ~ 1` |
| `mood_weight` | `memory.activation.mood_weight` | `0.1` | ④ 的偏置权重 | `0 ~ 0.3` |
| `reconsolidation.enabled` | `affect.echo.reconsolidation.enabled` | `false` | ⑤ 开关 | — |
| `reconsolidation.rate` | `affect.echo.reconsolidation.rate` | `0.05` | ⑤ 的 ρ | `0 ~ 0.1` |

配置示例：

```json
"affect": {
  "echo": {
    "enabled": true,
    "gain": 0.3,
    "gain_arousal": 0.3,
    "max_echo": 0.25,
    "min_tag_intensity": 0.05,
    "fade_half_life_days": {"negative": 30, "positive": 120},
    "trait_modulation": {},
    "reconsolidation": {"enabled": false, "rate": 0.05}
  }
},
"memory": {
  "activation": {
    "mood_weight": 0.1
  }
}
```

---

## 5. 数据结构变更

### 5.1 记忆行新增字段

```json
{
  "text": "用户夸了我做的总结",
  "importance": 7.5,
  "affect_tag": {"v": 0.42, "a": 0.18},
  "created_at": 1798700000.0
}
```

- `affect_tag` 是编码时刻的**偏离**，不是绝对值。
- 向后兼容：旧行没有 `affect_tag` → 视为 `e = (0, 0)`，不产生回响，也不参与 ④ 偏置。
- `PersonalityMemory.add()` 增加 `affect_tag: Optional[Dict]` 参数（现有签名：`session_id, turn, text, behavior, tags, importance, admission, memory_key, memory_id`；行里已有 `created_at`，`t_i` 直接用它）。
- **返回项不用改**：`activated.recall()` 返回的是 `{**dict(item["row"]), "activation": ...}`，整行展开，所以 `affect_tag` 存进去就会自动出现在 `recalled` 的每一项里。
- **落盘不用改**：`store.py` 的 `_encode_row / _decode_row` 只加解密 `text`，其余键原样保留。
- 重复命中走 `memory.reinforce()`（不新建行），标签不更新——保留最初编码时刻的标签，符合"编码时刻"的定义。
- `consolidation` 合并多条记忆时，建议按 `importance` 加权平均标签。

### 5.2 审计与输出

`audit` 记录与 `StepOutput` 增加一个 `echo` 块：

```json
"echo": {
  "enabled": true,
  "strength": 0.61,
  "dv": 0.081,
  "da": 0.034,
  "sources": [
    {"turn": 12, "tag_v": 0.42, "tag_a": 0.18, "fade": 0.89, "recall": 0.81}
  ]
}
```

`config.schema.json` 的 strict-mode 需要加上这些 key。

---

## 6. `step()` 内的顺序变更

现在（行号按 2026-12-01 晚、M9 提交后核对）：

```text
apply_events(本轮事件)  →  recall(检索)  →  attention.select  →  ...  →  存储
        L273                  L288              L295                    L587
```

改为：

```text
recall(检索, 用进入本步的 x_dev 做 ④ 偏置)
   →  echo(计算 Δx)
   →  apply_events(本轮事件 + Δx)
   →  ...(其余不变) →  存储时打标签  →  ⑤ 写回
```

检索只依赖 `context_summary`、`turn`、记忆库和 `self.rng`，不依赖本轮事件，所以前移是安全的。
M1–M9 没有改变这一点：`attention.select`（读 `recalled` 和 `affect_state`）、`estimate_subjective_time`（读 `len(recalled)`）都在检索之后，前移后它们读到的 `affect_state` 会是"已含回响"的值——这是预期的。

**随机数顺序已核对，不受影响**：`step()` 里消耗 `self.rng` 的只有三处——检索（L290）、采样（L431）、准入（L491）。`apply_events`、`evidence.update`、`trait_model.drift()` 都不碰 `rng`。把检索挪到 `apply_events` 之前，三处消耗的相对顺序不变，所以**开关关闭时固定种子的输出不会漂移**（T-D 应当逐位成立）。

---

## 7. 一个数值例子

```text
20 天前被夸了一次，当时 v = +0.50（ref = 0）→ 标签 e_v = +0.50
今天被线索带起，检索强度 r = 0.90
正面消退：f = 0.5 ^ (20/120) = 0.89
回响：Δv = 0.3 × 0.90 × 0.89 × 0.50 = +0.12       她有点暖

20 天前被骂了一次，e_v = -0.60
负面消退：f = 0.5 ^ (20/30) = 0.63
回响：Δv = 0.3 × 0.90 × 0.63 × (-0.60) = -0.10      有点堵

100 天后再想同一件事：
负面：f = 0.5 ^ (100/30) = 0.10 → Δv = -0.016        几乎没感觉了
正面：f = 0.5 ^ (100/120) = 0.56 → Δv = +0.076      还有一点暖
```

最后一组就是“旧的争吵淡了，旧的温暖还在”——这是怀旧的计算形态，不是设计出来的文案。

---

## 8. 风险与边界

| 风险 | 表现 | 对策 |
|---|---|---|
| 反刍失控 | 心情差 → 想起坏事 → 更差 → 想起更多坏事 | `mood_weight ≤ 0.3`；`max_echo` 单步封顶；回响不写回 trait；参照漂移 P6 仍有双夹紧 |
| 回响压过真实事件 | 只是想起一件事，反应比被骂还大 | `gain < 0.5`；`max_echo`；回响走同一套 `attack_gain` |
| 情绪抖动 | 每次检索都触发，忽上忽下 | 只对带标签且 `f > 0.05` 的记忆回响；`min_tag_intensity` 过滤中性记忆 |
| 与“重心稳定”冲突 | 回响太大导致性格看起来飘 | 默认参数按“能观测到但不抢戏”标定，用 A/B 仿真确认 |
| 语义澄清 | 被误解为“她有感受了” | 文档与 docstring 明确：统计模拟，不是感受建模 |

---

## 9. 验收标准

| 编号 | 测试 | 期望 |
|---|---|---|
| T-A | 存一条正标签记忆，之后用中性输入触发检索 | `Δv ≈ g · r · f · e_v`，随后按正常半衰期衰减 |
| T-B | 同标签、年龄 10 天 vs 100 天 | 负面回响比值接近 `0.5^(90/30)`；正面接近 `0.5^(90/120)` |
| T-C | 旧行（无 `affect_tag`） | 回响为 0，输出与改动前逐位一致 |
| T-D | `enabled = false` | 输出与改动前逐位一致 |
| T-E | 回响 + 本轮事件同时存在 | 结果仍满足 `max_abs_delta` 与 `bounds` |
| T-F | 负面心境下统计 200 次检索 | 负标签记忆被召回的频率显著高于基线 |
| T-G | 同一记忆连续 50 轮被检索、无外部事件 | 情绪有界且收敛，不发散 |
| T-H | ⑤ 开启：检索一次后 | 标签向当前偏离移动了 ρ 比例 |

仿真脚本建议：`scripts/sim_emotional_echo.py`，沿用 `sim_affect_channel.py` 的 A/B 结构，
输出 `out/sim_affect/emotional_echo_ab.png`。

---

## 10. 分期

```text
阶段 1（核心）  ① 打标签  ② 消退  ③ 回响            三个公式，三个参数
阶段 2          ④ 心境一致性偏置                      一个参数
阶段 3          ⑤ 再巩固  ⑥ 特质调节                  可选
```

阶段 1 完成后即可回答那条鱼的问题：“想起那件事时，她会有当时的一部分感觉。”

---

## 11. 给 DSH 的问题清单

1. ~~`recall()` 前移会改变 `self.rng` 的消耗顺序~~ **已核对不会**（见 §6）。请 DSH 用 T-D 复核一次即可；若测试仍漂移，说明有我没看到的 rng 消耗点，请指出来。
2. `activation_score()` 的签名要不要加 `mood_dev` 参数，还是像 spread 那样事后用 `offset()` 加上去？
3. `consolidation` 合并后的记忆如何继承标签（建议 `importance` 加权平均）。
4. `config.schema.json` strict-mode 下新增 key 的最小改动范围。
5. 与 `22_mind_dimensions_plan.md` 的 D05 / D11 是否有重叠或冲突，本方案应归入哪一项。
