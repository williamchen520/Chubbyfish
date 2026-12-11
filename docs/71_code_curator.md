# 71. Code curator: GitHub / Zenodo

Status: Phase 7 implemented; live GitHub smoke passed.

## Flow

```text
topic config
  -> small model or fallback plan
  -> GitHub / Zenodo official API
  -> size-capped archive download
  -> safe extraction
  -> Python / R / Shell parsers
  -> SQLite code index
```

No code is executed or installed.  No vulnerability or license audit is done.

## Config

```json
{
  "topics": [
    {
      "name": "bioinformatics-python",
      "query": "bioinformatics language:python",
      "language": "python"
    }
  ],
  "max_results": 1,
  "max_repo_mb": 10,
  "max_artifact_mb": 12,
  "db": "out/code_index.db",
  "work_dir": "out/code_work"
}
```

`GITHUB_TOKEN` is read from the environment if present.

## Run

```powershell
python -m service.code_curator `
  --config docs/code_curator.example.json `
  --once
```

Every three days:

```powershell
python -m service.code_curator --config docs/code_curator.example.json
```

Optional model planning:

```powershell
python -m service.code_curator --config ... --use-model
```

## Safety

```text
official JSON APIs only
no page scraping
no login/cookies
no execution
no pip install
archive size cap
extracted size cap
zip/tar path traversal check
no symlinks
```

## Source limits

```text
GitHub search result -> size cap -> commit -> zipball
Zenodo record -> one preferred code/archive file
language: qualifier stripped for Zenodo
```

## Known limits

```text
GitHub API unauthenticated rate limits are low
Zenodo may return 406/429; recorded as failure
no automatic retry/backoff yet
no cron installer; use an external scheduler
search cursor is stored but not yet used to skip old items
```

## Smoke result

```text
topic: bioinformatics-python
GitHub ingest: 1
Zenodo: source error recorded
```

The GitHub path downloaded, safely extracted, parsed and ingested one repo.
