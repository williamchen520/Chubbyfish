# 78. Scheduled curator registration

Status: registered and manually started once.

## Task

```text
name:     Chubbyfish Code Curator
schedule: every 3 days at 09:00 local time
state:    Ready
next run: 2026-12-14 09:00 +08:00
```

Action:

```text
powershell.exe -NoProfile -ExecutionPolicy Bypass
  -File D:\Chubbyfish\scripts\run_code_curator.ps1
  -Python <DSH python>
  -Config D:\Chubbyfish\out\code_curator.local.json
  -Root D:\Chubbyfish
```

Wrapper reads:

```text
C:\Users\kokomi\.dsh\chubbyfish\github.token
```

## Manual run

```text
Start-ScheduledTask -TaskName 'Chubbyfish Code Curator'
LastTaskResult = 0
```

Index after the run:

```text
repositories       3
files              117
version facts      224
imports            811
symbols            809
pythons            106 files
R                   11 files
parse errors        0
```

One new Python repository was ingested by the scheduled run.

## Token

The token is read into the task process only.  It is not in the task action,
the config, the database or logs.

Token expiry is the user's responsibility.

## Review

After the next scheduled run:

```powershell
Get-ScheduledTaskInfo -TaskName 'Chubbyfish Code Curator'
```

If the token expires, the curator records the API failure and does not claim
ingestion.
