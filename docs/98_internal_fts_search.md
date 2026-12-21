# 98. Internal FTS5 memory search API

Status: implemented as an explicit candidate search API; recall remains ACT-R.

## Index

`chubbyfish/memory/search.py` uses an in-memory SQLite FTS5 table:

```text
session_id UNINDEXED
memory_id UNINDEXED
terms
```

Indexed terms are only hashes:

```text
character-token hashes
anchor hashes
```

No plaintext memory text is stored in the FTS table.

## Search

```http
POST /v1/memory/search
{"session_id": "mao", "text": "项目入口", "k": 20}
```

Returns active memories ranked by FTS5 BM25, with `method =
fts5_token_hashes`.  Candidates are excluded.

## Scope

This is a sidecar search API:

```text
does not replace ACT-R recall
does not change prompt construction
does not add embeddings
```

The in-memory index is rebuilt lazily when the memory file stamp changes.

## Tests

```text
active-only search
anchor query
```

Suite: 541 passed.
