# 73. Three-day curator task

Status: installer script added; not executed.

## Installer

```powershell
powershell -NoProfile -ExecutionPolicy Bypass `
  -File scripts\install_code_curator_task.ps1
```

Default parameters:

```text
Python  DSH runtime python
Config  docs/code_curator.example.json
Root    D:\Chubbyfish
Task    Chubbyfish Code Curator
At      09:00
```

Schedule:

```text
every 3 days at 09:00 local time
start when available
single instance
30-minute limit
current-user interactive, limited
```

The task runs:

```text
python -m service.code_curator --config <config> --once
```

## Not done by this phase

```text
the task is not registered automatically
no elevation
no service account
no retry at the Task Scheduler level
```

The curator itself still has API/download retry and cursor skip.

## Verify manually

```powershell
Get-ScheduledTask -TaskName 'Chubbyfish Code Curator'
Start-ScheduledTask -TaskName 'Chubbyfish Code Curator'
```

Do this only after reviewing the config and GitHub token scope.
