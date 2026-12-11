# 59. Memory tiers: working / short-term / long-term

Status: plan; Phase 1–6 and baseline 8 done. SQLite index and full dialogue evaluation remain.

## Goal

Replace the current flat memory policy with a small, auditable tier model:

```text
working memory   current focus, not persisted long-term
short-term       recent events, TTL, fast decay
long-term        stable facts, commitments, relationships
archive          expired/superseded, kept for audit
```

The decision engine still owns behaviour; tiers only change what is written,
promoted, expired and retrieved.

## Current state

```text
PersonalityMemory     one JSONL store
max_per_session       200 rows
max_total_rows        5000
activation            ACT-R, real-time decay
sleep                 shifts sleep_offset
consolidation         co-activation summaries
StructMem             event_id + fact/relation + summaries
attention.py          working-memory focus, session state
```

Problems:

```text
no tier field
no STM expiry
no STM -> LTM promotion
old important commitments can be pushed out by recent chatter
summary invalidation is missing
```

## Tier semantics

| Tier | Lifetime | Examples | Retrieval |
|---|---|---|---|
| `working` | current turn/session | current goal, topic, recent utterance | always considered first |
| `stm` | 24–72h or 20–50 turns | recent events, temporary context | recency/semantic |
| `ltm` | durable | commitments, boundaries, stable facts | semantic/activation |
| `archive` | indefinite | expired/superseded | not normal recall |

## Phase table

| Phase | Task | Acceptance | Status |
|---|---|---|---|
| 0 | Inventory current memory paths | document current caps/activation | done |
| 1 | Add `tier` + `expires_at` to rows | old rows still valid; new rows carry tier | done |
| 2 | Tier-aware recall | STM expiry excluded; LTM boost applied | done |
| 3 | STM promotion | deterministic criteria promote eligible rows | done |
| 4 | TTL/archive maintenance | expired STM archived, not deleted; LTM protected from caps | done |
| 5 | Tier recall quota | per-tier caps applied before prompt | done |
| 6 | Summary invalidation + conflict supersede | stale summaries; newer corrections supersede old facts | done |
| 7 | SQLite/FTS index | JSONL kept as audit, SQLite for query | later |
| 8 | Evaluation | baseline tier suite; 30–50 dialogue set later | 30/30 retrieval + 20/20 daily simulation done |

## Promotion criteria

Config-driven, deterministic:

```text
explicit_remember
commitment / boundary
importance >= threshold
repeat/access count >= threshold
affect intensity >= threshold
```

No LLM decision for tier.

## Configuration sketch

```json
"memory": {
  "tiers": {
    "enabled": false,
    "default": "stm",
    "stm_ttl_seconds": 259200,
    "promote_min_importance": 7.0,
    "promote_min_accesses": 2,
    "boosts": {"working": 0.4, "stm": 0.15, "ltm": 0.0, "archive": -100.0}
  }
}
```

Mao can enable it independently; other personalities stay flat.

## Tests

```text
new row gets tier/expires_at
old row remains valid
expired STM is not recalled
eligible STM promotes to LTM
promotion is idempotent
archive does not delete
tier boost changes ranking
```

## Rollback

```text
memory.tiers.enabled=false
```

Rows with `tier` remain readable; no migration needed.
