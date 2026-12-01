# Falsification Card 0001：Emotional Echo

- 模块：`emotion.echo`
- 状态：stable
- 相关：`chubbyfish/echo.py`、`tests/test_echo.py`、`docs/23_emotional_echo_design.md`

## Claim

记忆被召回时，会带回一部分编码时的情绪偏差；正负标签按不同半衰期衰减。

## Prediction

召回一条带负 `affect_tag` 的 `emotion_knot` 后：

```text
Δvalence < 0
Δvalence 的绝对值随年龄增加而下降
正面标签的衰减慢于负面标签
```

## Measurement

```text
tests/test_echo.py::test_negative_and_positive_have_asymmetric_fade
tests/test_echo.py::test_echo_flows_through_engine_recall
audit 字段：echo.dv / echo.da / echo.sources
```

## Pass threshold

```text
|Δv| ≤ max_echo (0.25)
负标签 20 天 echo < 正标签 20 天 echo
enabled = false 时 Δv = Δa = 0
```

## Kill criterion

```text
开/关 echo 对召回后的 affect 与行为分布均无显著差异
或 echo 反复越界，导致情绪无法回到 bounds
或同一记忆连续 50 轮召回后仍单调发散
```

## Ablation

```json
"affect": {"echo": {"enabled": false}}
```

对比：

```text
echo on  vs echo off
Δvalence / 召回选择 / 行为 TVD
```

## Rollback

```text
affect.echo.enabled = false
```

不需要迁移；旧记忆没有 `affect_tag` 时自动零回响。

## Evidence

```text
tests/test_echo.py（4 个测试）
audit.jsonl 的 echo / affect_drivers
```

注意：当前是统计仿真，不是“真实感受”的测量。
