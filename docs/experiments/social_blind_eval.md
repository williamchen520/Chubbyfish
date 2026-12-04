# 社会层盲评协议（SL-08）

状态：协议已实现，尚未收集真人评分  
日期：2026-12-04  
关联：[57 社会层统计模型](../57_social_layer_statistical_models.md)

## 1. 目的

社会层没有 ground truth。不能因为“更像人”就默认社会层有效，也不能因为“算得准”就默认体验更好。

这份协议同时测三个维度：

```text
1. 像人 / 自然度
2. 连续性：前后是否像同一个人在同一天
3. 被建模感：是否感到“她在算我”
```

第 3 项单列，因为社会层存在倒 U 曲线：太不准不像人，太准像被监控。

## 2. 两组

```text
A = social.enabled = false   （现状）
B = social.enabled = true    （社会层）
```

除社会层开关外，其他配置、模型、记忆、prompt 必须相同。

## 3. 输入

同一串真实用户输入，至少 30 轮，覆盖：

```text
寒暄
求助
冷淡
冲突
久别重逢
```

A/B 各生成一份 assistant 回答，导出为 JSONL：

```jsonl
{"text": "..."}
```

或纯文本逐行。

## 4. 生成盲评包

```powershell
python -m experiments.social_blind_eval `
  --off out/social_off.jsonl `
  --on  out/social_on.jsonl `
  --out out/social_blind_eval `
  --seed 17
```

输出：

```text
rating_packet.md   给评分者，不含 A/B
scores.csv         评分模板
key.json           A/B 映射，评分者不可见
```

每对回答在 `rating_packet.md` 里随机排序。

## 5. 评分

5 点量表：

```text
1 = 完全不像
2 = 不太像
3 = 一般
4 = 比较像
5 = 非常像
```

每位评分者独立评分，不讨论，不看 key。

## 6. 判定

```text
通过：
  naturalness_gain > 0
  continuity_gain > 0
  modelled_feeling_delta <= 0

Kill：
  modelled_feeling_delta > 0
  naturalness_gain <= 0
```

`naturalness_gain` 和 `continuity_gain` 是 B − A 的均值差。

## 7. 分析

当前 `analyze()` 是纯函数；把 `scores.csv` 和 `key.json` 读入后调用即可：

```python
from experiments.social_blind_eval import analyze, read_scores
import json

scores = read_scores("out/social_blind_eval/scores.csv")
key = json.load(open("out/social_blind_eval/key.json", encoding="utf-8"))
print(analyze(scores, key))
```

## 8. 当前边界

```text
协议与脚本已实现
没有真实评分数据
没有跑 A/B 生成
没有把社会层接进行为
```

在有人工评分之前，社会层保持默认关闭。
