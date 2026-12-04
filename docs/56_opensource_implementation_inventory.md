# 56. 开源实现清单与接入判定

> 状态：调研完成；I-02/I-03 已实现，I-04 部分满足，I-05/I-06/I-07/I-08 已完成
> 日期：2026-12-04
> 范围：55 号导航图里登记过的算法，逐条查开源实现；给许可、成熟度、接入方式和验收标准
> 关联：[55 学科层级导航](55_science_layer_navigation.md)（算法从哪来）、[57 社会层统计模型](57_social_layer_statistical_models.md)（⑥ 层展开）、[53 CLS](53_cls_neural_memory_hybrid.md)、[54 神经科学记忆理论](54_neuroscience_memory_theories.md)、[50 证据链与效能账本](50_memory_audit_and_efficacy_pre_research.md)
> 探针：`D:/Live2D/probes/affect_layer_probe/`（仓库外，不依赖项目代码）

---

## 0. 结论摘要

1. **有现成实现的比预想的多，能直接拿来用的比预想的少。** ① 身体层最齐（ALMA 有 Python 复刻、WASABI 有作者本人开源的 C++ 引擎、DSH 社区有激素插件）；④ 表达层的算法基本是几十行的公式，跨语言调用不划算；⑥ 依恋和 ⑦ 叙事身份**没有任何可用代码**。
2. **一处更正**：上一轮口头说 `alma-affect-kit` "未标 license"，**这是错的**。本轮 clone 后确认：仓库有 `LICENSE`（MIT）、`pyproject.toml` 里 `license = { text = "MIT" }`、PyPI 分类器 `OSI Approved :: MIT License`。可以当对照基准，也可以 vendor 进仓库（附版权声明）。
3. **ALMA 不是"缺的那一层"。** 实测它的心境层：单次负面事件只推动心境 **0.0083**，1 分钟内归零；心境回归是**恒速移动**（√3/1200 秒），不是指数；事件间隔 60 秒时**完全不累积**（floor = 0.000），间隔 5 秒才累积到 -0.022。它是"持续情绪流"的低通滤波器，不是"跨会话心境"。
4. **本项目现在的 residue 也不是心境层。** 实测它是一个**没有泄漏的积分器**：单次事件后 24 小时仍留下峰值的 15.8%，参照点**永不回到基线**；30 天随机事件流下自相关 1 小时 = 0.979、拟合半衰期 6885 分钟——是接近单位根的随机游走，不是 3.5 小时的心境。`affect.py` 注释写的 "slowly-decaying trace on the baseline" 与代码行为不一致。
5. **要复现 openESM 的 3.5 小时，慢层得设 6 小时。** 双时间常数原型标定：慢层 3.5 h → 观测拟合出 122 min；慢层 6.0 h → 拟合 218 min（≈3.5 h）。因为快层方差把拟合拉短了约 0.58 倍。这个数字是本文最可直接落地的一条。

---

## 1. 判定标准

一条实现要进引擎，过四道门，缺一即降级为"只作对照基准"：

| 门 | 要求 | 不过的后果 |
|---|---|---|
| G1 许可 | MIT / Apache-2.0 / BSD 可 vendor；LGPL 只能独立进程或动态链接；GPL 不进 | 法务风险，尤其桌宠要分发 |
| G2 依赖 | 不引入网络、不引入重型运行时；Python 版要能进现有 venv | 破坏"单机零依赖"的立身之本 |
| G3 结构匹配 | 状态变量能对上 `AffectState` / `Memory` 的字段，不需要改写核心数学 | 接进来是重写，不是复用 |
| G4 可验收 | 有确定的数值判据（曲线、半衰期、相关系数），能写进证伪卡 | 接了也不知道接对没有 |

按这四道门，本文把每条实现分成三档：

- **A 可直接 vendor**：许可干净、纯 Python、无网络；
- **B 只能当对照基准**：许可或语言不合适，但可以在探针里跑，用来对拍数值；
- **C 只能参照思路**：没有可用代码，或代码只是玩具。

---

## 2. 总表

| 层 | 算法 | 仓库 / 来源 | 语言·许可 | 档 | 本轮核实 |
|---|---|---|---|---|---|
| ① | ALMA 三层情感 | `dontseyit/alma-affect-kit` v1.0.0 | Python ≥3.9，**MIT**，仅依赖 pyyaml | **A** | 实机跑通 |
| ① | ALMA（C# 移植） | `prbarcelon/Alma.Net` | C#，MIT | C | 仅搜索 |
| ① | WASABI | `CBA2011/WASABIEngine`（作者本人） | C++，**LGPL** | B | 仅搜索 |
| ① | 激素模型 | `dsh-emotion-engine` | TypeScript，MIT，DSH ≥0.2.2 | B | 仅搜索 |
| ① | 双过程睡眠 | 无维护库；R `sleepR/borbely.R`、`yasa` issue 片段 | R / Python 片段 | C | 仅搜索 |
| ① | Kismet 驱力 | 未找到 | — | C | 搜索无果 |
| ③ | ACT-R 参考实现 | `pyactr` 0.3.2（2024-02） | Python，MIT | A（作对拍） | README 已读 |
| ⑤ | Rescorla–Wagner | `PALMS`（LGPL）、`reswag` | Python | B | 仅搜索 |
| ④ | RSA | 仅 R：`rrrsa`、`pragmods`、WebPPL | R / JS | C | 仅搜索 |
| ④ | 礼貌 / 风格匹配 | ConvoKit（politeness、coordination） | Python，MIT | A（英文特征） | 仅搜索 |
| ④ | 前景理论 | `cpm-toolbox`、`cptopt` | Python | A | 仅搜索 |
| ④ | LSM | `lsm-discovery`、ConvoKit coordination | Python | A（需中文词表） | 仅搜索 |
| ⑥ | 依恋 | 无代码；NetLogo「secure base phenomenon」#7350 | NetLogo | C | 仅搜索 |
| ⑦ | 叙事身份 | 无 | — | C | 搜索无果 |

"仅搜索"= 只看到仓库页面或检索摘要，没 clone、没跑、没读源码。用之前必须先过一遍源码，尤其许可和依赖。

---

## 3. 逐条说明

### 3.1 ALMA（`alma-affect-kit`）——唯一实机验证过的一条

**它是什么**：Gebhard AAMAS'05 的可运行复刻，实现了 OCC 评价 → 24 种情绪（PAD 映射）→ 心境（pull/push + 回归）→ 大五到默认心境的回归。

**核实到的出版参数**（`docs/fidelity.md`，逐条标了出处）：

| 参数 | 值 | 出处 |
|---|---|---|
| 情绪衰减 | 20 秒，线性，500 ms 步长 | AAMAS'05 Fig.3 |
| 心境变化时间 | 10 分钟（相邻八分区中心，距离 1.0） | AAMAS'05 §3 |
| 心境回归时间 | 20 分钟（走完 √3） | AAMAS'05 §3 |
| 心境强度 | PAD 向量范数，√3 三等分 | AAMAS'05 §3 |
| 大五 → 默认心境 | Mehrabian 1996 回归系数全表 | AAMAS'05 §3 |

**没实现的**：论文里的**人际姿态（interpersonal stance）层**在代码里不存在（`grep stance` 无结果）。所以它只覆盖"情绪 + 心境 + 人格"，不是完整三层。

**它自己承认的取舍**：`fidelity.md` 有一节 "Documented choices"，把论文没写清、由实现者补的地方全列了——情绪强度的合成公式、衰减曲线形状（论文只给了三个名字）、0.4 阈值的含义、心境回归在情绪活跃时是否生效。**这份文档比它的代码更值得读**：它示范了"哪些是原文、哪些是我补的"该怎么交代，可以直接抄进我们的预研文档规范。

**接入判定**：A 档可 vendor，但**不建议 vendor**。理由：它自带一套 PAD/OCC 本体论，和引擎的 `valence/arousal` 二维不是同一套坐标；接进来要么做坐标映射（引入失真），要么并存两套情绪表示（引入混乱）。正确用法是**当对拍基准**——在探针里跑同一串事件，比"峰值、回归时间、累积行为"，用它的数验证我们的数。

### 3.2 WASABI

作者 Becker-Asano 本人开源的 C++ 引擎（LGPL），2017 年后停更。它是 ALMA 的"心境 + 情绪"在虚拟人上的完整实现，比 Python 复刻更接近原始论文。

按 G1，LGPL 不能静态链进闭源分发的桌宠；按 G2，它要 CMake + Qt，等于给一个 Python 项目加一个 C++ 工具链。**只作对照基准**（B 档），而且要编译的话是独立进程 + 命令行调用。

### 3.3 `dsh-emotion-engine`

DSH 社区的 TypeScript 插件，MIT，7 种激素 + 昼夜基线 + 事件驱动 + 持久化 + 每请求注入。它是**工程近似**，不是 Cañamero 论文模型。

对我们最有价值的不是代码，是**它的参数表**：7 种激素各自的回落时间常数、基线怎么随昼夜漂。这是目前唯一能找到的、被真实产品调过的激素参数集，可以当我们 ① 身体层的初值来源（并注明来源是工程近似，不是论文）。

### 3.4 双过程睡眠（Borbély）

没有维护中的库。能找到的是 R 脚本和 issue 里的 Python 片段，参数（τ_sleep = 4 h、τ_wake = 18.2 h、μ = 1、a = 0.1、Hu0 = 0.6、Hl0 = 0.17）是公开的，公式两段指数，**自己写 40 行**比接一个无维护的 R 包划算。

注意：这些参数是**二手**（来自综述和片段），用之前要对 Daan 1984 原文。

### 3.5 pyactr

`pip install pyactr`，0.3.2（2024-02），MIT。README 明确说覆盖"符号与亚符号过程，包括官方 Lisp ACT-R 之外不常实现的功能"。

**但 README 没有提效用学习（utility learning）**。这直接影响 ⑤ 历时层：如果 pyactr 不实现 `:u` / `:egs`，那"产生式效用学习"这条只能自己写或对 Lisp 版。**列为待核实项 I-06**，不要凭 README 的"覆盖亚符号"推定为已实现。

它对本项目的价值是**对拍**：同一套 base-level 参数，我们的 `activation.py` 和 pyactr 的激活值应该一致。这是一条很好的回归测试，但属于"如果有余力"级别。

### 3.6 表达层（④）

- **RSA**：只有 R（`rrrsa`、`pragmods`）和 WebPPL。核心是三条式子（literal listener / speaker / pragmatic listener），**自己写 30 行比跨语言调用划算**；
- **礼貌（Brown & Levinson）**：`W = D + P + R` 是三个数的加和，ConvoKit 有策略分类器但那是英文语料训练的；
- **前景理论**：`cpm-toolbox`（PTSM1992 参数）、`cptopt` 可 pip；但我们要的只是价值函数和权重函数两个式子；
- **LSM**：`lsm-discovery` 可用，但 LIWC 词表收费且是英文，中文要自建 9 类虚词表——**这是唯一必须自己做的部分**。

结论：④ 层不需要"接库"，需要的是"抄公式 + 自建词表"。

### 3.7 依恋（⑥）

**没有任何可用代码。** 唯一能跑的是 NetLogo 的「secure base phenomenon」模型（Modeling Commons #7350），那是个教学玩具：一个"安全距离"阈值 + 趋近行为，没有 DAM 的两个维度，也没有照看者行为到依恋维度的映射。

DAM 论文（Gagliardi 2022，Frontiers in Psychology，开放获取）方程完整，按论文写 60~80 行是可行的。**这是 ⑥ 层唯一的路径**，且必须自己写。

> 社会层其它三族（SRM 方差分解、贝叶斯读心、人际圆周互补）与关系状态的落地形态，见 [57 社会层统计模型](57_social_layer_statistical_models.md)。本文只做实现判定，57 号做模型展开。

### 3.8 叙事身份（⑦）

只有编码手册（McAdams 的 redemption / contamination 序列），没有算法。这条在 55 号里已经标 C，本轮确认：**搜索无果，不是没找到，是确实没有**。

---

## 4. 许可与接入方式

| 方式 | 适用 | 代价 |
|---|---|---|
| vendor 进仓库 | MIT / Apache（`alma-affect-kit` 若要用） | 要跟版本、要附版权声明、要自己修 bug |
| 独立进程 | LGPL（WASABI）、语言不通（R 的 RSA） | 进程边界 + 序列化，延迟不可忽略 |
| 只在对拍探针里 | 全部 B/C 档 | 不进引擎，只在 `probes/` 里跑 |
| 抄公式 | ④ 全部、① 双过程、⑥ DAM | 自己维护，但只有几十行 |

**红线**：不把 LGPL 代码静态链进可分发的二进制；不为了接一个模型引入网络依赖或第二个运行时。

---

## 5. 探针实测：residue 到底是不是那层心境

探针 `E:/Live2D/probes/affect_layer_probe/probe_affect_layers.py`，直接 import 项目的 `AffectModel`（只读调用，不改文件），用 `contracts/behavior_codemap.json` 的 `affect` 段作配置，与 `alma-affect-kit` 1.0.0 跑同一组输入。

### 5.1 单次负面事件（-0.55 valence × attack_gain 0.7 = -0.385）

| 指标 | residue 关 | residue 开（rate 0.02） |
|---|---|---|
| 峰值 | -0.385 | -0.385 |
| 24 小时后残余 | -0.000004（0.001%） | **-0.0607（峰值的 15.8%）** |
| 回到峰值 5% 的时间 | 27 分钟 | **永不**（渐近线不是 0） |
| 参照点 24 小时后 | 0.0 | **-0.0607，不回归** |

`residue` 的更新是 `ref += (v - ref) × rate`，**没有回流项**。数学后果：`v = ref` 是吸收态，系统有一个特征值恰好等于 1——这是**单位根**，不是衰减。所以"慢速衰减的痕迹"这个注释描述的行为，代码里不存在；代码实现的是**有界随机游走**（界由 `max_shift` 给）。

### 5.2 residue rate 买到的不是"慢"，是"残留"

| rate | 0.002 | 0.005 | 0.01 | 0.02 | 0.05 | 0.10 | 0.30 |
|---|---|---|---|---|---|---|---|
| 24 h 残留比例 | 1.8% | 4.4% | 8.5% | 15.8% | 32.5% | 50.5% | 79.7% |

rate 越大，"留在基线上的偏移"越多，但**半衰期并不变长**（前 5 分钟的衰减形状几乎不变）。想用调 rate 的方式买到小时级心境，方向就是错的。

### 5.3 长间隔会被少算

同一段 120 分钟、同样的单次事件：

| 推进方式 | 参照点偏移 |
|---|---|
| 逐轮推进（`dt=1` × 120 次） | -0.0607 |
| 每 10 轮合并一次（`dt=10` × 12 次） | -0.0111 |
| 一次推进 120 轮（`dt=120` × 1 次） | **-0.0077** |

`advance()` 里的 drift 是 `(v - ref) * rate`，**没有乘 dt**。所以离线快进、长间隔补算这类场景，residue 会少算 8 倍以上。这条在恢复开发时应该和 47 号的时间轴一起看。

### 5.4 ALMA 的心境层实测

| 场景 | 峰值偏差 | 说明 |
|---|---|---|
| 单次负面事件 | **-0.0083** | 0.32 分钟达峰，1 分钟内归零（60 秒采样已错过） |
| 10 次事件，间隔 5 秒 | -0.024，事件前 floor -0.022 | 会累积 |
| 10 次事件，间隔 60 秒 | -0.0083，事件前 floor **0.000** | **完全不累积** |

原因在结构：情绪 20 秒衰减完，心境回归是**恒速**（√3/1200 秒），一个 0.01 的偏差十几秒就走完。所以 ALMA 的心境只在"情绪持续在场"时才有意义——这是为虚拟人连续场景设计的，不是为分钟级对话轮次设计的。

### 5.5 30 天随机事件流：自相关与拟合半衰期

方法对齐 `related_work.md` §35：30 天、每天 6 次事件（σ=0.40，固定种子），对人内自相关在 0.5–8 小时窗口做对数线性拟合。

| 模型 | lag 1 h 自相关 | 拟合半衰期 | 标准差 |
|---|---|---|---|
| 引擎现状（residue 关） | 0.005 | **测不到**（短于 30 分钟窗口） | 0.039 |
| 引擎现状 + residue 0.02 | **0.979** | **6885 分钟（115 小时）** | 0.260 |
| 双时间常数 w=0.2 / 慢层 3.5 h | 0.484 | 120 分钟 | 0.085 |
| 双时间常数 w=0.3 / 慢层 3.5 h | 0.617 | 122 分钟 | 0.108 |
| 双时间常数 w=0.3 / **慢层 6 h** | 0.717 | **218 分钟（3.6 h）** | 0.126 |
| 真人（openESM 20 集中位） | 0.20 – 0.64 | **210 分钟（3.5 h）** | — |

三条读数：

1. **现状确实没有小时层**——residue 关时，0.5 小时之后已经测不到相关性；
2. **residue 开反而更糟**——它不是"慢"，是"不回来"，把平稳过程变成了近单位根过程（115 小时记忆、标准差放大 6.7 倍、最终被 `max_shift` 截断）；
3. **双时间常数能做到，但要标定**——慢层设 3.5 小时，观测只有 2 小时；慢层设 6 小时，观测才是 3.5 小时。标定表：

| 慢层半衰期 | 3.5 h | 5 h | 6 h | 7 h | 8 h |
|---|---|---|---|---|---|
| 观测拟合半衰期 | 122 min | 183 min | **218 min** | 250 min | 280 min |

关于 lag 1 h 的 0.717 高于真人 0.20–0.64：这两组数**不可直接比**。§35 的 r 是自我报告，含测量噪声，噪声会压低相关系数；模型没有噪声。可比的是**拟合半衰期**（同一窗口、同一方法），不是 r 的绝对值。这一点写在这里，防止以后误用。

### 5.6 这轮实测改变了什么判断

55 号 §3.1 曾把"37 倍差距"列为"层级错配假设（未核实）"。现在可以改成结论：

- **假设成立的部分**：引擎确实只有分钟级快层，缺小时级慢层；ALMA 的三层结构（情绪/心境/姿态）是对的方向。
- **假设需要修正的部分**：ALMA 的心境层**不是**缺的那一层（20 分钟、且要求秒级事件间隔）；`residue` 也**不是**那一层（单位根，不回归）。缺的层必须自己建，形态是"并联的第二个泄漏积分器"，不是"改 residue 的参数"。
- **最小实现**：慢层状态 `m`，`m ← m × 0.5^(1/360) + impulse × w`（6 小时半衰期），读出 `A_eff = A_fast + m`。约 15 行，不动 `activation.py`。

---

## 6. 预研计划表

| ID | 事项 | 优先级 | 依赖 | 验收标准 | 预计 |
|---|---|---|---|---|---|
| I-01 | 开源清单与许可核实 | — | — | 本文（已完成） | 0 |
| I-02 | 心境层最小实现设计（双时间常数，慢层 6 h，w ∈ {0.2, 0.3}） | P0 | I-01、§35 | 30 天流拟合半衰期落在 180–240 min；文档写清"6 h 是标定值不是论文值" | 0.5 d |
| I-03 | `residue` 语义裁决：改注释 / 改成带泄漏的积分器 / 退役 | P0 | I-02 | 三选一，写进 47 号并附本文 §5 数据 | 0.5 d |
| I-04 | residue drift 乘 dt（快进场景少算 8 倍） | P1 | I-03 | 同一段间隔，`dt=1 × n` 与 `dt=n × 1` 的参照点偏移差 < 1e-6 | 0.1 d |
| I-05 | ALMA 进 `probes/` 当对拍基准（不进引擎） | P1 | — | 已完成，见 §9 | 0.5 d |
| I-06 | pyactr 是否实现效用学习（读源码，不靠 README） | P2 | — | 已完成：有实现，见 §10 | 0.2 d |
| I-07 | DAM 依恋模型伪代码（无现成实现，按论文写） | P2 | 55 号 §2 | 已完成：方向测试通过，见 §11 | 1 d |
| I-08 | 中文 LSM 虚词表（9 类） | P3 | — | 已完成：9×20 词，见 §12 | 0.5 d |

总计约 3.3 个有效日。**冻结期只做 I-01（已完成）和 I-06（只读源码），其余等解冻后逐项授权。**

---

## 7. 红线与诚实条款

**红线**

1. `activation.py` 一行不动——心境层是读出层的加法项，不是激活公式的修改；
2. 不 vendor LGPL（WASABI），不静态链接；
3. 不给引擎加网络依赖；ALMA 只活在对拍探针里；
4. 任何"论文参数"进代码前必须标来源；工程近似的参数（如 `dsh-emotion-engine`）必须标"工程近似，非论文"。

**诚实条款**

- 本文只有 ALMA 一条是**实机跑过**的，其余是搜索层面的判断；"仅搜索"的条目用之前要读源码；
- pyactr 的效用学习**尚未核实**，不要据 README 推定；
- 双过程睡眠的参数是二手，用前对 Daan 1984 原文；
- §5 的所有数字来自固定种子的合成事件流，不是真人数据；它证明的是"结构能不能产生小时级相关"，不是"参数对不对"；
- 真人那侧的 3.5 h 来自 openESM 的自我报告，与模型量纲不同（§5.5 末尾），只比半衰期不比 r。

---

## 8. 复现

```bash
cd D:/Live2D/probes/affect_layer_probe
.venv/Scripts/python.exe probe_affect_layers.py     # 约 40 秒
# 输出：out/affect_layers_result.json、out/affect_layers.png
```

探针只读项目文件（`importlib` 加载 `chubbyfish/affect.py`），不写回、不改配置、不启动引擎主循环。`vendor/alma-affect-kit` 是 clone 的 MIT 源码，仅探针使用。

## 8. I-02 / I-03 / I-04 执行结果（2026-12-04）

已实现：

```text
I-04  residue drift 乘 dt
I-03  chubby_ab / mao 的 residue 退役（enabled=false）
I-02  慢层 mood：
      half_life_minutes = 360
      gain = 0.3
      readout = true
```

mood 更新：

```text
m ← m × 0.5^(dt / 360) + impulse × 0.3
A_eff = A_fast + m
```

代码：

```text
chubbyfish/affect.py
  AffectState.mood_valence / mood_arousal
  AffectModel._readout()
  AffectModel.features() / style_modifiers() / describe()
  residue drift × dt
```

配置：

```json
"mood": {
  "enabled": true,
  "half_life_minutes": 360,
  "gain": 0.3,
  "readout": true
}
```

测试：

```text
test_mood_is_slower_than_fast_affect
test_mood_readout_enters_features
test_state_roundtrip_keeps_reference
```

边界：

```text
没有改 activation.py
residue 代码仍可显式启用，但活跃人格默认关闭
mood 是可开关的读出层
尚未做 30 天真实拟合验证；6h 是标定值，不是论文值
```

## 9. I-05 执行结果：ALMA 对拍（2026-12-04）

探针：

```text
D:\Live2D\probes\affect_layer_probe\probe_affect_layers.py
```

运行：

```powershell
D:\Live2D\probes\affect_layer_probe\.venv\Scripts\python.exe `
  D:\Live2D\probes\affect_layer_probe\probe_affect_layers.py
```

输出：

```text
D:\Live2D\probes\affect_layer_probe\out\affect_layers_result.json
D:\Live2D\probes\affect_layer_probe\out\affect_layers.png
```

### 9.1 结果

| 实验 | 结果 |
|---|---|
| E1 residue 关 | 峰值 -0.385；24h 残余 -4e-6（0.001%）；回到基线 |
| E1 residue 开 rate=0.02 | 24h 残余 -0.0607（峰值的 15.8%）；参照点不回基线 |
| E2 ALMA 单事件 | 峰值偏差 -0.00828；0.317 分钟达峰；1 分钟内归零 |
| E3 ALMA 事件间隔 5s | 峰值 -0.0243；事件前 floor -0.0221；会累积 |
| E3 ALMA 事件间隔 60s | 峰值 -0.00828；事件前 floor 0；完全不累积 |
| E6 引擎 residue 关 | lag1h 0.0047；半衰期测不到 |
| E6 引擎 residue 开 | lag1h 0.979；拟合半衰期 6885 min |
| E6 双时间常数 w=0.3，慢层 6h | lag1h 0.717；拟合半衰期 217.6 min（≈3.63h） |

### 9.2 结论

```text
ALMA 不是缺的那一层
residue 也不是
6h 慢层 + w=0.3 的双时间常数
观测拟合才接近 3.5h
```

### 9.3 I-04 诚实更正

探针 E5 仍显示：

```text
dt=1 × 120 次   ref = -0.0607
dt=120 × 1 次   ref = -0.9240
```

I-04 只把 `dt` 乘进 drift，解决的是“完全不乘 dt”；大步长仍用初始快层值做一次 Euler，
所以没有达到 I-04 原本的 `< 1e-6` 验收。当前活跃人格已退役 residue，这条不阻塞 mood 层，
但不能把 I-04 标成完全通过。

### 9.4 边界

```text
探针只读加载 affect.py
没有改项目文件
没有进引擎主循环
没有拿真人数据校准
E6 是合成事件流，不是真人数据
```

## 10. I-06 执行结果：pyactr 效用学习（2026-12-04）

结论：

```text
有实现。
pyactr 0.3.2 支持 utility_learning。
```

源码位置：

```text
pyactr/model.py
  utility_learning 默认 False
  utility_alpha 默认 0.2
  utility_noise 默认 0

pyactr/utilities.py:402
  modify_utilities(time, reward, rulenames, rules, model_parameters)

pyactr/productions.py:439
  规则重建时按 utility_alpha 更新

pyactr/productions.py:529
  奖励后调用 modify_utilities

pyactr/productions.py:493-513
  按 utility 选择规则，可叠加 utility_noise
```

更新公式：

```text
U_new = U_old + α × (reward - elapsed - U_old)
```

公式探针：

```text
U_old = 0
reward = 5
elapsed = 10
α = 0.2
U_new = -1.0
```

运行结果：

```text
utility_after -1.0
```

判断：

```text
ACT-R 参考实现确实有 utility learning
但默认关闭
当前 Chubbyfish 的 conditional logit 不是同一套
不能直接替换
```

对当前引擎的意义：

```text
只作对拍参考
不引入 pyactr 依赖
不把 utility learning 接进行为选择
```

边界：

```text
只读了源码与公式
没有跑完整 pyactr 认知模型
没有把 pyactr 加进项目依赖
```

## 11. I-07 执行结果：DAM 依恋伪代码（2026-12-04）

已实现：

```text
chubbyfish/attachment.py
  AttachmentState(avoidance, ambivalence)
  update(state, insensitivity, unresponsiveness, dt)
  observe(kind, dt, state)
  classify(state)
```

核心规则：

```text
avoidance    ← 不敏感照看（insensitivity）
ambivalence  ← 不回应照看（unresponsiveness）

两个维度各自泄漏积分
没有交叉耦合项
```

更新：

```text
A ← A + α·dt·(insensitivity − A)
M ← M + β·dt·(unresponsiveness − M)
```

分类：

```text
secure       两个维度都低
avoidant     avoidance 高
ambivalent   ambivalence 高
disorganized 两个都高
```

测试：

```text
test_insensitivity_drives_avoidance_only
test_unresponsiveness_drives_ambivalence_only
test_responsive_care_reduces_both
test_dimensions_are_bounded_and_classified
```

结果：

```text
insensitive → avoidance 上升，ambivalence 保持 0
unresponsive → ambivalence 上升，avoidance 保持 0
sensitive → 两个维度回落
```

边界：

```text
只做模型，没有接进引擎
没有改行为选择
没有拿真人依恋数据校准
这是按 DAM 摘要写的伪代码，不是论文完整复现
```

## 12. I-08 执行结果：中文 LSM 虚词表（2026-12-04）

已实现：

```text
chubbyfish/lsm.py
  CATEGORIES
  counts(text)
  shares(text)
  lsm(text_a, text_b)
  conversation_lsm(turns_a, turns_b)
```

九类：

```text
first_person      第一人称
second_person     第二人称
third_person      第三人称
demonstrative     指示
preposition       介词
conjunction       连词
negation          否定
quantifier        数量
adverb            副词
```

每类：

```text
≥ 20 词
最长匹配，避免“我们”被拆成“我”
```

公式：

```text
1 - |f1 - f2| / (f1 + f2 + 0.0001)
九类平均
```

测试：

```text
test_each_category_has_at_least_twenty_words
test_identical_style_is_one
test_different_styles_score_lower
test_longest_match_avoids_double_counting
test_conversation_aggregation
```

边界：

```text
只做量尺
不做“模仿对方”的生成
词表是中文工程词表，不是 LIWC 授权词表
没有真人对话标注
```
