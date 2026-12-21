# 83. Memory backfill and safety flagging

Status: implemented; production dry-run performed.

## Backfill anchors

```powershell
python scripts\backfill_memory_anchors.py --memory out\personality_memory.jsonl
```

Default is dry-run.  `--apply` re-signs and writes.  Only active rows are
processed unless `--include-inactive` is given.

Production dry-run:

```text
scanned active rows  39
changed               0
```

The active rows have no technical anchors; 82 deleted legacy rows do, and are
intentionally excluded by default.

## Flag an existing memory

```http
POST /v1/memory/flag
{
  "session_id": "mao",
  "memory_id": "ep_...",
  "safety_guard": true
}
```

Setting `false` clears the flag.  The row is re-signed so the safety field is
covered by HMAC.  The flag is for a memory the operator explicitly marks; it is
not inferred from content.

## Tests

```text
backfill active legacy anchors
flag and clear safety guard
HMAC still verifies after both
```

Suite: 534 passed.

## Remaining

```text
production has no safety_guard rows yet
deleted legacy anchors intentionally skipped
no UI for flagging
```
