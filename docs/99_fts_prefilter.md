# 99. Optional FTS prefilter in recall

Status: implemented, opt-in.

## Config

```json
{
  "memory": {
    "fts": {"prefilter": true}
  }
}
```

When `prefilter` is true and embeddings are disabled, `recall_activated` first
obtains FTS5 candidate IDs from the token/anchor index, then runs the normal
ACT-R ranking over that candidate subset.

## Why opt-in

```text
Mao currently uses embeddings
FTS only indexes lexical tokens/anchors
filtering by FTS while embeddings are enabled could remove semantic-only hits
```

Therefore:

```text
default: off
with embeddings enabled: ignored
with embeddings disabled: available
```

A search-index failure falls back to the full row scan; it never disables
recall.

## Tests

```text
FTS prefilter keeps matching active memory
embedding-disabled path
```

Suite: 542 passed.

## Remaining

```text
StructMem candidate_mode default deliberately off
enable FTS prefilter only if embeddings are turned off
```
