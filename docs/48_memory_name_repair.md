# 记忆污染与名字恢复

日期：2026-12-02

## 现象

桌宠知道名字，但会回答“记不起你的名字”。

## 根因

不是 `user_model` 丢失，而是旧 idle 回复被写进记忆：

```text
那个叫的嘞，我也没听出个头尾。
请从记忆或桌面上正在做的事里挑一个具体的话题……
```

召回后进入 `attention` / `inner_thought`，与：

```text
身份：小鱼
```

冲突，模型跟着旧记忆回答。

## 修复

```text
1. is_synthetic_prompt 扩展标记
2. recall() 跳过合成/污染记忆
3. memory.add() 继续拒绝污染文本
4. user_model.display_name 缺省时回填 identity.name
5. prompt 增加【用户身份·最高优先级】
```

## 数据清理

一次性清理：

```text
memory_deleted = 78
memory_active = 37
attention_rows_removed = 3
display_name_updates = 2
```

备份：

```text
out/personality_memory.jsonl.bak-name-fix-20261202-194115
out/plugin_sessions.db.bak-name-fix-20261202-194115
```

## 验证

`/v1/decide` 现在包含：

```text
身份：小鱼
对象：小鱼
【用户身份·最高优先级】用户叫 小鱼；……
```

且 prompt 中不再出现：

```text
请从记忆或桌面上
我也没听出个头尾
```
