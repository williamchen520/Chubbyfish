# 94. Candidate safety flag editing

Status: implemented.

## API

`POST /v1/memory/candidate/edit` now accepts:

```json
{
  "session_id": "mao",
  "memory_id": "ep_...",
  "text": "...",
  "safety_guard": true
}
```

The store method is:

```python
memory.update_candidate(
    session_id, memory_id, text,
    behavior=None, importance=None, safety_guard=True,
)
```

Behavior:

```text
candidate-only edit
safety_guard participates in the HMAC preimage
false removes the flag
still not recallable until promote
```

## UI

Each candidate card now has a `safety_guard` checkbox.  Saving the edit sends
its state; promoting later preserves the flag.

## Tests

```text
edit candidate and set safety_guard
HMAC verifies
promote retains safety_guard
```

Suite: 540 passed.
