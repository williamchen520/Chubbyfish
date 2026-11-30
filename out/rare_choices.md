# 历史 rare choices

- 阈值：p < 0.08
- 总轮次：206；可评审：206；上游安全拒答（排除）：0
- rare：22（10.68%）
- 来源：{'live_audit.jsonl': 30, 'plugin_audit.jsonl': 96, 'demo_audit.jsonl': 42, 'dialogue_audit.jsonl': 38}

| 场景 | 行为 | 次数 |
|---|---|---:|
| casual_chat | set_boundary | 5 |
| casual_chat | terse | 3 |
| casual_chat | tool_report | 2 |
| user_praise | tool_report | 2 |
| ambiguous_request | handoff | 2 |
| user_praise | terse | 2 |
| user_hostility | banter | 1 |
| casual_chat | handoff | 1 |
| user_hostility | terse | 1 |
| closing | tool_report | 1 |
| ambiguous_request | tool_report | 1 |
| tool_result | handoff | 1 |

| 来源 | run | turn | 场景 | 行为 | p |
|---|---|---:|---|---|---:|
| plugin_audit.jsonl | pet:main | 7 | casual_chat | terse | 0.0589 |
| plugin_audit.jsonl | pet:smoke2 | 0 | casual_chat | set_boundary | 0.0394 |
| plugin_audit.jsonl | pet:main | 15 | casual_chat | tool_report | 0.0276 |
| plugin_audit.jsonl | pet:main | 17 | casual_chat | terse | 0.0589 |
| plugin_audit.jsonl | pet:statecheck | 3 | user_praise | tool_report | 0.0342 |
| plugin_audit.jsonl | pet:statecheck | 8 | user_hostility | banter | 0.0551 |
| plugin_audit.jsonl | pet:main | 18 | casual_chat | set_boundary | 0.0475 |
| plugin_audit.jsonl | pet:main | 20 | casual_chat | set_boundary | 0.0475 |
| plugin_audit.jsonl | pet:main | 22 | casual_chat | set_boundary | 0.0475 |
| plugin_audit.jsonl | pet:main | 30 | ambiguous_request | handoff | 0.0641 |
| plugin_audit.jsonl | pet:main | 42 | casual_chat | handoff | 0.0365 |
| plugin_audit.jsonl | pet:main | 44 | casual_chat | tool_report | 0.0269 |
| plugin_audit.jsonl | pet:noflag | 0 | user_praise | tool_report | 0.0338 |
| plugin_audit.jsonl | pet:tokencheck | 0 | casual_chat | set_boundary | 0.0394 |
| plugin_audit.jsonl | appraisal-check | 0 | user_hostility | terse | 0.0565 |
| plugin_audit.jsonl | pet:main | 49 | casual_chat | terse | 0.0551 |
| demo_audit.jsonl | r20261130_120317_4f0f | 6 | user_praise | terse | 0.0591 |
| demo_audit.jsonl | r20261130_122000_f014 | 3 | ambiguous_request | handoff | 0.0653 |
| demo_audit.jsonl | r20261130_122000_f014 | 6 | user_praise | terse | 0.0556 |
| demo_audit.jsonl | r20261130_122000_f014 | 13 | closing | tool_report | 0.0327 |
| dialogue_audit.jsonl | r20261130_121238_6a74 | 1 | ambiguous_request | tool_report | 0.0797 |
| dialogue_audit.jsonl | r20261130_121238_6a74 | 3 | tool_result | handoff | 0.0312 |

说明：rare 是采样例外，不是错误；用来复盘“这次例外是否合适”。
