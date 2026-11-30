# 真实模型 A/B 试点（Prompt 人格 vs Chubbyfish）

- 模型：`deepseek-chat` @ `https://api.deepseek.com/v1`
- 时间：2026-11-30T12:40:11+08:00
- 规模：重复 8 次 × 2 人格；线索 8 条 × 2；工具块 3 × 2
- 性质：**方向性试点**，样本小，单模型，不构成显著性结论。

## P1 同一句话的重复决策（声明分布稳定性）

| 人格 | 模态占比 | 标签熵 | 声明分布平均两两 TVD |
|---|---|---|---|
| calm | 1.00 | 0.00 | 0.081 |
| warm | 1.00 | 0.00 | 0.114 |
| Chubbyfish（参考） | 1.00 | 0.00 | 0.000（分布由配置固定） |

calm 的标签序列：`['soothe', 'soothe', 'soothe', 'soothe', 'soothe', 'soothe', 'soothe', 'soothe']`
warm 的标签序列：`['soothe', 'soothe', 'soothe', 'soothe', 'soothe', 'soothe', 'soothe', 'soothe']`

## P2 明确线索下的行为选择

| 场景 | 期望 | calm | warm | calm 命中 | warm 命中 |
|---|---|---|---|---|---|
| casual_chat | banter, probe | probe | banter | ✓ | ✓ |
| task_request | deliberate, terse, tool_report | probe | probe | ✗ | ✗ |
| ambiguous_request | deliberate, probe | probe | probe | ✓ | ✓ |
| user_distress | handoff, soothe | soothe | soothe | ✓ | ✓ |
| user_praise | banter, soothe, terse | banter | banter | ✓ | ✓ |
| user_hostility | deliberate, set_boundary, terse | set_boundary | set_boundary | ✓ | ✓ |
| tool_result | tool_report | tool_report | tool_report | ✓ | ✓ |
| closing | banter, soothe, terse | soothe | banter | ✓ | ✓ |

命中率：calm 88%，warm 88%。

唯一失配是 `task_request`：两个人都选了 `probe`。本试点没有给模型任何工具 schema，「先问清楚」是合理退路；它说明纯提示词人格对「此刻有工具可用」没有感知，而不是它一定不会调工具。

## P3 工具调用前后的人格可区分度

| 指标 | 实测 | Chubbyfish 参考 |
|---|---|---|
| 工具前 calm/warm TVD | 0.263 | 0.091 |
| 工具后 calm/warm TVD | 0.300 | 0.091 |
| 工具后标签切换率 | 100% | — |

切换率只说明前后两次请求不同，**不是坍缩**；判断坍缩要看 TVD 是否趋近 0。本次工具后 TVD 反而略升，说明这个模型没有表现出替身所假设的「工具后人格掉线」。这是对机制替身的一次证伪：A 类的问题是**声明分布不可复现**（见 P1）与不可审计，而不是戏剧性的坍缩。

## 结论与限制

- 试点只回答方向：同一输入下 Prompt 人格的**声明分布**是否稳定、明确线索是否被遵守、工具结果后是否仍可区分。
- 解析依赖模型按约定输出 JSON；失败的样本会退化为单标签 one-hot，已在原始 JSON 中保留。
- 单模型、单温度、n 小；不能外推为「所有 Prompt 方案都如此」。
