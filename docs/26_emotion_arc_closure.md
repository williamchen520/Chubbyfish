# 情绪闭环收束

状态：完成  
日期：2026-12-01  
范围：情绪 episode → 叙事心结 → 修复 → 关系状态

本文只收束最后三项，不再增加新机制。

---

## 1. 三项总览

```text
① 心结被回忆时降低强度
② 道歉 / 修复后关闭 unresolved
③ 心结与关系状态联动
```

---

## 2. ① 回忆降低强度

实现：

```text
emotion.relieve(episodes, recalled, cfg)
```

命中条件：

```text
recalled.kind == "emotion_knot"
recalled.memory_id == episode.memory_id
```

效果：

```text
felt / expressed × (1 - 0.08)
```

边界：

```text
只有真的召回才生效
不删除 emotion_knot 记忆
不改变未召回的心结
```

---

## 3. ② 道歉 / 修复关闭 unresolved

检测：

```text
payload.repair = true
或
对不起 / 抱歉 / 我错了 / 是我不好 / 不该 / sorry / apologize / 原谅我
```

实现：

```text
emotion.repair(episodes, cfg)
rate = 0.8
close_threshold = 0.15
```

效果：

```text
负向 episode 强度大幅下降
仍高于阈值时压到 0.1485
从 user_model.unresolved 移除
emotion_knot 记忆仍然保留
```

这不是“删除历史”，而是：

```text
关闭当前心结
保留发生过的事实
```

---

## 4. ③ 心结与关系状态联动

实现：

```text
emotion.relationship_tie(episodes, states, cfg)
```

规则：

```text
unresolved severity
  → trust / safety / rapport / patience 的软上限
  → 当前值高于 cap 才下压
  → 没有心结时由正常反馈恢复
```

默认：

```text
trust     cap 0.82
safety    cap 0.78
rapport   cap 0.65
patience  cap 0.65
```

边界：

```text
不是每轮固定扣关系
不会把关系直接锁死
修复后软上限消失
```

---

## 5. 端到端验收

新增测试：

```text
test_emotion_arc_end_to_end
```

流程：

```text
hostile
  → 产生 anger + memory_id + unresolved
recall 同一句话
  → emotion_relief 非空
道歉
  → repair.closed 非空
  → user_model.unresolved 清空
```

同时：

```text
test_unresolved_knot_caps_relationship_states
test_relationship_tie_is_applied_to_session
```

验证：

```text
unresolved → relation cap
```

---

## 6. 设计结论

```text
事件 → affect → episode
episode → 跨轮 / 跨 session
强负向 episode → 叙事心结
心结 → 反刍 / 回忆削弱 / 关系软上限
道歉 → 关闭当前心结，但不删除记忆
```

最终状态不是：

```text
永远开心
```

而是：

```text
会记住
会积累
会反刍
会被回忆削弱
会因修复关闭当前心结
但不会瞬间恢复信任
```

---

## 7. 边界

```text
不自动生成虚假的道歉
不因一次修复重写人格
不删除 emotion_knot
不把关系锁死在低值
不把反刍变成无限循环
```

本轮结束，不再扩展新机制。
