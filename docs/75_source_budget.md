# 75. Source budgets and Zenodo fallback

Status: Phase 11 implemented.

## GitHub budget

`get_json` and `download` now distinguish a spent GitHub budget:

```text
HTTP 403
x-ratelimit-remaining: 0
-> RateLimitError
```

The curator records the failure and stops that source for the current topic
instead of retrying into a wall.

A token from `GITHUB_TOKEN` is still required for useful live runs.

## Request pacing

Config:

```json
{"request_interval_seconds": 0.5}
```

Applied before source searches and before each repository download.

## Zenodo 406 fallback

If Zenodo rejects a qualified query with 406:

```text
bioinformatics language:python
-> retry after 1s with first token
-> bioinformatics
```

The fallback is recorded as a normal source attempt; a second failure is stored
in `code_ingest_failures`.

## Tests

```text
403 + remaining=0 raises RateLimitError
curator records rate limit and stops source
Zenodo 406 simplifies query
```

## Not done

```text
no Task Scheduler registration
no token provisioning
no cross-run GitHub budget reservation
no Zenodo per-source budget
```

## Next

```text
provide GITHUB_TOKEN
run live fixture with 1 result
review failure queue
then install the three-day task
```
