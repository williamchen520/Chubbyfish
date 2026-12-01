# Chubbyfish 实验协议

状态：pilot 准备中  
版本：1  
日期：2026-12-02  
范围：Mao 桌宠连续互动实验；不改引擎，只采集与分析。

---

## 1. 目标

回答三类问题：

```text
描述：30 天里情绪、关系、记忆如何变化
机制：echo / repair / relief / rumination 是否按设计产生可测影响
体验：用户是否感到连续、自然、被记得
```

不宣称：

```text
对所有人的普遍有效性
因果上的“心智引擎更优”
```

单用户、单人格、30 天是 **n=1 纵向研究**。

---

## 2. 设计

### Phase 0：7 天 pilot

```text
目的：验证采集完整性和操作可行性
数据：不进入主分析，或只用于方法校准
检查：日志缺失、问卷依从、崩溃、时区、配置漂移
```

### Phase 1：30 天主实验

```text
每日至少 1 次互动
每日 3 题问卷
每周 1 次短访谈
```

如果以后要做因果结论，再加 **ABAB** 对照：

```text
A：完整体验
B：关闭 L3 情绪弧（需先实现统一 kill switch）
```

当前主实验定位为：

```text
mechanism-level longitudinal study
```

---

## 3. 数据来源

```text
out/plugin_audit.jsonl
  每次 decide 的完整状态、affect、emotion、repair、adaptive

out/mao_events.jsonl
  tap / drag / idle / chat / affect_drift / error

experiments/daily_survey.csv
  每日 3 题 + 备注

experiments/manifest.json
  实验元数据、版本、冻结信息
```

## 4. 每日问卷

```csv
date,naturalness,continuity,emotional_fit,notes
```

评分 1–7：

```text
naturalness    今天她像同一个人吗
continuity     今天她记得之前的事吗
emotional_fit  今天她的情绪反应合适吗
```

## 5. 每周访谈

至少记录：

```text
最自然的一次互动
最出戏的一次互动
有没有“她记得”的瞬间
有没有“她不该这样”的瞬间
这周关系有没有变化
```

## 6. 指标

### 情绪

```text
affect mean / min / max
负向 episode 数量与持续时间
rumination 次数
repair 后 unresolved 关闭率
```

### 记忆

```text
emotion_knot 召回
emotion_relief 幅度
心结从产生到关闭的天数
跨 session 情绪对象残留
```

### 关系

```text
trust / safety / rapport 轨迹
unresolved 数量
冲突后恢复时间
```

### 互动

```text
每日 turns
idle 次数
tap / drag 次数
响应延迟
行为分布
```

### 用户感受

```text
naturalness
continuity
emotional_fit
```

---

## 7. 冻结

实验开始后冻结：

```text
Chubbyfish commit
config_digest
personality profile
LLM model / prompt
TTS / ASR 版本
bridge 版本
```

允许的例外：

```text
安全修复
数据丢失修复
```

任何例外必须记录进 `manifest.json` 的 `notes`，并标记日期。

## 8. 分析方法

不要只画一条曲线。

至少：

```text
每日面板
冲突 / 修复 / 召回前后 3 天事件研究
滞后模型：今天 echo/repair → 明天 affect/relationship
中断时间序列：版本或配置变化前后
```

报告：

```text
效应量
不确定性
缺失天数
版本变化
```

## 9. 隐私

```text
只在本机保存
user_id 使用实验代号
分析输出不包含原始对话文本
每日问卷只记录评分和简短备注
实验结束后可整目录删除
```

## 10. 运行

```powershell
# 每日导出
python scripts/export_experiment.py

# 输出
out/experiment/daily.csv
out/experiment/decisions.csv
out/experiment/events.csv
out/experiment/summary.json
```

先跑 7 天，确认：

```text
每天都有一行 daily
决策数不为 0
事件日志不为空
问卷没有断
```

再进入 30 天正式采集。

## 11. 每日自动导出

安装：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install_daily_export_task.ps1
```

默认每日 23:55 运行，先导出：

```text
out/experiment/daily.csv
out/experiment/decisions.csv
out/experiment/events.csv
out/experiment/summary.json
```

再生成不可变日快照：

```text
out/experiment/snapshots/YYYY-MM-DD/
```

快照包含当天 CSV、原始 audit / event 日志、manifest 和问卷。

检查任务：

```powershell
Get-ScheduledTask -TaskName "Chubbyfish Daily Experiment Export"
Get-ScheduledTaskInfo -TaskName "Chubbyfish Daily Experiment Export"
```

如果任务失败，先看：

```text
out/experiment/export.log
```
