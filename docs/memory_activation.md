# 记忆激活：忘却不是删除

> 目标：把「记忆一直存在，只是激活值下降；线索合适时概率召回」落成可配置、可审计的实现。
>
> 人格参数与记忆激活是两条独立回路：召回只改变“它知道什么”，不改 `θ`、不改 trait bounds、不改 adaptive state。

## 1. 理论映射

| 来源 | 借什么 | 不借什么 |
|---|---|---|
| ACT-R（Anderson） | 基础激活 `B=ln(Σ t^-d)`、访问强化、线索匹配、阈值召回 | 不声称复刻完整认知架构 |
| 扩散激活 / Synapse 类 | 线索可连带抬高相关记忆 | 暂不做记忆之间的图传播 |
| 漏电积分 / SynapticRAG 类 | 时序与阈值触发 | 暂不做脉冲神经网络 |
| Oblivion 类 | 低激活是“潜伏”，不是删除 | 不做睡眠巩固 |
| neuromemory-ai 类 | 工作/核心分层、间隔复习强化 | 不引入外部向量库 |

## 2. 公式

```
B_i = ln( Σ_j age_j^-d )
A_i = B_i + w_sem * relevance_i + w_imp * (importance_i - 5)/5 + ε
P(recall_i) = sigmoid( (A_i - τ) / scale )
```

- `age_j`：第 j 次访问距当前时刻的间隔，由 epoch 秒换算为**天**（最小 0.5 秒对应的天数）；
- `d`：按天计的衰减系数，默认 0.5；
- `relevance`：查询与记忆的词面重合（当前是 bigram Jaccard）；
- `importance`：边界/承诺/冲突/偏好的 1–10 分；
- `ε`：高斯噪声，默认 σ=0.25；
- `τ`：召回阈值，默认 -0.75；`scale=0.25`；
- 只有 `relevance > 0` 的候选才参与，避免无关记忆被噪声拉进来。

## 3. 三级激活

| 级别 | 条件 | 行为 |
|---|---|---|
| working | `A ≥ 1.0` | 高激活，可直接进上下文 |
| archival | `-0.5 ≤ A < 1.0` | 中等激活，线索匹配时召回 |
| cold | `A < -0.5` | 长期冷存储，只有强线索才可能召回 |

低激活**不删除**，也不从库中移除；只是 `P(recall)` 很低。

## 4. 访问强化

- 每次真正被召回，`access_turns` 追加当前轮次；
- 只保留最近 `max_accesses` 次（默认 20）；
- 下一次 `B_i` 因多了一个较新的 `age` 而升高；
- 同一轮重复召回会重复追加，生产上由请求粒度控制。

## 5. 扩散激活（支持多跳）

一条线索命中的种子记忆，会把激活临时传给与它共享词面/行为的邻近记忆；可以继续传一跳：

```
edge = Jaccard(tokens) * (1 / (1 + turn_gap / time_window))
a_{h+1}(v) = max_u [ a_h(u) * gain * hop_decay * edge(u,v) / sqrt(deg(u)) ]
```

- 只从种子激活 `> 0` 出发；
- `max_hops` 默认 2，`beam` 默认 8；
- 扇出按 `sqrt(deg)` 归一化，避免 hub 词把所有记忆拉进来；
- `min_edge` 过滤弱边，`min_activation` 低于阈值停止传播；
- 访问集合防环；
- 邻近记忆即使对原查询 `relevance=0` 也可以被拉起；
- 扩散是临时的，不写入 `access_turns`；只有最终被召回才强化；
- 审计记录 `spread_from`、`spread_hops`、`spread_path`（逐跳 from/to/edge）。

配置：

```json
"spread": {
  "enabled": true,
  "gain": 2.0,
  "max_neighbors": 5,
  "min_edge": 0.1,
  "time_window": 20,
  "same_behavior_bonus": 0.1,
  "max_hops": 2,
  "hop_decay": 0.5,
  "beam": 8,
  "min_activation": 0.05
}
```

## 6. 睡眠巩固

离线把多次共同激活的记忆合并成一条更高层事实：

- 按共享 token 聚类，至少 `min_group` 条、总访问次数 `min_access`；
- 保守过滤：代词/动词开头的 bigram（「我答」「帮你」）和合成提示不参与，宁可少合并；
- 生成 `kind=consolidated` 的新行，文本是 `关于「实体」：事实1；事实2`；
- `importance` 取组内最大值 + 1，`source_turns` 保留来源；
- 原始行不删除，只写 `consolidated_into`，召回时减 `penalty`（默认 0.75）；
- 合并后的行不会被再次合并；重复运行返回 `created: 0`。

```powershell
python scripts/consolidate_memory.py --session main --dry-run
python scripts/consolidate_memory.py --session main --apply
python scripts/consolidate_memory.py --session main --apply --llm   # 用配置的 LLM 归纳

# 每日扫一遍所有会话，只出报告
python scripts/consolidation_sweep.py --dry-run
```

定时示例（Windows，每天 03:00 只跑 dry-run，人工看报告后再 apply）：

```powershell
schtasks /Create /SC DAILY /ST 03:00 /TN ChubbyfishConsolidation `
  /TR "python D:\Chubbyfish\scripts\consolidation_sweep.py --dry-run"
```

配置：

```json
"consolidation": {
  "enabled": true,
  "min_group": 2,
  "min_access": 2,
  "penalty": 0.75,
  "max_groups": 3,
  "max_summary_chars": 240
}
```

## 7. 配置

```json
"memory": {
  "activation": {
    "enabled": true,
    "decay": 0.5,
    "noise": 0.25,
    "threshold": -0.75,
    "scale": 0.25,
    "semantic_weight": 1.0,
    "importance_weight": 0.15,
    "working": 1.0,
    "archival": -0.5,
    "max_accesses": 20
  },
  "spread": {
    "enabled": true,
    "gain": 2.0,
    "max_neighbors": 5,
    "min_edge": 0.1,
    "time_window": 20,
    "same_behavior_bonus": 0.1,
    "max_hops": 2,
    "hop_decay": 0.5,
    "beam": 8,
    "min_activation": 0.05
  },
  "consolidation": {
    "enabled": true,
    "min_group": 2,
    "min_access": 2,
    "penalty": 0.75,
    "max_groups": 3,
    "max_summary_chars": 240
  }
}
```

关闭后回退到旧版 `relevance + importance + recency` 排序。

## 8. 审计

审计记录：

```json
"memory_recalled": 1,
"memory_activation": [
  {"turn": 3, "activation": 0.42, "level": "archival"}
]
```

`StepOutput.memories` 里保留文本，供 `chat_directive` 的 `【相关记忆】` 使用；审计只记非文本字段。

## 9. 设计契约

1. 记忆永不因低激活被删除；删除只由保留期/容量上限触发；
2. 召回是概率的，允许返回空；
3. 激活超参数全部可配置；
4. 召回不修改人格参数；
5. 旧明文记忆仍可读，新记忆加密落盘；
6. 任何召回都要能解释为 `base + semantic + importance + noise`。

## 10. 和普通向量 RAG 的区别

| 普通 RAG | 本实现 |
|---|---|
| 相似度高就取 top-k | 先算激活，再按概率召回 |
| 没有时间衰减 | 幂律衰减 |
| 取过不影响以后 | 访问强化基础激活 |
| 低分可能被删 | 低分只是 latent |
| 人格与记忆混在 prompt | 记忆回路与人格回路分开 |

## 11. 后续

- 用真实日志校准 `d / τ / scale`；
- 记忆之间做扩散激活（Synapse 方向）；
- 睡眠巩固：把多次共同激活的记忆合并成一条更高层事实；
- 与 C 阶段标注结合，验证“该想起时想起、不该想起时不硬塞”。

## 12. 入库门槛：salience

**入库和召回是两层**，不能混：

| 层 | 决定 |
|---|---|
| 入库 | 这条事实值不值得记（salience / 概率） |
| 召回 | 已经记住的事实，此刻能不能想起（ACT-R 激活） |

### 12.1 硬契约 bypass

显式“记住/别忘”、边界、承诺直接 `STORE`，不抽签：

```json
{"forced": true, "forced_reason": "explicit_remember", "probability": 1.0, "roll": null}
```

### 12.2 软证据概率

```
s = 0.40*explicit + 0.20*min(repeat/3,1) + 0.20*affect
  + 0.15*commit + 0.10*novelty - 0.30*trivial
p = floor + (ceil-floor) * sigmoid(steep*(s-mid))
```

默认 `floor=.02, ceil=.98, mid=.5, steep=8`；**只抽一次** `roll`，审计记录同一个值。

### 12.3 与 ACT-R 分开

- 入库写 `importance = max(旧重要性, 1+9*salience)`；
- `base_activation` 仍由 `access_turns` 算，**不写入 salience**；
- 重复事实不新增，`reinforce` 已有条目并记录 `duplicate_of`。

### 12.4 审计

主审计记录增加：

```json
"memory_admission": {
  "decision": "STORE",
  "forced": false,
  "salience": 0.63,
  "probability": 0.74,
  "roll": 0.41,
  "evidence": {...},
  "weights_version": "salience-v1"
}
```

没有第二个 audit 文件；同一 `run_id/turn` 可复算。

## 13. Memory broker API

给宿主单独调用，不必只从 `/v1/decide` 的 directive 里间接拿记忆。

```http
POST /v1/memory/recall
{"session_id":"s1","text":"资料查到了吗","k":5,"turn":12}
```

返回：

```json
{
  "session_id": "s1",
  "count": 2,
  "memories": [
    {"text":"答应帮你查资料","activation":0.83,"activation_level":"working"}
  ]
}
```

```http
POST /v1/memory/admit
{"session_id":"s1","text":"记住，我不喜欢被催","turn":12}
```

返回：

```json
{
  "decision": "STORE",
  "stored": true,
  "admission": {"forced": true, "forced_reason": "explicit_remember"},
  "evidence": {...}
}
```

- `admit` 和 engine 共用 `chubbyfish/admission.py`，规则一致；
- 重复条目只 `reinforce`，返回 `duplicate_of`；
- `recall` 默认走 ACT-R，`k` 上限 20；
- 宿主可以只注入 Chubbyfish 召回，Mao/livingmemory 作为 fallback。

### 13.1 删除与纠正

```http
POST /v1/memory/delete
{"session_id":"s1","memory_key":"preferred_drink"}
```

```http
POST /v1/memory/correct
{"session_id":"s1","memory_key":"preferred_drink","text":"记住，我现在喜欢茶","turn":2}
```

- `memory_key` 是宿主（如 Mao 的 `structured_memories.memory_key`）的稳定事实槽位；
- 删除是软删除 `status=deleted`，召回过滤，不物理丢失；
- 纠正是 `status=superseded` + 新 active 行，保留 `corrected_from`；
- 同一 `memory_key` 只保留一条 active；
- 迁移可以传 `force=true` 绕过 `is_memorable`，但仍写 `memory_key` / `source=migration`；
- 同 key 不同文本返回 `CONFLICT`，不会静默覆盖。

### 13.2 反向同步 outbox

删除/纠正会追加：

```text
<audit_dir>/memory_sync.jsonl
```

事件：

```json
{"event_id":"...","action":"delete|correct","session_id":"...","memory_key":"...","text":"...","ts":"..."}
```

- 文件权限 600；
- 宿主侧 `sync_outbox.py` 转发到 Mao；
- `event_id` 幂等，Mao 侧有 `chubbyfish_memory_sync_events` 去重。


