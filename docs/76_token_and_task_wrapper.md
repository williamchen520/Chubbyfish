# 76. Token file and scheduled wrapper

Status: implemented; task still not registered.

## Problem

Windows Scheduled Tasks do not share an interactive shell's `GITHUB_TOKEN`.
Putting the token in the task action or repository would leak it.

## Solution

```text
~/.dsh/chubbyfish/github.token
  -> scripts/run_code_curator.ps1
  -> process environment only
  -> python -m service.code_curator --config ... --once
```

The token is never written to the database, logs, observations or config.

## Config

```json
{
  "github_token_file": "%USERPROFILE%\\.dsh\\chubbyfish\\github.token"
}
```

`GITHUB_TOKEN` still wins when already set.

## Wrapper

```powershell
powershell -NoProfile -ExecutionPolicy Bypass `
  -File scripts\run_code_curator.ps1 `
  -Config docs\code_curator.example.json
```

## Task installer

The installer now registers the wrapper, not the Python command directly.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass `
  -File scripts\install_code_curator_task.ps1
```

Still not executed automatically.

## Tests

```text
token file is read
environment token wins
token is not exposed in DB
```

## Next

```text
create github.token
run live curator once
review quality/failures
then register the three-day task
```
