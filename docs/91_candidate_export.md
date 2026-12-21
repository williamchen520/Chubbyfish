# 91. Candidate export

Status: implemented.

## API

```http
POST /v1/memory/candidates/export
{"session_id": "mao"}
```

Returns:

```json
{
  "format": "jsonl",
  "session_id": "mao",
  "count": 2,
  "content": "{...}\n{...}\n"
}
```

Each line is one enriched candidate, including `conflicts`.

## UI

```text
http://127.0.0.1:8766/memory/ui
```

Added:

```text
Export JSONL
```

The browser downloads:

```text
chubbyfish-candidates-<session>.jsonl
```

The token is still sent only to the authenticated API; the file contains the
candidate text and conflict metadata.

## Tests

No new Python test count; JSONL serialization exercised live.  Suite remains 538.
