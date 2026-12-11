# 72. Curator retry, cursor and scheduling

Status: Phase 8 implemented (retry, cursor skip, three-day loop; no OS task installed).

## Retry

`get_json` retries transient failures:

```text
429 / 500 / 502 / 503 / 504
URLError / timeout
max 3 attempts
Retry-After respected, capped at 30s
```

Permanent failures (401/403/404/406) fail fast and are recorded.

Download streaming is not retried yet; it fails and records an error.

## Cursor

Per topic and source:

```text
code_cursors("github", topic) -> last pushed_at
code_cursors("zenodo", topic) -> last publication date
```

Old items are skipped before download; the cursor advances only when a newer
item is seen.  Repository dedupe remains the second guard.

## Schedule

```powershell
python -m service.code_curator `
  --config docs/code_curator.example.json `
  --interval 259200
```

`--interval` is three days.  The process must stay alive, or an external
scheduler should call:

```powershell
python -m service.code_curator --config ... --once
```

No Windows Scheduled Task or cron entry is installed by this phase.

## Tests

```text
429 then 200 succeeds
old cursor item skipped
new cursor item ingested
cursor advances
```

## Limits

```text
no download retry
no exponential jitter yet
no cursor TTL/repair
no OS scheduler installed
```
