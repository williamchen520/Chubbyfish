# Falsification Card 模板

> 用于 L3 行为机制。没有这张卡，不进入 `stable`。

## Claim

一句可被推翻的主张。

## Prediction

如果 Claim 成立，应该观察到什么。

## Measurement

用什么指标、什么数据、哪条测试或实验测量。

## Pass threshold

达到什么数值算通过。

## Kill criterion

什么结果说明 Claim 不成立，机制应删除或默认关闭。

## Ablation

关掉哪个配置、对比什么指标。

```text
enabled = true  vs  enabled = false
```

## Rollback

出问题时如何关闭、回滚或恢复默认值。

## Evidence

当前证据：测试路径、实验报告、审计样本。
