# 实验目录

这里只放模板，不放真实实验数据。

```text
manifest.example.json     复制为 manifest.json 后填写
daily_survey.example.csv  复制为 daily_survey.csv 后每天填写
```

真实文件：

```text
experiments/manifest.json
experiments/daily_survey.csv
```

已加入 `.gitignore`。

导出：

```powershell
python scripts/export_experiment.py
```

输出到 `out/experiment/`，同样不提交。

## 每日自动导出

安装 Windows 计划任务（当前用户，每日 23:55）：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install_daily_export_task.ps1
```

立即测试：

```powershell
Start-ScheduledTask -TaskName "Chubbyfish Daily Experiment Export"
Get-ScheduledTaskInfo -TaskName "Chubbyfish Daily Experiment Export"
```

输出：

```text
out/experiment/daily.csv
out/experiment/decisions.csv
out/experiment/events.csv
out/experiment/summary.json
out/experiment/snapshots/YYYY-MM-DD/   # 每日不可变快照
out/experiment/export.log
```

快照会额外保存：

```text
plugin_audit.jsonl
mao_events.jsonl
manifest.json
daily_survey.csv
```

这些都在 `out/` 下，不提交。
