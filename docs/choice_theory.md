# 选择理论：从 Thurstone 到 Luce，再到我们的 softmax

> 目的：核对这 13 篇的出处，判断哪些能直接用、哪些只能借概念，并把它们接到 C-SSM 的算法设计上。
>
> 结论先说：我们的 `a_t ~ Cat(softmax(logits))` 不是拍脑袋，它是 **Luce / McFadden 的随机效用选择模型**；Thurstone 和 Bradley–Terry 是它的历史源头。但前景理论、DFT、贝叶斯采样不能直接套，只能借局部思想。

## 0. 先纠三处出处

| 你写的 | 核对后 | 说明 |
|---|---|---|
| Sanborn, A. N., & Chater, N. (2024). 131(3), 501–534 | **Zhu, J.-Q., Sundh, J., Spicer, J., Chater, N., & Sanborn, A. N. (2024).** *Psychological Review*, **131(2), 456–493**. DOI 10.1037/rev0000427 | 作者顺序、期号、页码都不对 |
| Hatz, T., et al. (2025). BTRT, Psychometrika | **Baldassarre, A., Dusseldorp, E., D’Ambrosio, A., de Rooij, M., & Conversano, C. (2023/2025).** *Psychometrika*, **88(4), 1443–1465**. DOI 10.1007/s11336-022-09882-6 | 作者不是 Hatz；2025 是在线/印次差异 |
| Busemeyer & Townsend (1993), 432–450 | 页码应为 **432–459** | 卷期正确 |

另外：

- “Sutton & Barto”是教科书，不是那篇实证论文；Daw et al. (2011) 才是 model-based/model-free 的人体实验；
- Busemeyer & Rieskamp 是另一篇综述，不要和 1993 的 DFT 混引。

## 1. 统一框架：随机效用

这些理论共享一个骨架：

```
U_a = V_a + ε_a
P(a) = P(U_a ≥ U_b, ∀b)
```

差别只在 **ε 的分布**：

| 误差假设 | 模型 | 选择概率 |
|---|---|---|
| 正态 | Thurstone 1927 | 正态 CDF 的积分（probit 类） |
| 逻辑 | Bradley–Terry 1952（二选一） | `sigmoid(V_a - V_b)` |
| Gumbel | McFadden 1974 条件 Logit | `exp(V_a)/Σexp(V_b)` |
| 选择公理 | Luce 1959 | `v(a)/Σv(b)`，令 `v=exp(V)` 即 softmax |

我们的实现：

```
V_a = β_scenario + W(θ+δ) + W_state(s−s*) + V·e + ΔW_mode
P(a) = softmax(V_a / τ)
```

其中 `τ` 是采样温度。**这就是带状态项的 conditional logit**，不是另起炉灶。

## 2. 逐篇映射

| # | 文献 | 核心 | 与本项目的关系 | 怎么用 |
|---|---|---|---|---|
| 1 | Thurstone 1927 | 比较判断；主观印象是带噪声的随机变量 | 随机效用的源头 | 写 related work 的起点；不必改代码 |
| 2 | Bradley–Terry 1952 | 成对比较，`P(A>B)=σ(u_A−u_B)` | 二选一特例；可用于偏好标注/评估 | 做 A/B 偏好数据时用它估参数 |
| 3 | Luce 1959 | 选择概率正比于价值强度 | 我们 softmax 的直接前身 | 把 `logits` 解释为 `log v`；审计里写清楚 |
| 4 | Kahneman & Tversky 1979 | 价值函数 + 概率权重；损失厌恶 | **不能直接套**：我们没有“结果/概率” | 只借“参照点”思想，不做全前景理论 |
| 5 | Tversky & Kahneman 1992 | 累积前景理论 | 同上 | 若以后建模风险反馈，再考虑 |
| 6 | Tversky 1972 EBA | 按特征逐条淘汰 | 我们的 `allowed` 掩码是硬淘汰特例 | 把掩码审计写成“淘汰了哪个 aspect” |
| 7 | Daw et al. 2011 | model-free + model-based 价值，softmax 选择 | 我们的 `policy_W/model_W` **不是**这组二分 | 不要混引；可借“双系统仲裁”做叙事 |
| 8 | Wilson et al. 2014 | 定向探索 + 随机探索 | 对应采样温度/探索率 | 把 `τ` 暴露成可调参数并记录 |
| 9 | McFadden 1974 | 条件 Logit；固定效用 + Gumbel 噪声 | **我们就是它** | 论文里直接引；审计输出 utility |
| 10 | Busemeyer & Townsend 1993 | 偏好随时间累积/扩散 | 我们的 AR(1)/OU 是简化动态 | 可加“偏好速度/累积”原型，不冒充 DFT |
| 11 | Vul et al. 2014 | 从后验采样，少量样本即可决策 | 我们的 softmax 采样不是后验采样 | 可解释为“近似 posterior over actions” |
| 12 | Zhu et al. 2024 | 自相关贝叶斯采样；行为有序列相关 | 我们的滞回/OU 也产生序列相关 | 用 lag-1 autocorrelation 对比，不声称同构 |
| 13 | BTRT 2023/2025 | 用协变量树建模个体偏好差异 | 我们的 `W(θ)` 是参数化异质性 | 作为成对比较的 baseline |

## 3. 可落地的设计

### 3.1 把 logits 正式命名为 utility（已实现）

- `StepOutput.as_dict()` 与审计记录同时输出 `utilities`，与 `logits` 同值；
- `/v1/explain` 的每个分支增加 `utility`，并返回 `utility_gap`、`top`、`top_terms`；
- `/v1/explain` 同时返回 `last_decision`（该会话最后一次实际采样、utilities、gap）和 `decomposition` 说明；
  线性分解不含 adaptive/appraisal 偏置，所以 `top` 可能与实际 `sampled` 不同，`last_decision` 是实际值；
- 公式：`logits = log v`，`P(a)=softmax(logits/τ)`；

### 3.2 选择集：硬掩码 = EBA 的退化版（已实现）

- 审计记录 `eliminated_by`：每个被淘汰分支对应 `{aspect, reason}`；
- 审计记录 `elimination_steps`：按 aspect 顺序列出淘汰步骤，顺序是 **tool → safety → scenario**；
- `/v1/explain` 的 `last_decision` 会带回这两项；
- `masking.safety` 与 `masking.scenario` 已实现但默认关闭；可分别配置 `forbidden` 列表与 `scenario -> forbidden` 映射；
- 现有日志里 `user_hostility` 的 `banter` 只占 2.2%，所以没有开启 safety 禁 `banter`；等更多样本再定。

### 3.3 参照点：只借前景理论的一小块（已实现）

`prospect` 块默认关闭，打开后：

```
V'_b = V_b - λ * max(0, r_b - V_b)
```

- `r_b` 默认取该场景的 `base_logits`（“没有 trait/state 信号时会选的姿态”），也可用 `reference` 覆盖；
- `λ` 是 `loss_aversion`，默认 1.5；
- 只惩罚低于参照点的 utility，不做概率权重、不做累积前景理论；
- 审计记录 `prospect.reference`，`/v1/explain` 增加 `prospect:loss` 项。

### 3.4 探索：温度是显式参数（已实现）

- 审计每步记录 `temperature` 与 `prob_floor`；
- `StepOutput.as_dict()` 返回 `temperature`；
- 观测版已做：`temperature_suggested` 按疲劳/安全/投入计算，**不改变实际采样**；实际温度仍是配置值；
- 等看过一段 `suggested` 分布，再决定是否接进采样。

### 3.5 动态：先测序列相关，再谈 DFT（已实现）

- `chubbyfish/metrics.py`：`sequence_stats` / `aggregate`；
- `research/metrics/serial_correlation.py` 从审计日志算 switch rate、run length、lag-1 same vs chance；
- 30 轮 live audit：switch_rate **0.897**、mean_run **1.11**、lag1 lift **-0.28**（反持续）；
- 这只是观测，不改变决策；要和真人数据比过再谈 DFT。

### 3.6 异质性：BTRT 作为 baseline

- 我们现在用 `W(θ)` 让不同人格有不同映射；
- 如果有成对偏好数据（A/B 选哪个更自然），可以：
  - 用 BTL 估每个行为的效用；
  - 用 BTRT 看“人格协变量是否解释偏好差异”；
  - 与我们的 `W(θ)` 比 NLL/BIC；
- 这比只报 top-1 准确率更接近心理测量传统。

## 4. 不要过度声明

- 我们**不是**前景理论模型：没有结果、概率和损失；
- 我们**不是** DFT：没有偏好累积到阈值的过程；
- 我们**不是**贝叶斯采样器：softmax 是从 utility 采样，不是从后验采样；
- 我们**不是** model-free/model-based 双系统：`policy_W/model_W` 是“生成权重/审计权重”，不是大脑的两套价值系统；
- 我们**是**带状态项的 conditional logit / random utility model，这一点可以明确写。

## 5. 可直接放进论文的句子

> We model posture selection as a conditional logit model (McFadden, 1974) rooted in Luce’s choice axiom (1959): each posture receives a utility that is linear in traits, relationship state, and affect, plus Gumbel noise; the resulting softmax is the policy. Thurstone’s (1927) random-utility formulation and Bradley–Terry (1952) are the historical special cases. Unlike prospect theory or decision field theory, we do not model outcomes or preference accumulation; the contribution is an auditable, state-dependent utility model for LLM posture control.

## 6. 引用核对清单

- Thurstone 1927, *Psychological Review*, 34(4), 273–286.
- Bradley & Terry 1952, *Biometrika*, 39(3/4), 324–345.
- Luce 1959, *Individual Choice Behavior*, Wiley.
- Kahneman & Tversky 1979, *Econometrica*, 47(2), 263–291.
- Tversky & Kahneman 1992, *Journal of Risk and Uncertainty*, 5(4), 297–323.
- Tversky 1972, *Psychological Review*, 79(4), 281–299.
- Daw et al. 2011, *Neuron*, 69(6), 1204–1215.
- Wilson et al. 2014, *Cognition*, 130(3), 378–399.
- McFadden 1974, in *Frontiers in Econometrics*.
- Busemeyer & Townsend 1993, *Psychological Review*, 100(3), **432–459**.
- Vul et al. 2014, *Cognitive Science*, 38(4), 599–637.
- **Zhu, Sundh, Spicer, Chater & Sanborn 2024**, *Psychological Review*, **131(2), 456–493**.
- **Baldassarre, Dusseldorp, D’Ambrosio, de Rooij & Conversano 2023/2025**, *Psychometrika*, **88(4), 1443–1465**.
