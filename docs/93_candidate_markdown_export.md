# 93. Candidate Markdown export

Status: implemented.

## API

```http
POST /v1/memory/candidates/export
{"session_id": "mao", "format": "markdown"}
```

`format` is `jsonl` (default) or `markdown`.

## Markdown shape

```text
# Chubbyfish Candidate Memories

session: mao
count: 2

## Candidate 1
- memory_id: ep_...
- turn: 2
- behavior: deliberate
- importance: 6.0

### Conflicts
- possible_conflict with ep_... (overlap 0.5)
  other: ...

### Text

<verbatim candidate text>
```

## UI

The candidate inbox now has:

```text
Export JSONL
Export Markdown
```

## Tests

```text
markdown export contains title, candidate text and conflict metadata
JSONL export remains the default
```

Suite: 540 passed.
