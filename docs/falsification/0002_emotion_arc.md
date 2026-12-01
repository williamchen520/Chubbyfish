# Falsification Card 0002：情绪弧（回响后的修复与关系）

- 模块：`emotion.episodes`、`emotion.repair`、`emotion.relationship_tie`
- 状态：stable
- 相关：`chubbyfish/emotion.py`、`tests/test_emotion_episodes.py`、`docs/26_emotion_arc_closure.md`

## Claim

离散情绪可以跨轮、跨 session 存在；强负向心结会限制关系状态；一次明确修复会关闭当前 unresolved，但不会删除叙事记忆。

## Prediction

```text
hostile → unresolved 非空
recall 同一句话 → emotion_relief 非空
道歉 → repair.closed 非空，unresolved 清空
unresolved 存在时 → trust/safety/rapport 受软上限约束
修复后 → 软上限消失，关系可逐步恢复
```

## Measurement

```text
tests/test_emotion_episodes.py::test_emotion_arc_end_to_end
tests/test_emotion_episodes.py::test_repair_closes_unresolved_knot
tests/test_emotion_episodes.py::test_unresolved_knot_caps_relationship_states
tests/test_emotion_episodes.py::test_relationship_tie_is_applied_to_session
```

## Pass threshold

```text
hostile 后 unresolved 非空
recall 后 emotion_relief 非空
repair 后 unresolved 为空
repair 后 closed 非空
tie 后 trust ≤ cap
```

## Kill criterion

```text
道歉后 unresolved 仍不下降
或 repair 后关系状态无变化
或 tie 让关系永久锁死、无法通过正常互动恢复
或一次修复直接删除 emotion_knot 记忆
```

## Ablation

```json
"emotion": {
  "repair": {"enabled": false},
  "relationship_tie": {"enabled": false},
  "recall_relief": {"enabled": false}
}
```

对比：

```text
repair on/off
tie on/off
relief on/off
```

## Rollback

```text
emotion.repair.enabled = false
emotion.relationship_tie.enabled = false
emotion.recall_relief.enabled = false
```

## Evidence

```text
tests/test_emotion_episodes.py（12 个测试）
tests/test_user_model.py（emotional_stance）
session audit 的 repair / emotion_relief / affect_drivers
```

注意：一次道歉关闭的是“当前心结”，不是“关系立即恢复”。
