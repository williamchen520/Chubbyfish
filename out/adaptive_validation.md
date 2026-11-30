# 自适应人格层验证

## 1. 压力 → 防御 → 恢复

- 基线 set_boundary 概率：0.2871
- 防御模式下 set_boundary 概率：0.459
- 模式切换：[{'turn': 0, 'mode': 'normal'}, {'turn': 15, 'mode': 'defensive'}, {'turn': 30, 'mode': 'normal'}, {'turn': 39, 'mode': 'warm'}]
- 恢复后 safety：1.0；safety 设定点：0.55（初始 0.7）

## 2. 称赞 → 热络模式

- 切换：[{'turn': 0, 'mode': 'normal'}, {'turn': 6, 'mode': 'warm'}]
- 末段 banter 概率：0.5878

## 3. 疲劳 → 抽离模式

- 切换：[{'turn': 0, 'mode': 'normal'}, {'turn': 9, 'mode': 'withdrawn'}]
- 末段 terse 概率：0.1034
- fatigue：1.0

## 4. 边界噪声下的抖振

- 200 轮内模式切换 1 次（每 100 轮 0.5 次）

## 5. 遗忘曲线（trust）

- 配置半衰期：10 轮；拟合：10.0 轮
- 提升后 trust=1.0，80 轮后 0.502，设定点 0.5
