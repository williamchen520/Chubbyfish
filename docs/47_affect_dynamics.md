# 情绪动力学 P0：微噪声、软饱和、基线带

状态：已启用（`chubby_ab` / `mao`）  
日期：2026-12-02

## 1. 为什么改

旧 `affect` 是确定性的 OU：

```text
事件之间指数衰减
没有微噪声
硬 clamp 到 ±1
```

结果：

```text
没有事件时完全静止
连续事件后长期贴边
看起来像“回到原值”
```

## 2. 微噪声

配置：

```json
"noise": {
  "enabled": true,
  "sigma_valence": 0.02,
  "sigma_arousal": 0.015,
  "seed": 17
}
```

每次 `advance()` 加一个小高斯扰动：

```text
σv = 0.02
σa = 0.015
```

噪声按 `sqrt(min(dt, 1))` 缩放，避免长时间断档后突然跳很大。

## 3. 软饱和

配置：

```json
"soft_margin": 0.03
```

靠近边界时压缩：

```text
越接近 ±1，增量越小
不再精确钉在 ±1
```

## 4. 基线带

配置：

```json
"band": {
  "valence": 0.25,
  "arousal": 0.15
}
```

含义：

```text
valence 正常带：ref_valence ± 0.25
arousal 正常带：ref_arousal ± 0.15
```

阈值不是目标值：

```text
带内      正常波动
带外      值得注意
极端阈值  报警
```

## 5. 语义

```text
情绪好   → 在基线上方的小幅波动
情绪差   → 偏离基线，但不会永久贴边
恢复     → 回到基线，不是回到事件前的值
```

## 6. 适用范围

目前只在：

```text
chubby_ab
mao
```

启用；`chubby_calm` 等仍保持确定性，便于对照实验。

## 7. 测试

```text
test_noise_moves_off_baseline_without_events
```

验证：

```text
无事件时仍会变化
始终在 bounds 内
```

## 8. P1：echo 限制

`chubby_ab` 的 echo 配置：

```json
{
  "neutral_guard": true,
  "cooldown_turns": 4,
  "max_per_memory": 2,
  "repeat_penalty": 0.5
}
```

含义：

```text
中性输入不触发 echo
同一记忆 4 回合冷却
同一记忆最多 2 次 echo
第二次强度乘 0.5
```

`mao` 保留 neutral_guard=false，便于对照。

## 9. P2：body 影响上限

配置：

```json
"body_bias": {
  "gain": 0.6,
  "max_abs": 0.15,
  "neutral_guard": true
}
```

含义：

```text
低精力/高睡眠债仍会影响情绪
但中性输入不再被 body 每回合拉低
单次 body 影响上限 ±0.15
```

body state 仍会通过 summary 影响表达，例如：

```text
精力偏低 → 优先短句
睡眠债偏高 → 降低耐心
```

## 10. P2b：body_state 按 session 隔离

schema 10 新增 `body_states_v2`：

```text
PRIMARY KEY(personality, session_id)
```

行为：

```text
decide / body_get / body_update
  → 优先读 session 对应 body
  → 没有 session 行就从默认值开始
  → 不再继承其他 session 的疲劳
```

旧的 `body_states` 会以 `session_id=''` 迁移为全局兼容行；新 session 不读它。

## 11. 后续

```text
P3：关系慢变量 + 噪声
P4：监控画基线带与断档标记
```
