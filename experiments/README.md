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
