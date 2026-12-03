# Falsification Card 0003：Recall 校准（元认知层）

- 模块：`memory.activated`（挂接 efficacy 账本）
- 状态：draft（依赖 `docs/50_memory_audit_and_efficacy_pre_research.md` 的 E-05 账本落地；E-06 校准数据积累 ≥2 周后进入可测状态）
- 相关：`chubbyfish/activation.py`、`chubbyfish/memory/activated.py`、`docs/50_memory_audit_and_efficacy_pre_research.md` §3、`docs/memory_activation.md`

## Claim

`P(recall)` 是有效的自我认知：激活分高的记忆，被下游实际采纳的频率显著更高；working / archival / cold 三层的采纳率依次递减。

## Prediction

```text
校准曲线单调：probability 分桶（0-0.2 / 0.2-0.4 / 0.4-0.6 / 0.6-0.8 / 0.8-1.0）
  桶序与实际 adopted 率 Spearman 单调
分层区分：working 层采纳率 > archival 层 > cold 层
阈值有效：threshold=0.35 两侧的采纳率存在显著差
噪声无害：noise=0.25 引入的随机性不改变桶序（重复抽样下 Spearman ρ 稳定）
```

## Measurement

```text
数据源：efficacy 账本（E-05），仅存 query_hash 与 memory_id，不存原文
指标：adoption_rate = adopted / delivered，按 probability 分桶、按 level 分层
窗口：USAGE_SIGNAL 信号窗 K=4 turn，Jaccard ≥ 0.15 判 adopted
报表：周报脚本（E-05 产出），校准曲线 + 三层采纳率对比
样本门槛：delivered ≥ 200 条召回事件方可判定（不足则延长积累，不提前下结论）
```

## Pass threshold

```text
桶序 Spearman ρ ≥ 0.9（五桶，重复抽样不翻转）
working vs cold 采纳率差 ≥ 15 个百分点
threshold 两侧采纳率差 ≥ 10 个百分点
```

## Kill criterion

```text
高 P 桶（≥0.6）采纳率 ≤ 低 P 桶（≤0.4）—— τ 失去区分度
或校准曲线桶序随机（ρ 无法与 0 区分）
或 delivered ≥ 400 后桶序仍不稳定

满足任一条：threshold/scale 的现行取值被证伪为「无信息量」，
须重新设计激活→采纳的映射，或承认 P(recall) 仅是检索排序量而非自我认知量。
```

## Ablation

```text
账本 enabled = true vs enabled = false（对照：无账本时无校准能力，验证记账本身不影响召回分布）
noise = 0.25 vs noise = 0（分离随机性对桶序的干扰）
mood_weight = 0 vs 现值（检验心境项是否贡献区分度）
```

## Rollback

```text
账本为纯旁路（只读记忆层输出，不写入记忆行）：关停即删账本文件，记忆库无残留。
配置：efficacy.enabled = false 即完全停用；主循环无任何依赖。
校准结论只出建议报告，从不自动改 cfg —— 无需回滚参数。
```

## Evidence

```text
当前：无（账本未实现，E-05 未启动）。
预期路径：E-05 账本 → E-06 两周积累 → 本卡判定。
先例：Rolling-Memory efficacy 账本同类读数（adoption_rate ~62-89% 观测锚点），
但该数据无预注册、无 Kill criterion，只作方向参考，不作证据。
```
