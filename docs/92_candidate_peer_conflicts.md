# 92. Candidate peer conflicts

Status: implemented.

## What changed

`memory.candidate_conflicts()` now also compares pending candidates with each
other in the same session:

```text
Jaccard token overlap >= threshold
possible_duplicate / possible_conflict
```

Each candidate gains:

```json
{
  "peer_conflicts": [
    {
      "memory_id": "ep_...",
      "turn": 2,
      "overlap": 0.5,
      "kind": "possible_conflict",
      "other_text": "..."
    }
  ]
}
```

## UI

The conflict graph now draws candidate-to-candidate edges as dashed lines:

```text
orange dashed = possible_conflict
purple dashed = possible_duplicate
```

Candidate-active edges remain solid.

## Tests

```text
two pending candidates:
  用户喜欢短回复
  用户不喜欢短回复
→ peer_conflicts detected as possible_conflict
```

Suite: 539 passed.

## Remaining

```text
FTS/CSR
StructMem candidate_mode default (intentionally off)
force-directed layout
```
