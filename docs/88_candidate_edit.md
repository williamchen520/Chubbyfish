# 88. Candidate edit and bulk UI

Status: implemented.

## Edit candidate

```http
POST /v1/memory/candidate/edit
{
  "session_id": "mao",
  "memory_id": "ep_...",
  "text": "revised candidate text",
  "behavior": "gentle"
}
```

Store method:

```python
memory.update_candidate(session_id, memory_id, text, behavior=None, importance=None)
```

Behavior:

```text
status remains candidate
text/anchor hashes re-computed
HMAC re-signed
audit event edit_candidate
not recallable until promote
```

## UI

[http://127.0.0.1:8766/memory/ui](http://127.0.0.1:8766/memory/ui)

Added:

```text
Edit → textarea → Save
multi-select checkboxes
Promote selected
Dismiss selected
```

## Tests

```text
edit candidate text
anchor hashes changed
HMAC verifies
still excluded from recall
promote makes edited text recallable
```

Suite: 538 passed.

## Remaining

```text
conflict graph canvas
StructMem candidate_mode default
FTS/CSR internal index (optional)
```
