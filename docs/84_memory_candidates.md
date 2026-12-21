# 84. Candidate memory inbox

Status: implemented; no auto-promotion.

## Concept

A candidate is stored in the same memory file with:

```json
{"status": "candidate"}
```

It is excluded from ACT-R recall and prompt injection until an operator promotes
it.  Promotion is explicit; dismissal is append-only and audited.

## API

List candidates:

```http
POST /v1/memory/candidates
{"session_id": "mao", "limit": 100}
```

Add a candidate:

```http
POST /v1/memory/candidate
{
  "session_id": "mao",
  "text": "...",
  "behavior": "deliberate",
  "source_kind": "inferred",
  "confidence": 0.5
}
```

Promote:

```http
POST /v1/memory/candidate/promote
{"session_id": "mao", "memory_id": "ep_..."}
```

Dismiss:

```http
POST /v1/memory/candidate/dismiss
{"session_id": "mao", "memory_id": "ep_...", "reason": "..."}
```

## Store

```python
memory.candidates(session_id="mao")
memory.promote_candidate("mao", memory_id)
memory.dismiss_candidate("mao", memory_id, reason="...")
```

`promote_candidate` changes status to `active`, records `promoted_at` and
`promoted_from`, re-signs the HMAC and flushes.

`dismiss_candidate` changes status to `dismissed`, records the reason and
re-signs; it does not delete the audit trail.

## Tests

```text
candidate is excluded from recall
candidate list works
promote makes it recallable
dismiss removes it from pending list
```

Suite: 535 passed.

## Remaining

```text
no automatic extraction into candidates yet
no UI for inbox
no conflict graph between candidates
```

## Search-engine note

The existing web search/code curator is external discovery.  It is not a
candidate index for Chubbyfish memory.  This inbox is for proposed *memories*,
not for web results.
