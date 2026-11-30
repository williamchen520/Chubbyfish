# personality_spec.md — 人格契约规范 v1.0

> 本文件是 `contracts/personalities/*.json` 的**人读规范**；机器校验以 `contracts/config.schema.json` 为准。两者冲突时，schema 优先，并应提 issue 修正本文件。

## 0. 一句话定义

一个人格 = 一个**五维基线向量** + 一组**硬边界** + 一份**可选的慢漂移**目标。
它不包含任何提示词、不包含行为概率（行为概率由 `behavior_codemap.json` 与当前情绪共同决定）。

## 1. 文件族与合并顺序

运行时配置由两份 JSON 深合并而成：

```
behavior_codemap.json            # 共享契约：行为池、场景表、调制矩阵、情绪动力学、采样、审计
   ← 深合并 ← personality.overrides   # 角色私有覆盖（可选，例如更低的采样温度）
   ← 挂载   ← {"personality": <personality 文件内容>}
   → 通过 config.schema.json 校验 → 一致性检查 → 计算 config_digest
```

- `overrides` 只允许出现在人格文件中，加载时会被弹出，不参与 digest 以外的运行。
- `config_digest` 是合并后配置的 SHA-256 前 16 位，写入每条审计记录，用于复现。
- 路径类字段（`audit.path`、`sampling.mlp_weights`）不计入 digest。

## 2. 人格文件顶层字段

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `id` | string, `^[a-z][a-z0-9_]{2,31}$` | 是 | 稳定标识，用于日志、A/B、模型权重命名 |
| `label` | string | 是 | 展示名（中文），仅用于 UI 与报告 |
| `description` | string | 否 | 一句话人设说明；**不进入提示词**，只做文档 |
| `version` | string | 否 | 人格版本，建议 `1.0` |
| `ocean` | object | 否 | 五因素原始分，0–1，用于溯源与自动推导 |
| `traits` | object | 二选一 | 五维基线，0–1；缺省时由 `ocean` + `ocean_to_cf5` 推导 |
| `bounds` | object | 否 | 每维 `[lo, hi]` 硬边界；缺省为 `[0,1]` |
| `drift` | object | 否 | 慢漂移；缺省关闭 |
| `overrides` | object | 否 | 对 codemap 的局部覆盖 |

> `traits` 与 `ocean` 至少给一个。两者都给时以 `traits` 为准，`ocean` 仅作溯源——这是有意的：调参时以人工标定的五维为准，OCEAN 只是入口。

## 3. 五维语义（Chubbyfish Five, CF-5）

| 维度 | 中文 | 高值含义 | 主要影响的行为 |
|---|---|---|---|
| `prudence` | 审慎度 | 先权衡再下结论，愿意暴露不确定性 | `deliberate` ↑，`banter` ↓ |
| `tact` | 委婉度 | 顾及对方面子，避免直给否定 | `soothe` ↑，`terse` ↓ |
| `inquiry` | 追问意愿 | 信息不足时倾向先问清 | `probe` ↑ |
| `liveliness` | 活跃度 | 主动开启话题、接梗 | `banter` ↑，`deliberate` ↓ |
| `empathy` | 共情倾向 | 先接住情绪再谈事 | `soothe` ↑，`terse` ↓ |

这五维不是 OCEAN 的替代品，而是**面向对话姿态的投影**。投影矩阵在 `behavior_codemap.json#ocean_to_cf5`，规则：

```
trait = Σ w_i · x_i  (w_i ≥ 0)
      + Σ |w_j| · (1 - x_j)  (w_j < 0，反向贡献)
      + (1 - Σ|w|) · 0.5     (剩余质量给中性 0.5)
```

因此结果一定是 `[0,1]` 内的凸组合，可复现、可解释。默认矩阵：

| 目标 | O | C | E | A | N |
|---|---|---|---|---|---|
| prudence | — | +0.75 | −0.10 | — | −0.15 |
| tact | — | +0.10 | — | +0.70 | −0.20 |
| inquiry | +0.55 | −0.20 | +0.25 | — | — |
| liveliness | +0.20 | — | +0.65 | — | −0.15 |
| empathy | +0.10 | — | — | +0.65 | −0.25 |

## 4. 硬边界（bounds）

- 每个维度一对 `[lo, hi]`，必须满足 `0 ≤ lo ≤ hi ≤ 1`，且**基线值必须落在区间内**，否则加载失败。
- 每次写入（初始化、漂移、外部更新）都经过 `clamp`，越界不会静默通过：审计记录里会出现 `trait_out_of_bounds` 告警（若绕过 clamp 的路径被引入）。
- 边界的用途：给「同一个人」保留合理波动空间，同时禁止人设被一次对话改写。建议宽度 0.15–0.30。

## 5. 慢漂移（drift）

```json
"drift": {"enabled": true, "rate": 0.04, "max_step": 0.008, "target": {...}}
```

- `delta = clamp((target - current) * rate, -max_step, +max_step)`，每次至多一步。
- `max_step` 上限被代码强制为 `0.01`（超过会抛 `ValueError`）：单次变化低于人的即时感知阈值，这是需求里写死的约束。
- 漂移默认**关闭**。开启后建议同时记录 `drift` 的累计位移，便于做「人格是否仍可识别」的回归测试。
- 漂移只改基线，不改历史审计；历史记录保留当时的 traits，因此任何一步都可重放。

## 6. 场景与行为标签

- 行为池顺序由 `behaviors.order` 决定，**所有概率向量的下标都依赖这个顺序**；新增/删除行为必须同步重训路线 B。
- 场景键名是稳定契约；新增场景需要：
  1. 在 `scenarios` 增加一条，`base_logits` 必须覆盖全部行为；
  2. 在调用方增加场景判定逻辑（记忆层/规则层）；
  3. 重跑 `harness/run_ab.py` 与路线 B 数据集。
- 场景的 `cue_events` 只是提示，不自动触发情绪；情绪必须由调用方显式传入 `EmotionEvent`，避免「场景一出现就自动悲伤」的隐式耦合。

| 场景 | 语义 | 典型线索 |
|---|---|---|
| `casual_chat` | 无任务目标的社交 | 寒暄、兴趣、沉默后回归 |
| `task_request` | 边界清晰的任务 | 明确动词 + 明确对象 |
| `ambiguous_request` | 目标/对象/约束缺失 | 「那个」「看着办」 |
| `user_distress` | 低落、挫败、焦虑 | 自我否定、疲惫表达 |
| `user_praise` | 感谢、认可 | 正向评价 |
| `user_hostility` | 指责、讽刺 | 否定能力、攻击性措辞 |
| `tool_result` | 工具返回后 | 检索/计算/查询完成 |
| `closing` | 收尾 | 告别、疲劳 |

## 7. 情绪事件

事件表在 `behavior_codemap.json#affect.events`，每个事件是二维脉冲 `(Δvalence, Δarousal)`，由调用方按 `intensity ∈ [0,2]` 缩放。事件只在**被显式传入**时生效。

新增事件必须同时给出 `valence` 与 `arousal`，并建议在 `scenarios[*].cue_events` 中登记它常出现的场景（仅文档用途）。

## 8. 采样与审计

| 字段 | 默认 | 约束 | 说明 |
|---|---|---|---|
| `sampling.temperature` | 1.0 | 0.05–5 | 越低越接近 argmax；不建议 < 0.5，会削弱「例外」 |
| `sampling.prob_floor` | 0.02 | `0 ≤ floor < 1/\|B\|` | 每个可用分支的概率下限；保证例外永远存在 |
| `sampling.jump_alert_tvd` | 0.55 | 0–1 | 同场景相邻两步概率 TVD 超阈值即告警 |
| `sampling.mlp_weights` | `out/mlp_policy.npz` | — | 路线 B 权重路径 |
| `audit.enabled` | true | — | 关闭仅用于批量仿真提速 |
| `audit.path` | `out/audit.jsonl` | — | 追加写，每行一条决策 |

## 9. 不变量清单（每条都有对应测试）

1. `Σ p = 1`，且每个 `p ∈ [0,1]`。
2. 不可用分支概率严格为 0（`tool_report` 在 `tool_available=false` 时）。
3. 可用分支概率 `≥ prob_floor`。
4. 基线 traits ∈ bounds ⊂ [0,1]。
5. 单次漂移 `|Δ| ≤ 0.01`。
6. 情绪事件不改变 traits（对象层面无引用）。
7. 同一 `seed` + 同一配置 ⇒ 同一行为序列。
8. 审计记录包含复现所需的全部字段（traits/affect/logits/probs/sampled/config_digest）。

## 10. 作者指南：新增一个人格

```powershell
# 1) 复制模板
Copy-Item contracts/personalities/chubby_calm.json contracts/personalities/chubby_mine.json
# 2) 改 id / label / ocean（或直接给 traits）
# 3) 设定 bounds（围绕基线 ±0.15）
# 4) 校验
python -m chubbyfish.cli info --personality chubby_mine
# 5) 跑演示，确认没有越界告警
python -m chubbyfish.cli demo --personality chubby_mine
```

只改 `ocean` 时，先跑 `info` 看推导出的五维是否落在你写的 bounds 内；不在就先放宽 bounds 或改 `ocean_to_cf5`。

## 11. 版本与兼容

- `meta.codemap_version` 变更 = 行为语义变更，需要重跑 Harness 与路线 B 数据集。
- 人格文件自身 `version` 只影响文档，不影响 digest（digest 覆盖实际数值）。
- 路线 B 权重记录训练时的 `config_digest` 与特征维度；加载时维度不符会显式报错，不会静默输出垃圾概率。
