# C 阶段标注协议

> 状态：**搁置（2026-11-30）**。原因是缺第二个独立标注者；单人标注不能计算 inter-rater reliability。重新启动条件见 [`docs/5_实验与验证.md`](../../docs/5_实验与验证.md#计划与搁置2026-11-30)。

目标：拿到**真人**对「状态 / 姿态 / 两段式 / 记忆相关性」的独立判断，用于之后训练和评估 MLP 残差。之前所有仿真与 LLM 标注都不能替代这一步。

## 采样

- 30 个会话 × 连续 5 轮 = 150 条；
- 覆盖：普通闲聊、用户夸奖、用户敌意、用户低落、任务完成，各至少 20 条；
- 只导出 `user_text` 和可选的 `agent_reply`，**不导出模型的状态/姿态**，避免锚定；
- 同一会话的 5 轮放在一起，标注者能看到上下文。

## 标注字段

| 字段 | 取值 | 说明 |
|---|---|---|
| `label_trust` … `label_engagement` | 1–5 | 对该轮角色状态的独立判断 |
| `label_behavior` | 8 个姿态之一 | 你認為这一轮最像哪种姿态 |
| `label_second_act` | 无 / 有 + 文本 | 如果这句话之后还该接一个动作，写出来 |
| `label_memory_relevant` | 是/否 | 这句话是否包含应长期记住的边界/承诺/偏好 |

## 流程

```powershell
python research/annotation/make_batch.py --input out/live_audit.jsonl --out out/annotation_batch.csv
# 或从真实 pet 对话生成
python research/annotation/build_pet_batch.py --out out/pet_annotation_batch.csv

# A/B 两个人各自复制一份填写，不改 item_id
python research/annotation/score.py --a out/a.csv --b out/b.csv --out out/annotation_score.md
```

## 怎么填（不用手改 CSV）

直接双击打开 `research/annotation/annotator.html`：

1. 选择批次 CSV（如 `out/pet_annotation_batch.csv`）；
2. 每条：拖 6 个 1–5 滑块、点一个姿态、选“是否接第二段”、选“记忆是否相关”；
3. 答案自动存在浏览器本地，`上一条/下一条` 可回看；
4. 全部完成后点“导出 CSV”，得到 `annotation.csv`。

两个人分别在自己的浏览器/电脑上填，导出后重命名为 `a.csv`、`b.csv`，再跑 `score.py`。34 条约 10–15 分钟；不需要打字，只有“第二段动作”是可选项。

## 验收门槛

| 指标 | 门槛 |
|---|---|
| 状态 ICC(2,1) | ≥ 0.60 |
| 姿态 Cohen's kappa | ≥ 0.50 |
| 两段式一致性 | ≥ 0.60 |
| 记忆相关性 kappa | ≥ 0.50 |

不达标先改标注手册/锚例，不要直接拿去训练。

## 机器 pilot（2026-11-30）

34 条真实 pet 对话，两个 LLM 标注员（A 严格 / B 印象）：

| 指标 | 结果 |
|---|---:|
| 姿态 kappa | 0.882 |
| 两段式 kappa | 0.769 |
| 记忆 kappa | 1.000 |
| 状态 ICC | 0.719–0.882 |

结论：协议可执行、字段可解析；但标签压缩（`trust` 25/34 都是 3），LLM 同源导致一致性虚高，**不能当人类一致性**。人类标注前补 1/3/5 锚例，并强制区分中点与高/低。

## 不做什么

- 不让标注者看模型输出；
- 不用 LLM 代替第二个人；
- 不在样本不足 100 条时训练残差；
- 不把「像不像人」当主观总分，只比较分布与一致性。
