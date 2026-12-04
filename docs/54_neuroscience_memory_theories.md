# 神经科学记忆理论应用清单：按生命周期落点（预研）

状态：预研计划（T-01～T-07 已落地）  
日期：2026-12-04  
代码冻结：Chubbyfish `b2bd3d1`（同 50/53 号文档冻结标记口径）

> 来源：对「除 CLS 之外，还有哪些神经科学/心理学记忆理论可用于心智引擎」的调研。
> 姊妹篇：[53](53_cls_neural_memory_hybrid.md)（CLS 与四个神经嫁接点）。
> 上一层：[55](55_science_layer_navigation.md)（七层学科地图：记忆之外的层、各层现成算法）。
> 关联：[47](47_affect_dynamics.md)（情绪签名源）、[49](49_idle_timing.md)（睡眠调度宿主）、
> [50](50_memory_audit_and_efficacy_pre_research.md)（账本 = 重放素材；本文两项直接回应其未决项）。
> 本文档只记录**尚未实现**的事项。预研不等于承诺。

---

## 0. 总览

![神经科学记忆理论 × 生命周期落点](assets/neuroscience_memory_lifecycle.svg)

与 53 号的分工：53 号回答「加不加神经网络」（**新皮层**怎么长）；
本文回答「还有哪些心理/神经机制没进引擎」（**海马体这一半**还缺什么）。
两文共享同一红线：**ACT-R 激活数学是人格内核，一切新增项都是可开关的调制器**。

---

## 1. 理论站队声明（先于一切实现）

```text
标准巩固理论：旧记忆完全转移到皮层，海马体释放 → 老记忆只能想起要点
多重痕迹理论（MTT, Moscovitch & Nadel）：情景记忆永远依赖海马体，
                要点只是视图，原痕迹始终可回溯

本项目现状 = MTT：原文永久保留，consolidation 只建视图
            （consolidated_into 血缘 + 50 号证据链保证原痕迹不可篡改）
```

站队后果：老记忆**可以**精确想起（MTT 允许），但见 §4 FTT——
逐字痕迹会自然衰减，所以「精确想起」是概率事件而非保证。
两者合起来 = 「印象永远在，原话偶尔丢」，这是设计意图。

---

## 2. 编码阶段

### 2.1 蔡格尼克效应（Zeigarnik, 1927）—— T-05

```text
机理：未完成的事项保持更高激活；完成即释放
落点：开放事件表（open_loops）—— 没聊完的话题、未兑现的承诺
      open 状态期间 activation 加成 +δ；closure 事件后 δ 归零并走正常衰减
价值：桌宠「惦记」的来源，是主动性的心理学引擎；与 49 号 idle timing 天然配对
```

### 2.2 编码特异性 / 语境依赖记忆（Tulving；Godden & Baddeley, 1975）—— T-06

```text
机理：提取语境与编码语境匹配时成功率更高（潜水员实验）
落点：每条记忆存 ctx 向量 {hour_bucket, channel, 当时的主导话题}
      召回时 A_eff += β · cos(ctx_now, ctx_mem)
价值：深夜更容易想起深夜聊过的事；成本 = 几个字段 + 一个余弦
```

### 2.3 加工深度 / 自我参照效应 / 耶克斯-多德森倒 U（backlog）

```text
加工深度（Craik & Lockhart, 1972）：深加工（被追问、被复述）初始强度更高
自我参照（Rogers 等, 1977）：涉及「她自己」的记忆编码加强 —— 人格锚定
倒 U（Yerkes & Dodson, 1908）：中等唤醒编码最好，过低过高都差
落点：写入时 w₀ = f(depth, self_ref) × inverted_U(arousal)
```

---

## 3. 巩固/睡眠阶段

### 3.1 突触稳态假说 SHY（Tononi & Cirelli, 2003）—— T-01，优先级最高

```text
机理：睡眠期间全脑突触整体缩放（向下重整化），
      保留相对差异，消除噪声，防止饱和
现状问题：防记忆膨胀靠 5000 行 FIFO 硬上限 —— 会误删重要记忆
落点：
  每次「睡眠」执行  sleep_offset[i] += log(k)   (k < 1，如 0.97)
  A_eff = B(时间推导，原公式不动) + sleep_offset[i]
  低于 archival 阈值者沉入 cold 层 —— 是「代谢」不是「截断」
保留 FIFO 作为更高上限的安全网（例如 5× 原上限），不再当主机制
```

### 3.2 突触标记与捕获（Frey & Morris, 1997）—— T-04

```text
机理：弱事件先打标签；时间窗内出现强事件，标签被捕获转为长期强化
      —— 记忆是回溯性变强的
落点：弱显著事件进 tag 队列（带时间戳）
      高唤醒事件（|arousal| > θ）发生时，回溯强化窗内全部 tagged 记忆 importance+1
价值：大哭那晚之前的小事也记很多年；成本 = 一个队列 + 一个捕获检查
```

### 3.3 睡眠重放优先级 / 间隔效应（backlog，依赖 53 号 N-01）

```text
尖波涟漪重放不是均匀的：按新颖度、奖赏、唤醒度排队
落点：idle 时「做梦」= 重放高显著度记忆 + 重组合成新关联边
      （把时间相邻但从未共激活的记忆连起来）
重放调度用扩间隔（Ebbinghaus 间隔效应）；素材来自 50 号账本
```

---

## 4. 提取阶段

### 4.1 提取诱发遗忘（Anderson 等）—— T-07

```text
机理：提取 A 会主动抑制与它竞争的相似记忆 B
      —— 遗忘是适应性抑制，不是被动衰减
落点：召回命中后，对同主题竞争者在 N 轮内降低发射概率
价值：防止相似记忆扎堆弹出；产生「想不起另一个版本」的人类感
```

### 4.2 前瞻记忆 / 系列位置效应（backlog）

```text
前瞻记忆：记得以后要做的事（「下次问问他」）—— 忘记也是特性
系列位置：会话首尾记得更牢
```

---

## 5. 再巩固与重构

### 5.1 再巩固（Nadel & Hupbach）—— T-03

```text
机理：被提取的记忆进入几轮的不稳定窗口，窗口内可被当前情绪重染色、
      被新信息更新
落点：召回时写 labile_until = now + N turns
      窗口内同一记忆再次进入上下文 → affect_tag 向当前 mood 漂移（小步长）
价值：mood congruence 从检索期扩展到写入期 ——
      同一段回忆，高兴时想起和低落时想起，存的版本会慢慢不同
注意：只改 affect_tag，不改 text_hash（50 号证据链的原文不可变原则不破）
```

### 5.2 模糊痕迹理论 FTT（Brainerd & Reyna）—— T-02

```text
机理：并行存两条痕迹：逐字痕迹（精确、快衰减）与要点痕迹（模糊、持久）
      逐字消失后从要点重构 —— 细节是猜的，信心是满的
现状：「错」只来自加噪声；FTT 给的是结构性的错（重构自要点）
落点：verbatim 行（快衰）+ gist 行（慢衰）双存
      verbatim 过期后召回降级为 gist 重构，标记 reconstructed=true
价值：话里能听出「这是印象不是原话」；人格可信度的层次感
注意：reconstructed 输出不得写回 verbatim 字段（防止印象冒充原话）
```

### 5.3 图式同化（Bartlett, 1932）（backlog）

```text
旧记忆随时间向「典型故事」漂移 —— 长期人格一致性的来源
风险：与 50 号证据链冲突（原文会被改）—— 只能作用于 gist 视图层，不碰原文
```

---

## 6. 预研计划表（T-01 ~ T-07）

| ID | 理论 | 优先级 | 内容 | 前置 | 预估 | 验收标准 |
|---|---|---|---|---|---|---|
| T-01 | SHY 睡眠降标 | P0 | sleep_offset + 睡眠钩子，FIFO 降为安全网 | 49 号 idle timing | 1d | 30 天仿真后 cold 层占比稳定、无重要记忆被 FIFO 误删 |
| T-02 | FTT 双痕迹 | P0 | verbatim/gist 双存 + reconstructed 标记 | 50 号 E-03 证据链 | 1.5d | 原文哈希校验全绿；重构输出不写回 verbatim |
| T-03 | 再巩固窗口 | P1 | labile_until + affect_tag 小步漂移 | T-02 | 1d | text_hash 不变；affect_tag 漂移可回滚 |
| T-04 | 标记与捕获 | P1 | tag 队列 + 高唤醒捕获 | 47 号 affect_dynamics | 0.5d | 高唤醒后窗内 tagged 记忆 importance 可观测上升 |
| T-05 | 蔡格尼克 | P1 | open_loops 表 + closure 事件 | 无 | 0.5d | 开放事件召回率显著高于已闭合 |
| T-06 | 语境依赖 | P1 | ctx 向量 + 召回余弦加成 | 无 | 0.5d | 同 ctx 召回率 > 跨 ctx，且不影响词面召回基线 |
| T-07 | 提取诱发遗忘 | P2 | 竞争者临时抑制 | 无 | 0.5d | 同主题扎堆弹出减少；抑制 N 轮后自动恢复 |

依赖：T-02 → T-03。其余可独立。**冻结期本表全部不启动**；恢复开发时逐项授权。
backlog（不排期）：加工深度/自我参照/倒 U、睡眠重放与梦、前瞻记忆、系列位置、图式同化。

---

## 7. 红线与风险（诚实条款）

1. **红线**：不改 `activation.py` 的激活公式。SHY 以 offset 相加、语境以加成相加、
   抑制以概率相乘——全部是 A_eff 层的调制项，且各自可开关；
2. **原文不可变**：T-03 只动 affect_tag，T-02 的重构输出另存字段，图式同化仅限 gist 层——
   50 号证据链的 `text_hash` 校验在全部项落地后必须仍然全绿；
3. **特性与 bug 的边界**：重构导致的记错、抑制导致的想不起，都是设计内的；
   判定权交给 falsification 卡，不现场修；
4. **叠加效应未知**：七项全开后的人格是否仍「像人」无法先验——
   沿用 53 号 N-05 的双盲对照作为 T 系列的总验收，盲评不过逐个关闭定位；
5. **半衰期问题不在本文范围**：引擎情绪半衰期约 6 分钟 vs 真人约 3.5 小时
   （docs/related_work.md §35），T-03/T-04 的效果会受此影响，恢复开发时应先校准。

---

## 8. 参考资料

- Tononi & Cirelli (2003). *Sleep and synaptic homeostasis*. Neuron. —— SHY
- Brainerd & Reyna (2002). *Fuzzy-trace theory and false memory*. —— FTT
- Frey & Morris (1997). *Synaptic tagging and long-term potentiation*. Nature.
- Nadel & Hupbach. 再巩固与记忆不稳定性系列工作（2000s）
- Anderson, M. C. 提取诱发遗忘系列（1994 起）
- Tulving & Thomson (1973). 编码特异性原则
- Godden & Baddeley (1975). 潜水员语境依赖记忆实验
- Zeigarnik (1927)；Craik & Lockhart (1972)；Bartlett (1932)
- Moscovitch & Nadel. 多重痕迹理论（1980s–1997）

## 9. T-01 执行结果（2026-12-04）

已实现：

```text
memory.sleep(decay=0.97)
  → 每行 sleep_offset += log(0.97)
  → A_eff = B + sleep_offset
  → 不删除行
```

配置：

```json
"shy": {
  "enabled": true,
  "decay": 0.97,
  "min_offset": -10.0
}
```

触发：

```text
body_update(action="sleep")
  → 调用 memory.sleep()
```

效果：

```text
睡眠一次，所有记忆整体下调约 0.0305
低于 archival 阈值 → cold
FIFO 仍是安全网，不再是主遗忘机制
```

测试：

```text
test_sleep_offset_lowers_activation
test_sleep_applies_shy_offset
```

边界：

```text
不改 base-level activation 公式
不删除记忆
不改 text_hash
sleep_offset 不参与内容完整性
尚未跑 30 天 cold 层占比验收
```

## 10. T-02 执行结果（2026-12-04）

已实现：

```text
chubbyfish/memory/ftt.py
  apply_view(rows, current_turn)
```

规则：

```text
verbatim_until 过期
  → 源行不再直接可召回

consolidated gist 仍在
  → 返回 gist，并标 reconstructed=True

源行没有 gist
  → 直接隐藏，不伪造原话
```

配置：

```json
"ftt": {
  "enabled": true,
  "verbatim_ttl_turns": 12
}
```

接入：

```text
PersonalityMemory.recall
PersonalityMemory.recall_activated
```

证据链：

```text
源行 text 不修改
text_hash 不变
reconstructed 只存在于返回副本
不写回 verbatim 字段
```

测试：

```text
test_expired_verbatim_is_hidden_and_gist_marked
test_unexpired_verbatim_remains_visible
test_missing_gist_hides_expired_source
test_ftt_recall_returns_reconstructed_gist
```

边界：

```text
当前 ttl=12 turn
没有做真实对话的 FTT 双盲评估
gist 由 consolidation 生成
```

## 11. T-03 执行结果（2026-12-04）

已实现：

```text
PersonalityMemory.reconsolidate(
  current_turn, window_turns
)
```

规则：

```text
第一次召回
  → labile_until = current_turn + window_turns
  → affect_tag 不变

窗口内第二次召回
  → affect_tag 向当前 mood 小步漂移
  → labile_until 顺延
```

配置：

```json
"reconsolidation": {
  "enabled": true,
  "rate": 0.05,
  "window_turns": 4
}
```

证据链：

```text
只改 affect_tag
text_hash 不变
原文不修改
```

测试：

```text
test_reconsolidation_requires_labile_second_recall
```

边界：

```text
当前 window_turns=4
没有做真实对话的情绪再巩固评估
漂移可回滚：只影响 affect_tag
```

## 12. T-04 执行结果（2026-12-04）

已实现：

```text
memory.configure_tagging(cfg)
memory.capture(session_id, turn, arousal)
```

规则：

```text
importance < weak_importance
  → 写入 tagged_at / tagged_until

高唤醒 arousal >= threshold
  → 窗口内 tagged 且未 captured 的行 importance += boost
  → 写入 captured_at / capture_arousal
```

配置：

```json
"tagging": {
  "enabled": true,
  "weak_importance": 6.0,
  "window_turns": 4,
  "arousal_threshold": 0.6,
  "boost": 1.0
}
```

证据：

```text
不改 text
不改 text_hash
只改 importance 和捕获字段
audit 追加 capture 事件
```

测试：

```text
test_tagging_capture_boosts_weak_memory
test_strong_memory_is_not_tagged
```

边界：

```text
窗口按 turn 计算
高唤醒只捕获未 captured 的行
不做真实对话的强化效果评估
```

## 13. T-05 执行结果（2026-12-04）

已实现：

```text
memory.configure_zeigarnik(cfg)
memory.list_open_loops(session_id)
memory.close_loop(session_id, memory_id, current_turn)
```

自动打开：

```text
admission.forced_reason == "promise_contract"
  → loop_status = "open"
  → loop_boost = 0.4
```

召回：

```text
loop_status == "open"
  → A_eff += loop_boost
```

关闭：

```text
close_loop()
  → loop_status = "closed"
  → loop_boost 不再参与
```

测试：

```text
test_promise_opens_zeigarnik_loop
```

边界：

```text
只有 promise_contract 自动打开
普通话题不会自动变成 open loop
没有做真实对话的“惦记”评估
```

## 14. T-06 执行结果（2026-12-04）

已实现：

```text
chubbyfish/memory/context.py
  make_context(local_hour, channel, text)
  similarity(a, b)
  boost(context, stored, weight)
```

记忆行新增：

```json
"context": {
  "hour_bucket": 5,
  "channel": "engine",
  "topic": ["深夜", "项目"]
}
```

召回：

```text
A_eff += weight × similarity(ctx_now, ctx_mem)
```

配置：

```json
"context": {
  "enabled": true,
  "weight": 0.2
}
```

相似度组成：

```text
hour   0.4，跨午夜按环形距离
channel 0.2
topic  0.4，词面 Jaccard
```

边界：

```text
只加调制项
不改 ACT-R 公式
没有 context 的旧行 boost=0
没有真实“深夜记忆”数据评估
```

## 15. T-07 执行结果（2026-12-04）

已实现：

```text
memory.configure_rif(cfg)
memory._mark_rif(session, selected, current_turn)
```

规则：

```text
召回 A
  → 同主题竞争者 B
  → B.rif_until = current_turn + 6
  → B.rif_penalty = 0.3

B 在窗口内被压制
  → 发射概率降低

窗口过期
  → 自动恢复，无需显式清除
```

配置：

```json
"rif": {
  "enabled": true,
  "window_turns": 6,
  "similarity": 0.25,
  "penalty": 0.3
}
```

边界：

```text
只压制未选中的同主题行
不改文本
不改 ACT-R 公式
窗口过期自动恢复
没有做真实对话的“扎堆弹出”评估
```
