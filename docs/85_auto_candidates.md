# 85. Automatic candidate consolidation

Status: implemented; Mao consolidation now writes candidates instead of active
memory.

## Behavior

Config:

```json
{
  "memory": {
    "consolidation": {
      "enabled": true,
      "candidate_mode": true,
      "gap_seconds": 21600,
      "min_group": 2,
      "min_access": 2,
      "max_groups": 3,
      "max_summary_chars": 240
    }
  }
}
```

When consolidation creates a summary:

```text
new row: status = candidate
source rows: candidate_into = candidate.turn
```

Source rows remain active and recallable.  The candidate summary is excluded from
recall/prompt until promoted.

Promotion:

```text
candidate -> active
source rows: candidate_into removed, consolidated_into set
```

Dismissal:

```text
candidate -> dismissed
source rows: candidate_into removed, remain active
```

## StructMem

`StructMem` also has an opt-in `candidate_mode`, but Mao does **not** enable it
by default.  Its raw extracted entries stay active; only the consolidation
summary is candidate-only.

## Tests

```text
consolidation candidate is excluded before promotion
promotion makes it active
source rows retain active status
dismissal releases source rows
```

Suite: 536 passed.

## Remaining

```text
no candidate UI
no automatic conflict graph
structmem candidate_mode is opt-in only
```
