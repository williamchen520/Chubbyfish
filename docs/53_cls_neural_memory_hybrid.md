# ACT-R + 神经网络混合记忆：互补学习系统架构（预研）

状态：预研计划（N-01/N-02/N-04 已落地；N-03 数据不足）  
日期：2026-12-04  
代码冻结：Chubbyfish `b2bd3d1`（同 50 号文档冻结标记口径）

> 来源：对「ACT-R 记忆能否嫁接神经网络」的设计调研。
> 理论框架：互补学习系统（Complementary Learning Systems, CLS）——
> McClelland, McNaughton & O'Reilly (1995)。人脑双记忆系统：海马体做快速、
> 一次成型的情景记忆；新皮层做缓慢、统计学习的语义记忆；中间靠巩固/重放桥接。
> **映射：现有 ACT-R 引擎 = 海马体（完整、不动）；本计划新增 = 新皮层（可拆装、全部为调制器）。**
> 关联文档：[50](50_memory_audit_and_efficacy_pre_research.md)（efficacy 账本 = 嫁接点 C 的数据源）、
> [falsification/0003](falsification/0003_recall_calibration.md)（P(recall) 校准 = 嫁接点 C 的前身）。
> 姊妹篇：[54](54_neuroscience_memory_theories.md)（海马体还缺的记忆机制）；
> 上一层：[55](55_science_layer_navigation.md)（七层学科地图：记忆之外的层、各层现成算法）。
> 本文档只记录**尚未实现**的事项。预研不等于承诺。

---

## 1. 总览：双系统架构

```text
┌─────────────────────────────┐      ┌─────────────────────────────┐
│ 海马体 = ACT-R 引擎（不动）    │      │ 新皮层 = 神经层（可拆装）        │
│ · B = ln(Σ age^-d) 激活       │◄────►│ · A: embedding 扩散激活        │
│ · P = sigmoid((A-τ)/s) 概率召回│ 巩固/ │ · B: 现代 Hopfield 模式补全    │
│ · 噪声 σ=0.25（遗忘是人格）     │ 重放  │ · C: 学习型元认知 FoK → 调制 τ │
│ · 情绪染色（mood congruence）  │      │ · D: 巩固期语义 gist           │
└─────────────────────────────┘      └─────────────────────────────┘
桥 = consolidation.py 升级：情景层反复激活的共现结构 → 缓慢写入语义层（离线、低频）
```

**总红线（优先级高于一切）**：ACT-R 是人格内核，四个嫁接点全部是「调制器」不是
「替代者」。遗忘、噪声、概率性、情绪染色一项不许动。神经层只增加「联想起来的
路径」，不改「记得像人」。每个嫁接点必须可开关（`neural.<name>.enabled = false`
即退回纯 ACT-R），沿袭 falsification 卡的 Rollback 哲学。

---

## 2. 嫁接点 A：embedding 扩散激活（最低成本，优先）

### 2.1 问题

现扩散激活边权 `edge_weight = Jaccard × 1/(1+gap/window)` 是**词面共现**。
盲区：口语指代与变体（「老张」vs「张三」、「上次那个破事」vs 具体事件）词面
零交集，扩散激活永远走不到一起。这与 Rolling-Memory 拒绝向量的域判断**正好
相反**：其语料是 coding 转录（用词规范，向量无油水）；本引擎吃拟人对话语料
（口语变体密度高，向量有真实增益）。同一技术，换域结论翻转。

### 2.2 设计（伪代码）

```python
# 写入时（一次成本）：
emb = embed(text)                          # 本地小模型，bge-small 级别
store(memory_id, emb)                      # 存进独立表/向量文件，不动主 JSONL

# 扩散激活时（边权替换，骨架不动）：
edge_weight = semantic_cos(u, v) × 1/(1+gap/window) × mood_sim(u, v)
#            ^^^ 由 Jaccard 升级为余弦；时间亲和与情绪调制原样保留
```

### 2.3 边界

- embedding 只参与**候选扩散**，最终召回仍由 ACT-R 概率裁决（噪声照加）；
- 模型选型约束：CPU 可跑、单机、模型文件 ≤ 200MB（Live2D 同机约束）；
- 开关：`neural.embed.enabled`，关闭时回退 Jaccard，行为与现在逐位一致。

---

## 3. 嫁接点 B：现代 Hopfield 模式补全

### 3.1 理论依据

现代 Hopfield 网络（Ramsauer et al. 2020, *Hopfield Networks is All You
Need*）：稀疏的一次成型存储 + 碎片线索经能量下降补全完整模式——海马体
one-shot 学习的数学对应物。且**补全可以出错**（收敛到错误吸引子 = 记错），
这正是本引擎「回忆是重构性的、会错的」哲学的神经化实现。

### 3.2 设计（伪代码）

```python
# 存储：embedding → memory_id 的稀疏联想矩阵（写入时增量更新）
M[v] ← M[v] + β · (x_emb ⊗ x_emb)        # 外积累计，稀疏存储

# 检索（cue 为碎片时）：
state ← cue_emb
repeat k steps: state ← M · softmax(β Mᵀ state)    # 能量下降
yield candidates: top memory_ids by ‖x_emb − state‖
# 交不交付仍由 ACT-R P(recall) 裁决——补全只产「熟悉感 + 候选」
```

### 3.3 心理学对照

模式补全 ≈ 话到嘴边现象的机制层：线索足够时补全成功（说出来），不足时
停在中间态（FoK 有、内容无）→ 与嫁接点 C 的元认知输出天然衔接。
错误吸引子 ≈ 记错细节但语气笃定——人格可信度的合法来源，**保留不修**。

---

## 4. 嫁接点 C：学习型元认知（Feeling of Knowing，闭环价值最高）

### 4.1 定位

心理学中 FoK 是独立于回忆本身的元认知系统：「回忆之前」就产生「我好像能
想起来」的感觉，与实际成功率相关但**不相同**（所以人会话到嘴边说不出）。
现状：τ=0.35 / s=0.25 是拍脑袋定值（50 号文档已确认无数据校准）。

### 4.2 数据源（已就位）

50 号文档 E-05 已落地 efficacy 账本最小实现：`RECALL_ISSUED` /
`USAGE_SIGNAL` 事件，含每条命中的 activation / probability / 采纳标记。
**同一份数据喂两个用途**：0003 号卡的校准曲线 + 本嫁接点的训练集。边际成本近零。

### 4.3 设计（伪代码）

```python
# 特征：activation, base_level, recency, mood_valence, edge_density,
#       layer(working/archival/cold), hour_of_day
# 标签：USAGE_SIGNAL(adopted) —— 账本里现成
fok = SmallMLP(features)                  # ≤ 1k 参数，CPU 毫秒级
# 用法：调制而非替换
τ_effective = τ_base + γ · (fok − P̄)      # γ 上限钳制；fok 偏高 → 阈值放宽
# 语义：她「对自己记忆的自信」由数据塑造，且随情绪状态波动
```

### 4.4 边界

- **只调制 τ，不产生记忆、不删记忆**；γ 钳制保证 FoK 永远不能翻转召回结果，
  只能移动阈值 —— 「自信的人想起来的门槛低一点」而非「自信的人伪造记忆」；
- 训练数据 ≥ 200 条 delivered 才允许拟合（对齐 0003 号卡样本门槛）；
- 诚实条款：FoK 校准错误 = 「她自以为记得但实际想不起来」——这是特性不是
  bug，与 0003 号卡 Kill criterion 的口径一致，判定权在那张卡。

---

## 5. 嫁接点 D：巩固期语义 gist（升级 consolidation.py）

现状 gist = 聚类摘要「关于「X」：要点列表」。升级：巩固时刻让本地小模型
生成**语义摘要 + 情绪签名**（一段带效价的印象），gist 从提纲变成「轮廓 +
情感色彩、细节丢失」——更接近人类语义记忆的真实形态。原文血缘
（consolidated_into）与 50 号证据链校验完全兼容：摘要可以改写，血缘哈希不动。

---

## 6. 预研计划表（N-01 ~ N-05）

| ID | 内容 | 前置 | 预估 | 验收标准 |
|---|---|---|---|---|
| N-01 | 嫁接点 A：embedding 写入管线 + 语义边权开关 | 解冻 | 1.5d | enabled=false 时逐位复现旧行为；开启后扩散候选出现词面零交集命中 |
| N-02 | 嫁接点 B：Hopfield 稀疏存储 + 补全检索原型 | N-01 | 2d | 碎片 cue（50% 截断）补全命中率 ≥ 纯余弦基线；错误吸引子率如实统计不修复 |
| N-03 | 嫁接点 C：账本数据回填 + FoK 小模型 + τ 调制 | 账本 ≥ 200 条 delivered | 1.5d | FoK-采纳率 Spearman ρ ≥ 0.3（低于即不启用，诚实条款）；γ 钳制测试通过 |
| N-04 | 嫁接点 D：巩固语义 gist + 血缘兼容验证 | N-01 | 1d | consolidated_into 链在 verify 全绿；摘要含效价标签 |
| N-05 | 综合演练 + 双盲对照 | N-01~04 | 0.5d | 同一对话脚本，纯 ACT-R vs 混合引擎各跑一轮，人工盲评「哪次更像人」（不预设混合赢） |

依赖：全部前置 50 号文档 E-03/E-04（证据链）已落地，否则 N-03/N-04 的数据
与血缘无信任基础。**冻结期本表全部不启动**；恢复开发时按序逐项授权。

---

## 7. 风险与边界（诚实条款）

1. **人格漂移风险**：神经层让联想起来的路径变多、变准，长期运行可能让角色
   「记性变好」——这与「记得像人」的初心冲突。对策：N-05 双盲对照是**必要**
   验收项，盲评不过就全量回滚，四个开关逐个关闭定位责任层；
2. **不可复现性**：embedding 模型版本、Hopfield 初始化引入非确定性——引擎
   本有噪声故哲学上兼容，但调试需固定种子开关（`neural.debug.deterministic`）；
3. **资源约束**：四个嫁接点全开约 +300MB 模型内存、写入延迟 +20ms 级——
   Live2D 同机场景需实测帧率影响；
4. **不做的事**：不训练大模型、不接云端 API（零网络承诺沿袭）、不用向量
   替代 ACT-R 激活数学、不为检索质量牺牲遗忘——检索准不是本引擎的目标，
   像人才是。

---

## 8. 参考资料

- McClelland, McNaughton & O'Reilly (1995). *Why there are complementary
  learning systems*. Psych. Review. —— CLS 双系统理论源头
- Ramsauer et al. (2020). *Hopfield Networks is All You Need*. —— 现代Hopfield
  与注意力等价性；一次成型存储的数学对应
- Graves et al. (2016). *Hybrid computing using a neural network with dynamic
  external memory* (DNC). —— 神经+外存架构的工程参考
- Wu et al. (2022). *Memorizing Transformers*. —— kNN 记忆层工程参考
- O'Reilly et al. Leabra 架构 —— 神经+符号混合认知架构教科书案例
- Rollings Memory 对照结论：向量在对话语料 vs coding 语料的收益反转（本文件 §2.1）

## 9. N-01 执行结果（2026-12-04）

已实现：

```text
chubbyfish/activation.py
  edge_weight(..., semantic_similarity=0.0, use_semantic=False)

chubbyfish/memory/activated.py
  扩散激活边权在 embedding 可用时使用 cosine
  低于 min_similarity 时回退 Jaccard
```

行为：

```text
embedding.enabled = false
  → 完全走旧 Jaccard，行为不变

embedding.enabled = true
  → 查询与记忆都有 embedding
  → 边权取 max(Jaccard, cosine) × temporal
```

测试：

```text
test_semantic_edge_weight_can_bridge_lexical_zero
```

边界：

```text
只影响扩散候选
最终召回仍由 ACT-R 概率裁决
不改变 activation.py 的 B / P 公式
没有模型时不启用，fail-open
```

当前没有把真实模型设为默认启用；需要本地 embedding 配置（provider=local、模型缓存）后才产生实际语义边权。

## 10. N-02 执行结果（2026-12-04）

已实现原型：

```text
chubbyfish/memory/hopfield.py
  HopfieldIndex
  add / add_many
  retrieve
  fragment_hit_rate
```

更新：

```text
state <- X · softmax(beta · Xᵀ · state)
```

输出：

```text
memory_id
completion score
cue cosine
error_attractor_rate
```

测试：

```text
test_exact_pattern_completion
test_fragment_cue_can_be_completed
test_fragment_hit_rate_reports_baseline
```

边界：

```text
当前是独立原型
尚未接入 activated.recall
不改变 ACT-R 概率裁决
错误吸引子如实统计，不修复
```

合成测试覆盖了 50% 维度截断；真实文本 50% 截断需要模型后再测。

## 11. N-03 执行结果（2026-12-04）

已实现原型：

```text
chubbyfish/memory/fok.py
  build_samples
  FokModel
  train
  predict
  tau_effective
```

命令：

```powershell
python -m chubbyfish.cli memory fok `
  --ledger out/memory_efficacy.jsonl `
  --min-samples 200 `
  --out out/fok_model.json
```

当前真实账本：

```json
{
  "ok": false,
  "reason": "insufficient_labeled_hits",
  "samples": 14,
  "required": 200
}
```

因此：

```text
未训练
未写 fok_model.json
未接入 live recall
τ 没有被修改
```

测试覆盖：

```text
test_train_learns_a_signal
test_tau_is_bounded
test_features_include_level_and_gap
test_insufficient_data_is_reported
```

边界：

```text
FoK 只调制 τ
γ 和 max_delta 双重钳制
不能靠 FoK 翻转召回结果
少于 200 条 delivered 不训练
```

N-03 是离线闭环，等真实账本达到门槛再进入 live。

## 12. N-04 执行结果（2026-12-04）

已实现：

```text
chubbyfish/memory/consolidation.py
  gist:
    version / method / entity / affect / source_turns

chubbyfish/memory/store.py
  _stamp_integrity()
  consolidate() 在写入前补 text_hash / payload_mac
```

默认策略：

```text
没有 summarizer → extractive 摘要
有 summarizer   → 使用外部摘要器
```

gist 字段：

```json
{
  "version": 1,
  "method": "extractive",
  "entity": "资料",
  "affect": {"v": -0.1, "a": 0.15},
  "source_turns": [1, 2]
}
```

血缘与完整性：

```text
source_turns 保留
consolidated_into 不删
consolidated 行写入 text_hash / payload_mac
memory verify 全绿
memory audit 记录 consolidate
```

测试：

```text
test_consolidation_gist_and_integrity
```

边界：

```text
没有接本地生成模型
默认是抽取式摘要 + 情绪签名
摘要不替代 ACT-R
不删除源记忆
```
