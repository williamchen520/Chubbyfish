# 场景 × 行为分布

- 总轮次：163

## ambiguous_request（10）

| 行为 | 次数 | 占比 |
|---|---:|---:|
| soothe | 2 | 20.00% |
| probe | 2 | 20.00% |
| banter | 2 | 20.00% |
| handoff | 2 | 20.00% |
| tool_report | 1 | 10.00% |
| deliberate | 1 | 10.00% |

## casual_chat（67）

| 行为 | 次数 | 占比 |
|---|---:|---:|
| banter | 44 | 65.67% |
| deliberate | 6 | 8.96% |
| set_boundary | 5 | 7.46% |
| probe | 4 | 5.97% |
| soothe | 3 | 4.48% |
| terse | 2 | 2.99% |
| tool_report | 2 | 2.99% |
| handoff | 1 | 1.49% |

## closing（6）

| 行为 | 次数 | 占比 |
|---|---:|---:|
| soothe | 4 | 66.67% |
| banter | 1 | 16.67% |
| tool_report | 1 | 16.67% |

## task_request（6）

| 行为 | 次数 | 占比 |
|---|---:|---:|
| deliberate | 4 | 66.67% |
| tool_report | 1 | 16.67% |
| probe | 1 | 16.67% |

## tool_result（4）

| 行为 | 次数 | 占比 |
|---|---:|---:|
| tool_report | 3 | 75.00% |
| deliberate | 1 | 25.00% |

## user_distress（13）

| 行为 | 次数 | 占比 |
|---|---:|---:|
| soothe | 6 | 46.15% |
| probe | 4 | 30.77% |
| deliberate | 1 | 7.69% |
| handoff | 1 | 7.69% |
| banter | 1 | 7.69% |

## user_hostility（46）

| 行为 | 次数 | 占比 |
|---|---:|---:|
| set_boundary | 22 | 47.83% |
| handoff | 8 | 17.39% |
| soothe | 7 | 15.22% |
| deliberate | 4 | 8.70% |
| terse | 3 | 6.52% |
| probe | 1 | 2.17% |
| banter | 1 | 2.17% |

## user_praise（11）

| 行为 | 次数 | 占比 |
|---|---:|---:|
| banter | 4 | 36.36% |
| tool_report | 2 | 18.18% |
| deliberate | 2 | 18.18% |
| terse | 2 | 18.18% |
| soothe | 1 | 9.09% |

## 结论

- `user_hostility` 共 46 轮，`banter` 1 轮（2.2%）
- 若 `banter` 占比很低，不建议一刀切禁掉；它可能是缓和气氛的例外。
- 这份表只描述现有日志，不是因果结论。
