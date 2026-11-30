# Chubbyfish（小肥鱼）

> 仓库：<https://github.com/williamchen520/Chubbyfish>
>
> 一个**可插拔、可审计**的人格策略组件：人格不是提示词里的形容词，而是「场景 → 行为姿态」的条件概率分布；情绪是叠加在基线上的快变量，只改风格系数，不改人格。

本仓库是提交给 DSH / DSH Nest 的**调研 + 可运行原型**。它同时包含：

- `docs/01`–`04`：文献与开源调研、许可证清单、MLP 策略头方案、评估与仿真方案；
- `chubbyfish/`：路线 A（查表+公式）与路线 B（微型 MLP）的完整实现，共用同一对外契约；
- `contracts/`：契约文件（`personality_spec.md`、`behavior_codemap.json`、`config.schema.json`）与三个人格示例；
- `harness/`：无 LLM 依赖的对照实验脚本，输出 Markdown 报告与 SVG 图；
- `tests/`：40 个单元测试，覆盖边界钳位、概率采样、情绪半衰期、审计日志、MLP 与查表一致性。

## 30 秒跑通

```powershell
$py = "C:\Users\kokomi\.dsh\dsh-runtimes\dsh-next-primary-runtime\dependencies\python\python.exe"

# 1) 看一个人的配置
& $py -m chubbyfish.cli info --personality chubby_calm

# 2) 跑 14 步演示（含情绪脉冲、工具不可用、敌意、收尾）
& $py -m chubbyfish.cli demo --personality chubby_warm --seed 24 --verbose

# 3) 跑对照实验（约 20 秒），产出 out/harness_report.md 与 3 张图
& $py harness/run_ab.py --steps 2400 --seed 11

# 4) 全量测试
& $py -m unittest discover -s tests -v
```

只依赖 Python 标准库 + `numpy`（仅路线 B 需要）。不需要 torch，不需要联网。

## 目录

```
contracts/                 契约层：全部权重与参数外置
  personality_spec.md      人格文件字段规范（人读）
  behavior_codemap.json    场景→行为基础 logits、调制矩阵、情绪动力学
  config.schema.json       JSON Schema（机器校验）
  personalities/*.json     三个人格：chubby_calm / chubby_warm / chubby_sharp
chubbyfish/              组件实现
  engine.py                唯一入口 PersonalityEngine.step()
  traits.py                五维基线（CF-5）+ 硬边界 + 慢漂移
  affect.py                Circumplex 二维情绪 + 脉冲 + 指数回弹
  sampler.py               softmax / 掩码 / 概率下限 / 采样 / 散度
  backends/table.py        路线 A
  backends/mlp.py          路线 B（numpy 推理）
  audit.py                 JSONL 全链路审计
  prompting.py             只允许 LLM「翻译」的实现层契约
train/                     数据集生成 + MLP 离线训练
harness/                   A/B 实验、指标、报告
tests/                     单元测试
out/                       运行产物（报告、图、权重、审计日志）
```

## 四条硬规则（代码里也是这么写的）

1. **人格只决定姿态，不决定事实。** 工具返回内容的正确性由工具层负责，`tool_report` 分支的指令是「只转述，不改写」。
2. **情绪永不写回人格。** `AffectModel` 拿不到 traits，只输出 logits 偏置与风格系数；测试 `test_events_do_not_mutate_traits` 守着这条。
3. **LLM 只做翻译。** `prompting.py` 把已采样姿态、风格系数、禁用分支交给 LLM，并显式禁止其自行切换人设。
4. **所有数字外置。** 权重、概率配比、半衰期、上升速度、概率下限都在 JSON 里；改人格不需要改代码。

## 两条路线

| | 路线 A（默认） | 路线 B（进阶） |
|---|---|---|
| 实现 | 查表 + 闭式调制 | 24→32→32→6 MLP |
| 参数 | 0（全在 JSON） | 2,054 |
| 训练 | 无 | 离线蒸馏路线 A，约 30 秒 |
| 可解释 | 每一项可追溯到一条配置 | 需 SHAP/消融 |
| 与 A 的一致性 | — | val KL 3.8e-5，top-1 一致率 99.3% |
| 对外接口 | 完全相同 | 完全相同（热切换） |

## 与本次调研任务的对应

| 任务 | 产出 |
|---|---|
| ① 有没有现成的「大五 + 情绪环 + 概率采样」对话 Agent | `docs/01` 第 2 节：**没有**成熟工程；代码级最接近的是 one-sim（无许可证）、VIVy（argmax 选意图）、pneuma-core（无动作层），均不可直接用 |
| ② A 类 Prompt 注入 vs B 类前置策略层 | `docs/01` 第 4 节 + `docs/02` 的 A/B/C 标注 |
| ③ 微型 MLP 的常规方案、输入输出、训练数据、参数量 | `docs/03`，附可训练代码与实测指标 |
| ④ 评估指标与仿真验证 | `docs/04` + `harness/` |
| 契约模板 | `contracts/personality_spec.md`、`behavior_codemap.json`、`config.schema.json` |
| Harness 测试脚本 | `harness/run_ab.py` |

## 边界声明

本组件不产生主观意识或真实情感，是**人类外在陪伴行为的统计仿真**；情绪识别是弱识别（只接受事件脉冲），不做临床级情感理解；原型定位为仿真实验组件，不直接面向 C 端上线。
